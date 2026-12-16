"""#373 무료 모델 전용 레퍼런스 영상 3축 분석 CLI (클로드 0회).

사용: python -m studio.ref_analyze <youtube url | video_id> [--dry-run] [--force]

단계 1 (0원 로컬 신호):
  - yt-dlp: 메타(제목·조회수·채널·길이) + 자막(.vtt/.srt) + 임시 미디어(저해상도)
  - ffmpeg: 장면 전환(scene select/showinfo) 타임스탬프 + 침묵(silencedetect) 구간
  - stdlib wave: 프레임 RMS 음량 피크·쉼 구간(prosody)
  - 임시 파일(오디오 포함)은 finally 에서 반드시 지운다.
단계 2 (3축 의도 분석, 클로드 0회):
  - studio.gemini_text.generate(SHORTS_CLOUD_FIRST=1) → 무료 체인(Gemini→Groq→OpenRouter→NVIDIA→K-EXAONE→Ollama)
  - 3축 JSON(video_and_effects / voice_delivery / borrowed_sources) → studio.ref_db 저장
  - 통합 호출 2회가 모두 JSON 파싱에 실패하면 3축 분할 폴백(축별 소형 프롬프트 3회)으로 복구한다.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from array import array
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio import gemini_text, ref_db, ref_vision

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
URL_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})")
PTS_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")
SIL_START_RE = re.compile(r"silence_start:\s*(-?[0-9]+(?:\.[0-9]+)?)")
SIL_END_RE = re.compile(r"silence_end:\s*([0-9]+(?:\.[0-9]+)?)\s*\|\s*silence_duration:\s*([0-9]+(?:\.[0-9]+)?)")


def _now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def parse_video_id(target: str) -> str:
    t = (target or "").strip()
    if VIDEO_ID_RE.match(t):
        return t
    m = URL_RE.search(t)
    if m:
        return m.group(1)
    raise ValueError(f"유튜브 URL 또는 video_id 가 아니다: {target!r}")


def _ytdlp_cmd() -> list[str]:
    if importlib.util.find_spec("yt_dlp"):
        return [sys.executable, "-m", "yt_dlp"]
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    raise RuntimeError("yt-dlp 가 없다(pip install yt-dlp 또는 python -m yt_dlp)")


def _run(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def _ytdlp_cookie_args() -> list[str]:
    """yt-dlp 쿠키 옵션 우선순위: YTDLP_COOKIES_FILE(실제 파일) > YTDLP_COOKIES_FROM_BROWSER > ./cookies.txt > 없음."""
    cookie_file = (os.environ.get("YTDLP_COOKIES_FILE") or "").strip()
    if cookie_file and os.path.isfile(cookie_file):
        return ["--cookies", cookie_file]
    from_browser = (os.environ.get("YTDLP_COOKIES_FROM_BROWSER") or "").strip()
    if from_browser:
        return ["--cookies-from-browser", from_browser]
    if os.path.isfile("cookies.txt"):
        return ["--cookies", "cookies.txt"]
    return []


def _run_ytdlp(extra_args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """yt-dlp 실행 + 유튜브 봇 체크(cookies/Sign in) 시 자동 우회 폴백.

    1차: _ytdlp_cmd() + _ytdlp_cookie_args() + extra_args
    2차: 별도 쿠키 옵션이 없고 stderr 에 cookies/Sign in 이 보이면
         --extractor-args youtube:player_client=tv,android 로 재시도
    3차: 그래도 실패하고 Windows 면 --cookies-from-browser edge 로 한 번 더 시도
    """
    base = _ytdlp_cmd()
    cookie = _ytdlp_cookie_args()
    args = list(extra_args)
    p = _run(base + cookie + args, timeout=timeout)
    if p.returncode == 0:
        return p
    err = (p.stderr or "").lower()
    if cookie or ("cookies" not in err and "sign in" not in err):
        return p
    extractor = ["--extractor-args", "youtube:player_client=tv,android"]
    p2 = _run(base + extractor + args, timeout=timeout)
    if p2.returncode == 0:
        return p2
    if sys.platform == "win32":
        return _run(base + extractor + ["--cookies-from-browser", "edge"] + args, timeout=timeout)
    return p2


def fetch_metadata(video_id: str) -> dict:
    url = f"https://www.youtube.com/watch?v={video_id}"
    p = _run_ytdlp(["--no-playlist", "--skip-download", "--dump-single-json", url], timeout=90)
    if p.returncode != 0 or not p.stdout.strip():
        raise RuntimeError(f"yt-dlp 메타 실패: {(p.stderr or '')[-300:]}")
    return json.loads(p.stdout)


def parse_subtitles(text: str) -> str:
    out, last = [], ""
    for ln in (text or "").splitlines():
        s = ln.strip()
        if not s or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or "-->" in s or re.fullmatch(r"\d+", s):
            continue
        s = re.sub(r"<[^>]+>", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        if s and s != last:
            out.append(s)
            last = s
    return " ".join(out)


def fetch_subtitles(video_id: str, workdir: Path) -> str:
    url = f"https://www.youtube.com/watch?v={video_id}"
    args = ["--no-playlist", "--skip-download", "--write-auto-subs", "--write-subs",
            "--sub-langs", "ko.*,en.*", "--sub-format", "vtt", "-o", str(Path(workdir) / "%(id)s.%(ext)s"), url]
    try:
        _run_ytdlp(args, timeout=90)
    except Exception:
        return ""
    files = sorted(list(Path(workdir).glob(f"{video_id}*.vtt")) + list(Path(workdir).glob(f"{video_id}*.srt")),
                   key=lambda f: (".ko" not in f.name, f.suffix != ".vtt", f.name))
    return parse_subtitles(files[0].read_text(encoding="utf-8", errors="replace")) if files else ""


def download_media(video_id: str, workdir: Path) -> Path:
    """분석용 임시 미디어(저해상도). workdir 은 호출자가 finally 에서 지운다."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    out = Path(workdir) / "media.%(ext)s"
    args = ["--no-playlist", "-f", "bv*[height<=360]+ba/b[height<=360]/b",
            "--merge-output-format", "mp4", "-o", str(out), url]
    p = _run_ytdlp(args, timeout=180)
    files = sorted(Path(workdir).glob("media.*"))
    if p.returncode != 0 or not files:
        raise RuntimeError(f"yt-dlp 미디어 실패: {(p.stderr or '')[-300:]}")
    return files[0]


