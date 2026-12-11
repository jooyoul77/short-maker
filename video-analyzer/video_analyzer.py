"""유튜브 URL 1개 → 1페이지 요약·적용 판단 리포트 (작업 지시서 #208).

영상은 저장하지 않는다. 자막이 없을 때만 오디오를 임시로 받아 전사하고 바로 지운다.
외부 패키지·프로젝트 모듈은 쓰는 자리에서 import 한다(--selftest 는 아무 파이썬에서 돈다).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
WORK = ROOT / "work" / "video_analyzer"
LOGS = HERE / "logs"
PROMPT = HERE / "prompt.txt"
KST = timezone(timedelta(hours=9))

OLLAMA_URL = "http://127.0.0.1:11434"
OLLAMA_MODELS = ("qwen3:14b", "gemma4:12b", "qwen3.5:9b")
OLLAMA_TIMEOUT = 300
WHISPER_SIZE = "large-v3"          # studio/pipeline/align.py 와 같은 값
CHUNK_LIMIT, CHUNK_SIZE = 8000, 3000
MAX_LINES, MAX_CHARS = 60, 3500

SOURCE_LABELS = {
    "a": "유튜브 한국어 자막",
    "b": "유튜브 영어 자막(LLM 번역)",
    "c-ko": "유튜브 한국어 자막",
    "c-en": "유튜브 영어 자막(LLM 번역)",
    "d": "STT(faster-whisper, vad)",
    "e": "자막 없음",
}
ENGLISH_NOTE = "영어 자막이므로 한국어로 옮겨 분석"
SECRET_RE = re.compile(r"AIza[0-9A-Za-z_\-]{10,}|AQ\.[0-9A-Za-z_\-]{10,}|sk-[A-Za-z0-9_\-]{16,}|Bearer\s+\S+")
KEY_ENV = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
HYPE = {"최강": "상위권", "무조건": "반드시", "완벽": "온전"}
ID_RE = re.compile(r"(?:youtu\.be/|[?&]v=|youtube\.com/(?:shorts|embed|live|v)/)([A-Za-z0-9_-]{11})")
BOT_RE = re.compile(r"sign in to confirm|not a bot", re.I)


# ------------------------------------------------------------------ 공통
def mask(text: str) -> str:
    text = SECRET_RE.sub("<key>", str(text or ""))
    for name in KEY_ENV:
        value = (os.environ.get(name) or "").strip()
        if len(value) > 8:
            text = text.replace(value, "<key>")
    return text


def soften(text: str) -> str:
    for word, repl in HYPE.items():
        text = text.replace(word, repl)
    return text


def say(msg: str) -> None:
    print(mask(msg), flush=True)


def err_text(e: BaseException, n: int = 200) -> str:
    return mask(" ".join(f"{type(e).__name__}: {e}".split()))[:n]


def video_id(url: str) -> str:
    m = ID_RE.search(url)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url.strip()):
        return url.strip()
    raise ValueError("유튜브 영상 ID를 URL에서 찾지 못했습니다")


class Run:
    """실행 1회의 기록(run.json)."""

    def __init__(self, url: str, vid: str):
        self.start = time.time()
        self.cookies_used = False
        self.data = {"url": url, "video_id": vid, "at": datetime.now(KST).isoformat(timespec="seconds"),
                     "subtitle_step": None, "subtitle_chars": 0, "engine": None, "model": None,
                     "seconds": {}, "retries": 0, "failures": [], "notes": []}

    def timed(self, name: str, fn):
        t = time.time()
        try:
            return fn()
        finally:
            sec = round(time.time() - t, 1)
            self.data["seconds"][name] = round(self.data["seconds"].get(name, 0) + sec, 1)
            say(f"[{name}] {sec}s")

    def fail(self, step: str, reason: str) -> None:
        self.data["failures"].append({"step": step, "reason": mask(reason)[:300]})
        say(f"  ({step} 실패) {reason[:300]}")

    def note(self, text: str) -> None:
        self.data["notes"].append(mask(text))
        say(f"  {text}")


# ------------------------------------------------------------------ yt-dlp
def ytdlp(args: list[str], run: Run, timeout: int = 600) -> str:
    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "--no-playlist", *args]
    env = dict(os.environ, PYTHONUTF8="1")

    def go(extra):
        return subprocess.run(cmd[:3] + extra + cmd[3:], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env)

    r = go([])
    if r.returncode and BOT_RE.search(r.stderr or "") and not run.cookies_used:
        run.cookies_used = True
        run.data["retries"] += 1
        r = go(["--cookies-from-browser", "chrome"])
        run.note(f"yt-dlp 봇 확인 → --cookies-from-browser chrome 1회 재시도: {'성공' if not r.returncode else '실패'}")
    if r.returncode:
        raise RuntimeError(" ".join((r.stderr or r.stdout or "").split())[-300:])
    return r.stdout


def fetch_meta(url: str, run: Run) -> dict:
    keys = ("title", "channel", "upload_date", "duration", "view_count")
    try:
        j = json.loads(ytdlp(["--skip-download", "--dump-single-json", url], run, 180))
        return {k: j.get(k) for k in keys}
    except Exception as e:
        run.fail("meta", err_text(e, 300))
        run.data["retries"] += 1
    try:
        fmt = "\t".join(f"%({k})s" for k in keys)
        line = ytdlp(["--skip-download", "--print", fmt, url], run, 180).strip().splitlines()[0]
        return {k: (None if v == "NA" else v) for k, v in zip(keys, line.split("\t"))}
    except Exception as e:
        run.fail("meta-print", err_text(e, 300))
        return {}


# ------------------------------------------------------------------ 자막
def clean_lines(lines) -> str:
    """태그·[음악] 류 제거, 연속 중복 제거 후 이어붙인다."""
    out: list[str] = []
    for raw in lines:
        s = html.unescape(re.sub(r"<[^>]*>", "", raw))
        s = re.sub(r"\[[^\]]{0,20}\]|[♪♫]", " ", s).replace(">>", " ")
        s = " ".join(s.split())
        if s and (not out or s != out[-1]):
            out.append(s)
    return " ".join(out)


def parse_subs(text: str) -> str:
    """vtt/srt → 순수 텍스트."""
    lines, in_cue = [], False
    for line in text.replace("\r", "").split("\n"):
        if "-->" in line:
            in_cue = True
        elif not line:
            in_cue = False
        elif in_cue and not line.strip().isdigit():
            lines.append(line)
    return clean_lines(lines)


def via_api(vid: str, langs: list[str]) -> str:
    from youtube_transcript_api import YouTubeTranscriptApi
    return clean_lines(s.text for s in YouTubeTranscriptApi().fetch(vid, languages=langs))


def via_ytdlp_subs(url: str, wdir: Path, run: Run) -> tuple[str, str]:
    for old in [*wdir.glob("sub.*.vtt"), *wdir.glob("sub.*.srt")]:
        old.unlink()
    error = None
    try:
        ytdlp(["--write-auto-subs", "--write-subs", "--sub-langs", "ko.*,en.*", "--skip-download",
               "-o", str(wdir / "sub.%(ext)s"), url], run)
    except Exception as e:          # 일부 언어만 429 여도 받은 파일은 쓴다
        error = e
    for lang in ("ko", "en"):
        files = sorted([*wdir.glob(f"sub.{lang}*.vtt"), *wdir.glob(f"sub.{lang}*.srt")], key=lambda p: len(p.name))
        for f in files:
            text = parse_subs(f.read_text(encoding="utf-8", errors="replace"))
            if text:
                return text, f"c-{lang}"
    if error:
        raise error
    raise RuntimeError("ko/en 자막 파일 없음")


def decode_16k(path: Path):
    import numpy as np
    exe = shutil.which("ffmpeg")
    if not exe:
        from studio.pipeline import ffmpeg as ff
        ff.ensure_tools()
        exe = shutil.which("ffmpeg")
    r = subprocess.run([exe, "-v", "error", "-i", str(path), "-ar", "16000", "-ac", "1", "-f", "s16le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def via_stt(url: str, wdir: Path, run: Run, keep_audio: bool) -> str:
    try:
        run.timed("download_audio", lambda: ytdlp(["-f", "bestaudio", "-o", str(wdir / "audio.%(ext)s"), url], run, 900))
        files = list(wdir.glob("audio.*"))
        if not files:
            raise RuntimeError("오디오 파일이 생기지 않음")
        audio = decode_16k(files[0])

        def go(device: str, ctype: str) -> str:
            from faster_whisper import WhisperModel
            model = WhisperModel(WHISPER_SIZE, device=device, compute_type=ctype, local_files_only=True)
            segs, _ = model.transcribe(audio, language="ko", vad_filter=True)
            return clean_lines(s.text for s in segs)

        def stt() -> str:
            try:
                return go("cuda", "int8_float16")
            except Exception as e:
                run.note(f"CUDA 실패 → CPU(int8) 재시도: {err_text(e, 100)}")
                run.data["retries"] += 1
                return go("cpu", "int8")

        text = run.timed("stt", stt)
        if not text:
            raise RuntimeError("전사 결과가 비어 있음")
        return text
    finally:
        if not keep_audio:
            for f in wdir.glob("audio.*"):
                f.unlink()
            left = len(list(wdir.glob("audio.*")))
            run.note(f"오디오 삭제 확인: 남은 파일 {left}개")


def get_transcript(url: str, vid: str, wdir: Path, run: Run, keep_audio: bool) -> tuple[str, str]:
    steps = (
        ("a", lambda: (via_api(vid, ["ko", "ko-KR"]), "a")),
        ("b", lambda: (via_api(vid, ["en"]), "b")),
        ("c", lambda: via_ytdlp_subs(url, wdir, run)),
        ("d", lambda: (via_stt(url, wdir, run, keep_audio), "d")),
    )
    for name, fn in steps:
        try:
            text, code = run.timed(f"subtitle_{name}", fn)
            if not text:
                raise RuntimeError("빈 자막")
            return text, code
        except Exception as e:
            run.fail(name, err_text(e, 300))
    return "", "e"


# ------------------------------------------------------------------ 요약 엔진
def ollama_chat(model: str, prompt: str, run: Run) -> str:
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "think": False, "options": {"temperature": 0.2, "num_ctx": 8192}}
    while True:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT) as res:
                text = (json.load(res).get("message") or {}).get("content") or ""
        except urllib.error.HTTPError as e:
            if e.code in (400, 404) and "think" in body:
                del body["think"]
                run.data["retries"] += 1
                continue
            raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}") from None
        text = re.sub(r"(?s)<think>.*?</think>", "", text).strip()
        if not text:
            raise RuntimeError("응답이 비어 있음")
        return text


def ollama_installed() -> list[str]:
    with urllib.request.urlopen(f"{OLLAMA_URL}/api/tags", timeout=10) as res:
        return [m.get("name") for m in json.load(res).get("models") or []]


def build_prompt(template: str, transcript: str, english: bool) -> str:
    if english:
        transcript = f"({ENGLISH_NOTE})\n{transcript}"
    return template.replace("{transcript}", transcript)


def ask_ollama(model_arg: str | None, template: str, transcript: str, english: bool, run: Run) -> tuple[str, str]:
    installed = ollama_installed()
    chain = [model_arg] if model_arg else [m for m in OLLAMA_MODELS if m in installed]
    if not chain:
        raise RuntimeError("로컬 모델 없음")
    last = None
    for model in chain[:2]:         # 실패하면 다른 모델로 1회만 더
        try:
            body = transcript
            if len(body) > CHUNK_LIMIT:
                parts = [body[i:i + CHUNK_SIZE] for i in range(0, len(body), CHUNK_SIZE)]
                run.note(f"전사문 {len(body)}자 → {len(parts)}구간 요약 후 판단")
                body = "\n".join(ollama_chat(model, "다음 자막 구간을 한국어 5줄로 요약해. 자막에 없는 내용은 쓰지 마.\n\n" + p, run)
                                 for p in parts)
            return ollama_chat(model, build_prompt(template, body, english), run), model
        except Exception as e:
            last = e
            run.fail(f"ollama:{model}", err_text(e))
            run.data["retries"] += 1
    raise RuntimeError(err_text(last))


def summarize(args, transcript: str, english: bool, run: Run) -> str:
    template = PROMPT.read_text(encoding="utf-8")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    if args.engine in ("auto", "gemini"):
        try:
            from studio import gemini_text
            if gemini_text.api_key():
                res = gemini_text.generate(build_prompt(template, transcript, english))
                run.data["retries"] += max(0, res.get("calls", 1) - 1)
                if res.get("text"):
                    if res.get("error"):
                        run.note(f"Gemini 경고: {res['error'][:200]}")
                    run.data.update(engine="gemini", model=res["model"])
                    return res["text"]
                run.fail("gemini", str(res.get("error"))[:200])
            else:
                run.fail("gemini", "GEMINI_API_KEY 미설정")
        except Exception as e:
            run.fail("gemini", err_text(e))
    if args.engine in ("auto", "ollama"):
        try:
            text, model = ask_ollama(args.model, template, transcript, english, run)
            run.data.update(engine="ollama", model=model)
            return text
        except Exception as e:
            run.fail("ollama", err_text(e))
    return ""


# ------------------------------------------------------------------ 리포트
def fmt_duration(v) -> str:
    try:
        sec = int(float(v))
    except (TypeError, ValueError):
        return "?"
    return f"{sec // 60:02d}:{sec % 60:02d}"


def fmt_date(v) -> str:
    v = str(v or "")
    return f"{v[:4]}-{v[4:6]}-{v[6:]}" if re.fullmatch(r"\d{8}", v) else "?"


def render_report(url: str, now: datetime, meta: dict, source: str, run_data: dict, body: str) -> str:
    views = str(meta.get("view_count") or "")
    views = f"{int(views):,}" if views.isdigit() else "?"
    engine = f"{run_data['engine']} · {run_data['model']}" if run_data.get("engine") else "없음"
    if run_data.get("engine") == "ollama" and any(f["step"] == "gemini" for f in run_data.get("failures", [])):
        engine += " (Gemini 실패 후 폴백)"
    if not body:
        why = [f"{f['step']}: {f['reason']}" for f in run_data.get("failures", [])]
        if source == "e":
            head = f"자막 없음, STT 실패: {(why[-1] if why else '원인 기록 없음')[:200]}"
        else:
            head = "요약 엔진 없음"
        body = "\n".join([head, "", *[f"- {w[:200]}" for w in why]])
    lines = [
        f"원본: {url} · 분석: {now:%Y-%m-%d %H:%M} (KST)",
        "",
        f"- {meta.get('title') or '제목 확인 실패'} / {meta.get('channel') or '?'} / 업로드 {fmt_date(meta.get('upload_date'))}"
        f" / 길이 {fmt_duration(meta.get('duration'))} / 조회수 {views}",
        f"- 자막: {SOURCE_LABELS[source]}",
        f"- 요약 엔진: {engine}",
        "",
        body.strip(),
        "",
    ]
    return mask(soften("\n".join(lines)))


def save_run(path: Path, data: dict) -> None:
    try:
        runs = json.loads(path.read_text(encoding="utf-8"))["runs"]
    except (OSError, ValueError, KeyError):
        runs = []
    runs.append(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(mask(json.dumps({"runs": runs}, ensure_ascii=False, indent=2)) + "\n", encoding="utf-8")


# ------------------------------------------------------------------ 실행
def analyze(args) -> int:
    vid = video_id(args.url)
    wdir = WORK / vid
    wdir.mkdir(parents=True, exist_ok=True)
    run = Run(args.url, vid)
    meta_file, text_file, info_file = wdir / "meta.json", wdir / "transcript.txt", wdir / "transcript_info.json"

    cached = args.reuse_cache and text_file.is_file() and info_file.is_file() and meta_file.is_file()
    if cached:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        transcript = text_file.read_text(encoding="utf-8")
        source = json.loads(info_file.read_text(encoding="utf-8"))["source"]
        run.note("전사·메타 캐시 재사용")
    else:
        meta = run.timed("meta", lambda: fetch_meta(args.url, run))
        meta_file.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        transcript, source = get_transcript(args.url, vid, wdir, run, args.keep_audio)
        if transcript:
            text_file.write_text(transcript, encoding="utf-8")
            info_file.write_text(json.dumps({"source": source}), encoding="utf-8")
    run.data.update(subtitle_step=source, subtitle_chars=len(transcript), cached=cached)
    say(f"자막: {source} ({SOURCE_LABELS[source]}) {len(transcript)}자")

    english = source in ("b", "c-en")
    body = run.timed("llm", lambda: summarize(args, transcript, english, run)) if transcript else ""

    now = datetime.now(KST)
    report = render_report(args.url, now, meta, source, run.data, body)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{now:%Y-%m-%d}_{vid}.md"
    out.write_text(report, encoding="utf-8")

    n_lines, n_chars = len(report.splitlines()), len(report)
    run.data.update(report=out.name, report_lines=n_lines, report_chars=n_chars)
    if n_lines > MAX_LINES or n_chars > MAX_CHARS:
        run.note(f"1페이지 기준 초과: {n_lines}줄 {n_chars}자")
    total = round(time.time() - run.start, 1)
    download = sum(run.data["seconds"].get(k, 0) for k in ("meta", "download_audio", "subtitle_a", "subtitle_b",
                                                           "subtitle_c"))
    run.data["seconds"].update(total=total, excluding_download=round(total - download, 1))
    save_run(LOGS / f"{now:%Y-%m-%d}_{vid}.run.json", run.data)
    say(f"리포트: {out} ({n_lines}줄 {n_chars}자) · 엔진 {run.data['engine']}/{run.data['model']}")
    say(f"단계별 초: {run.data['seconds']} · 다운로드 제외 {run.data['seconds']['excluding_download']}s")
    return 0 if body else 2


def selftest() -> int:
    vtt = ("WEBVTT\n\n00:00:00.000 --> 00:00:01.000\n<c>첫 문장</c>\n[음악]\n\n"
           "00:00:01.000 --> 00:00:02.000\n첫 문장\n둘째 &amp; 문장\n")
    assert parse_subs(vtt) == "첫 문장 둘째 & 문장"
    assert video_id("https://youtu.be/abcdefghijk") == "abcdefghijk"
    fake = "AIza" + "x" * 30
    run_data = {"engine": "ollama", "model": "fixture", "failures": [{"step": "gemini", "reason": "429"}]}
    now = datetime(2026, 1, 2, 3, 4, tzinfo=KST)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "r.md"
        out.write_text(render_report("https://youtu.be/abcdefghijk", now,
                                     {"title": "시험", "duration": 65, "view_count": 1234, "upload_date": "20260101"},
                                     "a", run_data, f"판정: 불가 {fake} Bearer abc.def"), encoding="utf-8")
        text = out.read_text(encoding="utf-8")
    assert text.startswith("원본: https://youtu.be/abcdefghijk · 분석: 2026-01-02 03:04 (KST)")
    assert fake not in text and "abc.def" not in text and "<key>" in text
    assert "01:05" in text and "1,234" in text and "폴백" in text
    assert "자막 없음, STT 실패" in render_report("u", now, {}, "e", {"failures": []}, "")
    assert "{transcript}" in PROMPT.read_text(encoding="utf-8")
    print("SELFTEST OK")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="유튜브 영상 요약·적용 판단 (1페이지 리포트)")
    ap.add_argument("--url")
    ap.add_argument("--reuse-cache", action="store_true", help="전사·메타 재사용")
    ap.add_argument("--engine", choices=("auto", "gemini", "ollama"), default="auto")
    ap.add_argument("--model", help="Ollama 모델명")
    ap.add_argument("--out-dir", default=str(HERE / "reports"))
    ap.add_argument("--keep-audio", action="store_true", help="디버그용")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if args.selftest:
        return selftest()
    if not args.url:
        ap.error("--url 이 필요합니다")
    return analyze(args)


if __name__ == "__main__":
    raise SystemExit(main())