def parse_showinfo(stderr: str) -> list[float]:
    seen, out = set(), []
    for m in PTS_RE.finditer(stderr or ""):
        t = round(float(m.group(1)), 3)
        if t > 0 and t not in seen:
            seen.add(t)
            out.append(t)
    return sorted(out)


def detect_scene_changes(media: Path, threshold: float = 0.3) -> list[float]:
    cmd = ["ffmpeg", "-hide_banner", "-i", str(media), "-filter:v", f"select='gt(scene,{threshold})',showinfo",
           "-an", "-f", "null", "-"]
    p = _run(cmd, timeout=180)
    return parse_showinfo(p.stderr)


def extract_wav(media: Path, wav_path: Path) -> Path:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(media), "-vn",
           "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav_path)]
    p = _run(cmd, timeout=120)
    if p.returncode != 0 or not Path(wav_path).exists():
        raise RuntimeError(f"ffmpeg wav 실패: {(p.stderr or '')[-300:]}")
    return Path(wav_path)


def parse_silencedetect(stderr: str) -> list[dict]:
    out, pending = [], None
    for ln in (stderr or "").splitlines():
        ms = SIL_START_RE.search(ln)
        if ms:
            pending = max(0.0, float(ms.group(1)))
            continue
        me = SIL_END_RE.search(ln)
        if me and pending is not None:
            end, dur = float(me.group(1)), float(me.group(2))
            out.append({"start": round(pending, 3), "end": round(end, 3), "dur": round(dur, 3)})
            pending = None
    return out


def detect_silences(wav_path: Path, noise_db: float = -35.0, min_dur: float = 0.25) -> list[dict]:
    cmd = ["ffmpeg", "-hide_banner", "-i", str(wav_path), "-af", f"silencedetect=noise={noise_db}dB:d={min_dur}",
           "-f", "null", "-"]
    p = _run(cmd, timeout=120)
    return parse_silencedetect(p.stderr)


def analyze_prosody(wav_path: Path, frame_ms: int = 20, min_gap_s: float = 0.15, max_peaks: int = 8) -> dict:
    """stdlib wave RMS — 프레임별 음량(dB)에서 피크(최소 간격 0.3s)와 쉼 구간을 뽑는다."""
    with wave.open(str(wav_path), "rb") as w:
        sr, nch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n) if sw == 2 else b""
    dur = round(n / sr, 3) if sr else 0.0
    empty = {"duration_s": dur, "frame_ms": frame_ms, "rms_db": {"mean": None, "max": None}, "peaks": [], "gaps": []}
    if sw != 2 or not raw or not sr:
        return empty
    samples = array("h")
    samples.frombytes(raw[: len(raw) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    step = max(1, int(sr * frame_ms / 1000) * nch)
    dbs = []
    for i in range(0, len(samples), step):
        ch = samples[i:i + step]
        if not ch:
            break
        rms = math.sqrt(sum(x * x for x in ch) / len(ch))
        dbs.append(max(-96.0, 20 * math.log10(rms / 32768.0)) if rms > 0 else -96.0)
    if not dbs:
        return empty
    mean_db, max_db = sum(dbs) / len(dbs), max(dbs)
    frame_s = frame_ms / 1000.0
    peaks = []
    if max_db > -60:
        thr = max(mean_db + 3.0, max_db - 6.0)
        cand = [{"at": round(i * frame_s, 3), "rms_db": round(d, 1)} for i, d in enumerate(dbs) if d >= thr]
        for c in sorted(cand, key=lambda x: -x["rms_db"]):
            if all(abs(c["at"] - p["at"]) >= 0.3 for p in peaks):
                peaks.append(c)
            if len(peaks) >= max_peaks:
                break
        peaks.sort(key=lambda x: x["at"])
    gaps = []
    if max_db <= -90 and dur > 0:
        gaps = [{"start": 0.0, "end": dur, "dur": dur}]
    else:
        gap_thr = mean_db - 12.0
        run = None
        for i, d in enumerate(dbs + [0.0]):
            quiet = i < len(dbs) and d <= gap_thr
            if quiet and run is None:
                run = i
            elif not quiet and run is not None:
                gs, ge = round(run * frame_s, 3), round(i * frame_s, 3)
                if ge - gs >= min_gap_s:
                    gaps.append({"start": gs, "end": ge, "dur": round(ge - gs, 3)})
                run = None
    return {"duration_s": dur, "frame_ms": frame_ms, "rms_db": {"mean": round(mean_db, 1), "max": round(max_db, 1)},
            "peaks": peaks, "gaps": gaps}


AXES_SCHEMA = {
    "schema": "reference_db_v1",
    "hook": {"sec": None, "type": "question|number|scene", "on_screen_text": None, "why": ""},
    "video_and_effects": {
        "cuts": [{"idx": 1, "start": 0.0, "dur": 0.0, "role": "hook|evidence|turn|outlook", "chars": None,
                  "chars_per_sec": None, "shot": "wide|close|screen_capture",
                  "caption": {"text": "", "pos": "bottom_center", "font_px": None, "safe_bottom_px": None,
                              "words_sync": None, "emphasis_color": None}}],
        "transitions": [{"at": 0.0, "type": "hard_cut|dissolve|whip_pan", "frames": None, "intent": "", "psy": ""}],
        "zooms": [{"at": 0.0, "dur": 0.0, "from": 1.0, "to": 1.0, "target": "", "intent": "", "psy": ""}],
        "sfx": [{"at": 0.0, "kind": "ding|whoosh|pop|snap", "gain_db": None, "intent": ""}],
        "bgm": [{"from": 0.0, "to": 0.0, "mood": "tension|calm|uplift", "duck_db": None, "change_at": [], "intent": ""}],
        "captions": {"pos": None, "style": None, "karaoke": None, "emphasis_color": None}},
    "voice_delivery": {
        "voice": {"gender": "M|F", "register": "news_anchor|podcast|casual", "wpm": None, "tone": ""},
        "utterances": [{"idx": 1, "start": 0.0, "end": 0.0, "text": "",
                        "stress": [{"word": "", "at": 0.0, "level": "strong|weak", "rate": "slow|normal|fast",
                                    "pitch": "up|down|flat", "pause_ms_before": 0, "pause_ms_after": 0, "reason": ""}],
                        "breath": "in|out|none", "emotion": "단호|경계|안도|궁금|중립"}],
        "rules_extracted": [{"rule": "", "when": "", "apply": ""}]},
    "borrowed_sources": [{"kind": "article_capture|stats_chart|press_photo|quote_clip|screen_recording",
                          "at": 0.0, "dur": 0.0, "provenance": "", "credit_shown": None, "credit_text": "",
                          "license_pattern": "보도 인용|공공데이터|CC0|기타", "note": ""}],
    "remotion_mapping": {"slots": [], "media_slots": [], "motion": [], "sfx_plan": [], "not_carried": [], "gates": {}},
    "quality": {"confidence": "high|mid|low", "analyzed_by": "", "model_runs": [], "manual_check": []},
}


# 롱폼(9분 이상) 신호를 그대로 다 나열하면 무료 모델 응답 JSON 이 7,000~8,000자로 폭주하다 끝이 깨진다.
# 배열은 대표 샘플만, 문자열은 짧게 — 출력 3,000자 이내로 눌러 파싱 성공률을 올린다.
ITEMS_LIMIT_HINT = (
    "[분량 제한] 배열 항목은 축마다 대표 샘플 최대 8~10개만 쓴다(cuts·transitions·zooms·sfx·bgm·utterances·"
    "stress·rules_extracted·borrowed_sources 각각). 9분 이상 긴 영상은 신호를 균등 간격으로 골라 대표 컷 8~10개만 "
    "쓰고 전체를 나열하지 마라. 문자열 값은 20자 이내, 중첩은 1단계까지만. 출력 JSON 전체는 3,000자 이내로 유지하라."
)


def _vision_block(signals: dict) -> str:
    vc = signals.get("vision_cuts")
    if not vc:
        return ""
    return ("[Vision 키프레임 분석] 로컬 qwen3-vl:8b 가 실제 화면을 본 결과다. layout·technique 는 해당 시간대 cuts[].intent 에, "
            "borrowed_visual·why_used 는 borrowed_sources[].note 에, caption_style 은 captions 에 반영하라: "
            + json.dumps(vc, ensure_ascii=False)[:3500] + "\n")


def build_prompt(signals: dict) -> str:
    sig = json.dumps(signals, ensure_ascii=False)[:12000]
    return (
        "너는 유튜브 쇼츠/뉴스 레퍼런스 영상을 3축으로 뜯는 분석기다. 아래 [신호]는 yt-dlp·ffmpeg·로컬 prosody 로 "
        "자동 추출한 사실이다. 신호에 없는 내용은 지어내지 말고 null 로 둔다.\n"
        "아래 형식의 JSON 객체 하나만 출력하라(설명·코드펜스 금지).\n"
        "축 ① video_and_effects: 왜 여기서 컷/전환/효과를 줬는지(intent, psy). "
        "축 ② voice_delivery: utterances[].stress 로 왜 여기서 쉬고 강세를 줬는지(pause_ms_before/after, level, rate, pitch, reason), rules_extracted. "
        "축 ③ borrowed_sources: 어떤 자료(기사 캡처·차트·보도 사진·인용)를 어디서 어떻게 차용했는지(kind, at, dur, provenance, credit_shown, credit_text, license_pattern, note).\n"
        f"{ITEMS_LIMIT_HINT}\n"
        f"{_vision_block(signals)}"
        f"형식 예시(값은 자리 표시): {json.dumps(AXES_SCHEMA, ensure_ascii=False)}\n"
        f"[신호] {sig}\n"
        "출력은 최상위 키가 hook, video_and_effects, voice_delivery, borrowed_sources, remotion_mapping, quality 인 JSON 하나."
    )


# ── LLM JSON 추출·복구 ────────────────────────────────────────────────────────
_FENCE_HEAD_RE = re.compile(r"^```[A-Za-z0-9_+-]*\s*")
_FENCE_TAIL_RE = re.compile(r"\s*```\s*$")
_TRAILING_COMMA_RE = re.compile(r",(\s*[\]}])")
_DANGLING_KEY_RE = re.compile(r'[,{]\s*"[^"\n]{0,120}"\s*:\s*$')


def _strip_code_fence(text: str) -> str:
    """앞뒤 ```json ... ``` 코드펜스를 벗긴다."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = _FENCE_TAIL_RE.sub("", _FENCE_HEAD_RE.sub("", t, count=1))
    return t.strip()


def _repair_trailing_commas(text: str) -> str:
    """`{"a": 1,}` · `[1, 2,]` 같은 trailing comma 를 정리한다."""
    return _TRAILING_COMMA_RE.sub(r"\1", text)


def _drop_dangling_key(text: str) -> str:
    """출력이 잘려 값 없이 끝난 마지막 키(`, "cuts":`)를 버린다."""
    return _DANGLING_KEY_RE.sub("", text)


def _close_truncated(text: str) -> str:
    """출력 한도로 잘린 JSON 을 닫아 본다(열린 문자열·괄호 보정)."""
    stack: list[str] = []
    in_str = esc = False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch == "}":
            if stack and stack[-1] == "}":
                stack.pop()
        elif ch == "]":
            if stack and stack[-1] == "]":
                stack.pop()
    out = text + ('"' if in_str else "")
    out = re.sub(r"[,\s]+$", "", out)
    return out + "".join(reversed(stack))


def _json_candidates(body: str) -> list[str]:
    """그대로 → trailing comma 정리 → 잘린 JSON 닫기 → 값 없는 마지막 키 버리기 순으로 후보를 만든다."""
    out: list[str] = []

    def add(s: str) -> None:
        s = (s or "").strip()
        if s and s not in out:
            out.append(s)

    for base in (body, _repair_trailing_commas(body)):
        add(base)
        add(_close_truncated(base))
        add(_close_truncated(_drop_dangling_key(_repair_trailing_commas(base))))
    return out


def _extract_json(raw: str) -> dict:
    """LLM 응답 → dict. 코드펜스 제거 + `{...}` 추출 + 흔한 문법 실수 보정.

    실패 원인은 대개 끝부분이다 — trailing comma, 문자열/괄호 미닫힘(출력 한도로 잘림),
    값 없이 끝난 키. 후보를 순서대로 시도해 가장 먼저 파싱되는 dict 를 쓴다.
    """
    t = _strip_code_fence(raw)
    i = t.find("{")
    if i < 0:
        raise ValueError("JSON 객체를 찾지 못했다")
    j = t.rfind("}")
    body = t[i:j + 1] if j > i else t[i:]
    last = "빈 응답"
    for cand in _json_candidates(body):
        try:
            obj = json.loads(cand)
        except ValueError as e:  # json.JSONDecodeError
            last = f"{type(e).__name__}: {e}"
            continue
        if isinstance(obj, dict):
            return obj
        last = "JSON 최상위가 객체가 아니다"
    raise ValueError(f"JSON 파싱 실패: {last}")


def parse_llm_json(text: str) -> dict:
    """LLM 응답 문자열 → dict(내부는 _extract_json). 기존 호출부 호환용 이름."""
    return _extract_json(text)


def normalize_axes(axes: dict) -> dict:
    a = axes if isinstance(axes, dict) else {}
    ved = a.get("video_and_effects") if isinstance(a.get("video_and_effects"), dict) else {}
    vd = a.get("voice_delivery") if isinstance(a.get("voice_delivery"), dict) else {}
    rm = a.get("remotion_mapping") if isinstance(a.get("remotion_mapping"), dict) else {}
    q = a.get("quality") if isinstance(a.get("quality"), dict) else {}
    return {
        "hook": a.get("hook") if isinstance(a.get("hook"), dict) else
        {"sec": None, "type": None, "on_screen_text": None, "why": None},
        "video_and_effects": {
            "cuts": ved.get("cuts") if isinstance(ved.get("cuts"), list) else [],
            "transitions": ved.get("transitions") if isinstance(ved.get("transitions"), list) else [],
            "zooms": ved.get("zooms") if isinstance(ved.get("zooms"), list) else [],
            "sfx": ved.get("sfx") if isinstance(ved.get("sfx"), list) else [],
            "bgm": ved.get("bgm") if isinstance(ved.get("bgm"), list) else [],
            "captions": ved.get("captions") if isinstance(ved.get("captions"), dict) else
            {"pos": None, "style": None, "karaoke": None, "emphasis_color": None}},
        "voice_delivery": {
            "voice": vd.get("voice") if isinstance(vd.get("voice"), dict) else
            {"gender": None, "register": None, "wpm": None, "tone": None},
            "utterances": vd.get("utterances") if isinstance(vd.get("utterances"), list) else [],
            "rules_extracted": vd.get("rules_extracted") if isinstance(vd.get("rules_extracted"), list) else []},
        "borrowed_sources": a.get("borrowed_sources") if isinstance(a.get("borrowed_sources"), list) else [],
        "remotion_mapping": {**{"slots": [], "media_slots": [], "motion": [], "sfx_plan": [], "not_carried": [],
                                "gates": {}}, **rm},
        "quality": {"confidence": q.get("confidence"), "analyzed_by": q.get("analyzed_by"),
                    "model_runs": q.get("model_runs") if isinstance(q.get("model_runs"), list) else [],
                    "manual_check": q.get("manual_check") if isinstance(q.get("manual_check"), list) else [],
                    **({"vision": q["vision"]} if isinstance(q.get("vision"), dict) else {})},
    }


AXIS_SPLIT_ORDER = ("video_and_effects", "voice_delivery", "borrowed_sources")
SPLIT_SIGNAL_CHARS = 2000

# 3축 분할 폴백용 소형 프롬프트 — 축별 (요청문, 출력 형식, 신호로 넘길 키)
AXIS_SPLIT_SPECS: dict[str, tuple[str, dict, tuple[str, ...]]] = {
    "video_and_effects": (
        "cuts(최대 10)·transitions(최대 8)·zooms(최대 6)·sfx(최대 8)·bgm(최대 4)·captions 만 채운다. "
        "컷마다 왜 그렇게 잘랐는지(intent·psy)를 20자 이내로 적는다.",
        {"video_and_effects": AXES_SCHEMA["video_and_effects"]},
        ("video_id", "title", "duration_sec", "scene_change_sec", "silences", "prosody", "vision_cuts"),
    ),
    "voice_delivery": (
        "voice·utterances(최대 8)·rules_extracted(최대 5) 만 채운다. utterance 마다 stress 최대 4개, "
        "왜 쉬고 강세를 줬는지(reason)를 20자 이내로 적는다.",
        {"voice_delivery": AXES_SCHEMA["voice_delivery"]},
        ("video_id", "duration_sec", "silences", "prosody", "transcript"),
    ),
    "borrowed_sources": (
        "borrowed_sources(최대 8) 와 hook·remotion_mapping·quality 를 채운다. 차용 자료마다 kind·at·dur·"
        "provenance·credit_shown·license_pattern 을 짧게 적는다.",
        {"hook": AXES_SCHEMA["hook"], "borrowed_sources": AXES_SCHEMA["borrowed_sources"],
         "remotion_mapping": AXES_SCHEMA["remotion_mapping"], "quality": AXES_SCHEMA["quality"]},
        ("video_id", "title", "duration_sec", "scene_change_sec", "transcript", "vision_cuts"),
    ),
}


def _signals_for_axis(signals: dict, keys: tuple[str, ...], limit: int = SPLIT_SIGNAL_CHARS) -> str:
    """축별 분할 호출에 필요한 신호만 추려 2KB 안쪽으로 줄인다."""
    sig = signals or {}
    sub = {k: sig.get(k) for k in keys if k in sig}
    s = json.dumps(sub, ensure_ascii=False)
    return s if len(s) <= limit else s[:limit] + "…(이하 생략)"


def build_axis_prompt(axis: str, signals: dict) -> str:
    """3축 분할 폴백의 축별 소형 프롬프트(입력·출력 모두 1~2KB대)."""
    ask, shape, keys = AXIS_SPLIT_SPECS[axis]
    return (
        "너는 유튜브 쇼츠/뉴스 레퍼런스 영상을 3축으로 뜯는 분석기다. "
        f"이번 호출은 3축 중 '{axis}' 한 축만 뽑는다.\n"
        f"{ask}\n"
        "신호에 없는 내용은 지어내지 말고 null 로 둔다. 설명·코드펜스 없이 JSON 객체 하나만 출력하라.\n"
        f"형식 예시(값은 자리 표시): {json.dumps(shape, ensure_ascii=False)}\n"
        f"[신호] {_signals_for_axis(signals, keys)}\n"
        f"출력은 최상위 키 {', '.join(shape)} 만 가진 JSON 하나."
    )


def _merge_axis_parts(parts: dict) -> dict:
    """축별 응답 3개를 하나의 3축 JSON 으로 합친다(빠진 축은 normalize_axes 가 기본값으로 매운다)."""
    merged: dict = {}
    for axis, obj in (parts or {}).items():
        if not isinstance(obj, dict):
            continue
        val = obj.get(axis)
        if axis == "video_and_effects":
            merged[axis] = val if isinstance(val, dict) else {
                k: obj[k] for k in ("cuts", "transitions", "zooms", "sfx", "bgm", "captions") if k in obj}
        elif axis == "voice_delivery":
            merged[axis] = val if isinstance(val, dict) else {
                k: obj[k] for k in ("voice", "utterances", "rules_extracted") if k in obj}
        else:
            merged[axis] = val if isinstance(val, list) else []
    for obj in (parts or {}).values():
        if not isinstance(obj, dict):
            continue
        for k in ("hook", "remotion_mapping", "quality"):
            if k not in merged and isinstance(obj.get(k), (dict, list)):
                merged[k] = obj[k]
    q = merged.get("quality") if isinstance(merged.get("quality"), dict) else {}
    checks = q.get("manual_check") if isinstance(q.get("manual_check"), list) else []
    if "3축 분할 폴백(축별 3회 호출)으로 생성" not in checks:
        checks.append("3축 분할 폴백(축별 3회 호출)으로 생성")
    q["manual_check"] = checks
    merged["quality"] = q
    return merged


def analyze_axis_split(signals: dict | None = None, *, generate_fn=None, runs: list | None = None,
                       first_error: str = "") -> tuple[dict, dict]:
    """통합 호출이 JSON 파싱에 2회 실패했을 때의 폴백.

    video_and_effects / voice_delivery / borrowed_sources(+hook·remotion_mapping·quality) 3개의
    소형 프롬프트로 나누어 각각 호출하고(축별 1회 복구 재시도) 합친다.
    7,700자짜리 응답 하나를 받는 대신 1~2KB 응답 셋을 받으므로 무료 모델 파싱 성공률이 훨씬 높다.
    """
    gen = generate_fn or gemini_text.generate
    signals = signals or {}
    runs = runs if runs is not None else []
    parts: dict[str, dict] = {}
    raw_parts: dict[str, str] = {}
    providers: list[str] = []
    for axis in AXIS_SPLIT_ORDER:
        prompt = build_axis_prompt(axis, signals)
        obj, last_err = None, first_error
        for attempt in range(2):
            p = prompt if attempt == 0 else (
                prompt + "\n\n[복구 재시도] 이전 응답이 JSON 으로 파싱되지 않았다. 오류: " + str(last_err)[:200] +
                "\n코드펜스·설명 없이 JSON 객체 하나만 다시 출력하라.")
            r = gen(p, task_type="json") or {}
            runs.append({"model": r.get("model") or r.get("provider") or "unknown", "at": _now(), "axis": axis})
            text = r.get("text")
            if not text:
                last_err = "빈 응답: " + str(r.get("error") or "")[:200]
                continue
            raw_parts[axis] = text
            try:
                obj = parse_llm_json(text)
            except ValueError as e:
                last_err = f"{type(e).__name__}: {e}"
                continue
            providers.append(r.get("provider") or r.get("model") or "unknown")
            break
        if not isinstance(obj, dict):
            raise RuntimeError(f"3축 분할 폴백({axis}) 실패: {str(last_err)[:300]}")
        parts[axis] = obj
    axes = _merge_axis_parts(parts)
    info = {"analyzed_by": "split(3축)", "provider": providers[-1] if providers else None, "model": None,
            "runs": runs, "split": True, "providers": providers,
            "raw_text": json.dumps(raw_parts, ensure_ascii=False)[:8000]}
    return axes, info


def analyze_three_axes(signals: dict | None = None, *, prompt: str | None = None,
                       generate_fn=None) -> tuple[dict, dict]:
    """무료 체인으로 3축 JSON 생성.

    1차 통합 호출 → JSON 파싱 실패 시 1회 복구 재시도 → 그래도 실패하면 analyze_axis_split
    (축별 소형 프롬프트 3회) 폴백으로 복구한다. 클로드 호출 없음.
    """
    gen = generate_fn or gemini_text.generate
    signals = signals or {}
    prompt = prompt or build_prompt(signals)
    runs, last_err, text, saw_text = [], "", "", False
    for attempt in range(2):
        p = prompt if attempt == 0 else (
            prompt + "\n\n[복구 재시도] 이전 응답이 JSON 으로 파싱되지 않았다. 오류: " + last_err[:200] +
            "\n코드펜스·설명 없이 JSON 객체 하나만 다시 출력하라.")
        r = gen(p, task_type="json") or {}
        runs.append({"model": r.get("model") or r.get("provider") or "unknown", "at": _now()})
        if not r.get("text"):
            last_err = "빈 응답: " + str(r.get("error") or "")[:200]
            continue
        text = r["text"]
        saw_text = True
        try:
            axes = parse_llm_json(text)
            info = {"analyzed_by": r.get("provider") or r.get("model") or "unknown",
                    "provider": r.get("provider"), "model": r.get("model"), "runs": runs, "raw_text": text}
            return axes, info
        except ValueError as e:
            last_err = f"{type(e).__name__}: {e}"
    if saw_text:  # 모델이 뭔가 뱉었는데 JSON 이 깨졌다 → 3축 분할로 복구
        return analyze_axis_split(signals, generate_fn=gen, runs=runs, first_error=last_err)
    raise RuntimeError(f"3축 JSON 파싱 실패(2회): {last_err[:300]}")


def _int(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _uploaded(v):
    s = str(v or "")
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if re.fullmatch(r"\d{8}", s) else (s or None)


def build_record(*, video_id: str, meta: dict, axes: dict, model_info: dict, collected_at: str | None = None) -> dict:
    meta = meta or {}
    a = normalize_axes(axes)
    channel = meta.get("uploader_id") or meta.get("channel_id") or meta.get("channel")
    channel_title = meta.get("channel") or meta.get("uploader") or meta.get("channel_title")
    source = {
        "platform": "youtube", "channel": channel, "channel_title": channel_title, "video_id": video_id,
        "title": meta.get("title") or "", "url": meta.get("webpage_url") or f"https://www.youtube.com/watch?v={video_id}",
        "views": _int(meta.get("view_count")), "likes": _int(meta.get("like_count")),
        "comments": _int(meta.get("comment_count")), "uploaded": _uploaded(meta.get("upload_date")),
        "duration_sec": _float(meta.get("duration")), "language": meta.get("language") or None,
        "collected_at": collected_at or _now(), "thumbnail": meta.get("thumbnail") or None,
    }
    q = a["quality"]
    q["analyzed_by"] = q.get("analyzed_by") or model_info.get("analyzed_by")
    q.setdefault("model_runs", [])
    q["model_runs"].extend(x for x in model_info.get("runs") or [] if x not in q["model_runs"])
    record = {
        "schema": ref_db.SCHEMA, "id": f"yt_{video_id}", "source": source,
        "hook": a["hook"], "video_and_effects": a["video_and_effects"], "voice_delivery": a["voice_delivery"],
        "borrowed_sources": a["borrowed_sources"], "remotion_mapping": a["remotion_mapping"], "quality": q,
    }
    ref_db.validate_record(record)
    return record


def format_summary(record: dict, saved: dict) -> str:
    s, v, q = record.get("source") or {}, record.get("video_and_effects") or {}, record.get("quality") or {}
    vd = record.get("voice_delivery") or {}
    kinds = sorted({str(b.get("kind")) for b in record.get("borrowed_sources") or [] if isinstance(b, dict)})
    sha = saved.get("sha256") or ""
    lines = [
        f"[ref_analyze] {record.get('id')} — {s.get('title')}",
        f"  views={s.get('views')} duration_sec={s.get('duration_sec')} channel={s.get('channel_title')}",
        f"  cuts={len(v.get('cuts') or [])} transitions={len(v.get('transitions') or [])} "
        f"zooms={len(v.get('zooms') or [])} sfx={len(v.get('sfx') or [])}",
        f"  utterances={len(vd.get('utterances') or [])} rules={len(vd.get('rules_extracted') or [])}",
        f"  borrowed_sources={len(record.get('borrowed_sources') or [])} kinds={kinds}",
        f"  analyzed_by={q.get('analyzed_by')} confidence={q.get('confidence')}",
        f"  saved={saved.get('path')} duplicate={bool(saved.get('duplicate'))} sha256={(sha[:16] + '…') if sha else '-'}",
    ]
    return "\n".join(lines)


def _s(v) -> str:
    return "" if v is None else " ".join(str(v).split())[:200]

def _vision_cut(cuts: list, t: float) -> dict:
    best, best_diff = None, None
    for c in cuts:
        if not isinstance(c, dict):
            continue
        try:
            start, dur = float(c.get("start") or 0), float(c.get("dur") or 0)
        except (TypeError, ValueError):
            continue
        if start - 0.25 <= t <= start + max(dur, 0) + 0.25:
            return c
        diff = abs(start - t)
        if best_diff is None or diff < best_diff:
            best, best_diff = c, diff
    if best is not None and best_diff is not None and best_diff <= 1.0:
        return best
    new = {"idx": len(cuts) + 1, "start": round(t, 3), "dur": 0.0, "role": "evidence", "shot": "wide", "caption": {}}
    cuts.append(new)
    return new


def _vision_borrow(borrowed: list, t: float, visual: str, why: str) -> None:
    note = (visual + " — " + why) if (visual and why) else (why or visual)
    for b in borrowed:
        if not isinstance(b, dict):
            continue
        try:
            at = float(b.get("at") or 0)
            dur = float(b.get("dur") or 0)
        except (TypeError, ValueError):
            continue
        if at - 1.5 <= t <= at + max(dur, 0) + 1.5:
            b["note"] = note[:300]
            return
    borrowed.append({"kind": "screen_capture", "at": round(t, 3), "dur": 0.0, "provenance": "", "credit_shown": None, "credit_text": "", "license_pattern": "기타", "note": note[:300]})


def keyframe_times(cut_times, duration, max_frames: int = 8) -> list[float]:
    try:
        dur = float(duration or 0)
    except (TypeError, ValueError):
        dur = 0.0
    vals = []
    if cut_times is not None:
        for _t in cut_times:
            try:
                _v = float(_t)
            except (TypeError, ValueError):
                continue
            if _v >= 0 and (dur <= 0 or _v < dur):
                vals.append(round(_v, 3))
    vals = sorted(set(vals))
    if not vals:
        if dur > 0 and max_frames > 0:
            return [_v for _v in [round(dur * (i + 0.5) / max_frames, 3) for i in range(max_frames)] if _v < dur]
        return []
    if max_frames <= 0:
        return []
    if len(vals) > max_frames:
        if max_frames == 1:
            return [vals[0]]
        n = len(vals)
        idx = sorted(set(round(i * (n - 1) / (max_frames - 1)) for i in range(max_frames)))
        return [vals[i] for i in idx]
    return vals


def subtitles_by_ts(transcript, duration, times, window: float = 1.5) -> dict:
    text = str(transcript or "")
    try:
        dur = float(duration or 0)
    except (TypeError, ValueError):
        dur = 0.0
    out = {}
    for t in times or []:
        try:
            tf = float(t)
        except (TypeError, ValueError):
            continue
        key = round(tf, 3)
        if not text or dur <= 0:
            out[key] = ""
        else:
            a = int(len(text) * max(0.0, tf - window) / dur)
            b = int(len(text) * min(dur, tf + window) / dur)
            out[key] = text[a:b].strip()
    return out


def merge_vision(axes: dict, vision_cuts: list) -> dict:
    items = [v for v in (vision_cuts or []) if isinstance(v, dict)][:8]
    if not items or not isinstance(axes, dict):
        return axes
    ved = axes.get("video_and_effects")
    if not isinstance(ved, dict):
        ved = axes["video_and_effects"] = {}
    cuts = ved.get("cuts")
    if not isinstance(cuts, list):
        cuts = ved["cuts"] = []
    borrowed = axes.get("borrowed_sources")
    if not isinstance(borrowed, list):
        borrowed = axes["borrowed_sources"] = []
    caps = ved.get("captions")
    if not isinstance(caps, dict):
        caps = ved["captions"] = {}
    styles: list = []
    used = 0
    for it in items:
        try:
            t = float(it.get("t"))
        except (TypeError, ValueError):
            continue
        used += 1
        cut = _vision_cut(cuts, t)
        lay, tech = _s(it.get("layout")), _s(it.get("technique"))
        intent = " · ".join(x for x in (lay, tech) if x)[:200]
        if intent:
            cut["intent"] = intent
        style = _s(it.get("caption_style"))
        if style:
            styles.append(style)
            cc = cut.get("caption")
            if not isinstance(cc, dict):
                cc = cut["caption"] = {}
            if not cc.get("emphasis_color"):
                cc["emphasis_color"] = style[:80]
            if not caps.get("style"):
                caps["style"] = style[:120]
        visual, why = _s(it.get("borrowed_visual")), _s(it.get("why_used"))
        if visual or why:
            _vision_borrow(borrowed, t, visual, why)
    if styles:
        caps["vision_emphasis"] = " · ".join(dict.fromkeys(styles))[:240]
    q = axes.get("quality")
    if not isinstance(q, dict):
        q = axes["quality"] = {}
    q["vision"] = {"model": ref_vision.VISION_MODEL, "frames": used}
    return axes


def analyze(target: str, *, dry_run: bool = False, force: bool = False, db_path=None, db_dir=None,
            generate_fn=None, use_vision: bool = True) -> dict:
    video_id = parse_video_id(target)
    url = f"https://www.youtube.com/watch?v={video_id}"
    if dry_run:
        plan = {"dry_run": True, "video_id": video_id, "url": url, "network": False, "llm": False,
                "vision": bool(use_vision),
                "steps": ["yt-dlp 메타·자막·임시 미디어", "ffmpeg scene/silence", "stdlib prosody(피크·쉼)",
                          "무료 체인 3축 JSON(SHORTS_CLOUD_FIRST=1)", "ref_db JSON+SQLite 저장", "임시 파일 삭제"]}
        if use_vision:
            plan["steps"].insert(3, "로컬 qwen3-vl:8b 키프레임 Vision(최대 8장, 448px)")
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return {"ok": True, "dry_run": True, "video_id": video_id}
    if not force and ref_db.record_exists(video_id, db_path=db_path, db_dir=db_dir):
        print(f"[ref_analyze] 이미 분석된 video_id={video_id} — 건너뜀(--force 로 덮어쓰기)")
        return {"ok": True, "duplicate": True, "video_id": video_id}
    prev_cf = os.environ.get("SHORTS_CLOUD_FIRST")
    os.environ["SHORTS_CLOUD_FIRST"] = "1"
    tmp = Path(tempfile.mkdtemp(prefix="ref_analyze_"))
    try:
        meta = fetch_metadata(video_id)
        transcript = fetch_subtitles(video_id, tmp)
        media = download_media(video_id, tmp)
        cut_times = detect_scene_changes(media)
        vision_cuts = []
        if use_vision:
            try:
                vt = keyframe_times(cut_times, meta.get("duration"))
                frames = ref_vision.extract_keyframes(media, vt, tmp / "kf", max_frames=8, size=448)
                subs = subtitles_by_ts(transcript, meta.get("duration"), [f.get("t") for f in frames])
                vision_cuts = ref_vision.analyze_keyframes(frames, subs, model=ref_vision.VISION_MODEL,
                                                           ollama_url=ref_vision.OLLAMA_URL)
            except Exception:
                vision_cuts = []
        wav = extract_wav(media, tmp / "audio.wav")
        silences = detect_silences(wav)
        prosody = analyze_prosody(wav)
        signals = {"video_id": video_id, "title": meta.get("title"), "channel": meta.get("channel"),
                   "views": meta.get("view_count"), "duration_sec": meta.get("duration"),
                   "scene_change_sec": cut_times, "silences": silences, "prosody": prosody,
                   "transcript": (transcript or "")[:4000]}
        if use_vision:
            signals["vision_cuts"] = vision_cuts
        prompt = build_prompt(signals)
        axes, model_info = analyze_three_axes(signals, prompt=prompt, generate_fn=generate_fn or gemini_text.generate)
        if vision_cuts and isinstance(axes, dict):
            merge_vision(axes, vision_cuts)
        record = build_record(video_id=video_id, meta=meta, axes=axes, model_info=model_info)
        saved = ref_db.save_record(record, db_path=db_path, db_dir=db_dir, overwrite=force)
        summary = format_summary(record, saved)
        print(summary)
        return {"ok": True, "duplicate": bool(saved.get("duplicate")), "record": record, "saved": saved,
                "summary": summary}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if prev_cf is None:
            os.environ.pop("SHORTS_CLOUD_FIRST", None)
        else:
            os.environ["SHORTS_CLOUD_FIRST"] = prev_cf


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m studio.ref_analyze",
                                 description="#373 무료 모델 전용 레퍼런스 영상 3축 분석 (클로드 0회)")
    ap.add_argument("target", help="유튜브 URL 또는 video_id")
    ap.add_argument("--dry-run", action="store_true", help="네트워크·yt-dlp·ffmpeg·LLM 호출 없이 계획만 출력")
    ap.add_argument("--force", action="store_true", help="이미 분석된 video_id 도 덮어쓴다")
    ap.add_argument("--db", default=None, help="SQLite 경로(기본 data/ref_pipeline.db)")
    ap.add_argument("--db-dir", default=None, help="JSON 저장 폴더(기본 data/reference_db)")
    ap.add_argument("--no-vision", action="store_true", help="로컬 qwen3-vl:8b 키프레임 Vision 분석 끄기")
    a = ap.parse_args(argv)
    try:
        analyze(a.target, dry_run=a.dry_run, force=a.force, db_path=a.db, db_dir=a.db_dir,
                use_vision=not a.no_vision)
        return 0
    except Exception as e:
        print(f"[ref_analyze] 실패: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
