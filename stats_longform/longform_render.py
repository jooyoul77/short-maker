"""longform_render — 16:9 통계 롱폼 조립 (1920x1080 · 30fps).

흐름: script.json → ① FLUX 배경 컷(네이비/골드, 정지) → ② 문장별 TTS(Qwen3-TTS 소희 배치, 실패 시 edge-tts) + 아나운서 마스터링
      → ③ 챕터별 [배경 켄번즈 / 차트 애니메이션+정지 유지] 장면 + 넷플릭스식 자막(16자·마침표 없음) 렌더(챕터 단위 이어하기)
      → ④ 챕터 concat + 내레이션·BGM 믹스(-14 LUFS) → 최종 mp4 · 썸네일 → rendered/ (+ 드라이브 shorts-queue/rendered/)
I2V 영상 생성 없음(정적 배경 + 데이터 그래프) — 가볍게 돌린다.

  python -m stats_longform.longform_render [--only-chapters ch1] [--reuse] [--no-upload] [--skip-images] [--engine edge]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from stats_longform.chart_animator import render_chart_clip, render_split_clip, W, H, FPS, GOLD, NAVY  # noqa: E402

from stats_longform.common import ECON_TTS_SPEED, atempo_for, tts_speed  # noqa: E402

EP = "stats_01_wealth_gap"
WORK = ROOT / "work" / "stats_01"
OUT_DIR = ROOT / "rendered"
DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
FONT_BOLD = r"C:\Windows\Fonts\malgunbd.ttf"
BGM = ROOT / "assets" / "bgm" / "calm_econ_loop.wav"
GAP_S, CH_GAP_S, LEAD_S = 0.40, 1.0, 0.8
LAYOUTS_ON = os.environ.get("LAYOUTS_ON", "0") == "1"      # #319 — 기본 OFF


def trim_tail(pcm: bytes, rate: int, thresh_db: float = -30.0, keep_sec: float = 0.20) -> bytes:
    """#307: 문장 wav 끝의 긴 무음(룸톤·숨소리 꼬리)을 잘라 자막이 말보다 길어지는 사고를 막는다.

    캐시된 pcm 에도 적용되므로 재합성 없이 오디오와 자막이 함께 짧아진다. 0.4초보다 짧아지면 손대지 않는다.
    """
    import array
    a = array.array("h")
    a.frombytes(pcm)
    lim = 32768 * (10 ** (thresh_db / 20))
    win = max(1, int(rate * 0.02))
    end = len(a)
    while end > 0:
        seg = a[max(0, end - win):end]
        if any(abs(x) > lim for x in seg):
            break
        end -= win
    trimmed = a[:min(len(a), end + int(rate * keep_sec))]
    return pcm if len(trimmed) < int(rate * 0.40) else trimmed.tobytes()
VOICE_INSTRUCT = "차분하고 신뢰감 있는 경제 다큐 내레이터 톤으로, 또박또박 또렷하게, 숫자는 천천히"
STILL_SUFFIX = ("deep navy blue and gold color palette, cinematic infographic atmosphere, 50mm lens, f/8, sharp focus, "
                "clean composition, no people, no hands, no faces, no text, no letters, no numbers, no logos")
NEG = "people, person, hands, fingers, faces, text, letters, numbers, watermark, logo, caption, blurry, distorted"


GATE_LOG: dict = {}


def log(m: str):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def run(cmd: list, cwd=None, quiet=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError("실패: " + " ".join(map(str, cmd))[:300] + "\n" + (r.stderr or "")[-800:])
    return r


def ff(args: list, cwd=None):
    return run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], cwd=cwd)


# ---------------------------------------------------------------- ① 배경 이미지
def cover_fit(src: Path, dst: Path, size=(W, H)):
    from PIL import Image
    im = Image.open(src).convert("RGB")
    r = max(size[0] / im.width, size[1] / im.height)
    im = im.resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    l, t = (im.width - size[0]) // 2, (im.height - size[1]) // 2
    im.crop((l, t, l + size[0], t + size[1])).save(dst)


SUB_MV, SUB_FS = 38, 60     # 자막 하단 여백·글자 크기 (4호기: 뉴스 하단 바 위로 올림)
NEWS_ON = False             # 작업 지시서 #108: 뉴스 보도 스타일(좌상단 섹션 태그 + 하단 헤드라인 바)
EPISODE = "01"      # --episode 02 → episodes_02, 03 → episodes_03 (배경 프롬프트·TTS 읽기 정규화·썸네일)


def make_images(keys: list[str], reuse: bool) -> dict[str, Path]:
    if EPISODE == "07":
        from stats_longform.episodes_auto_jp_rates import BG_PROMPTS
    elif EPISODE == "06":
        from stats_longform.episodes_auto_fomc import BG_PROMPTS
    elif EPISODE == "05":
        from stats_longform.episodes_auto_tax import BG_PROMPTS
    elif EPISODE == "04":
        from stats_longform.episodes_auto_ev import BG_PROMPTS
    elif EPISODE == "03":
        from stats_longform.episodes_03 import BG_PROMPTS
    elif EPISODE == "02":
        from stats_longform.episodes_02 import BG_PROMPTS
    else:
        from stats_longform.episodes_01 import BG_PROMPTS
    from ai_gateway import router, registry
    img = WORK / "bg"
    img.mkdir(parents=True, exist_ok=True)
    out, models = {}, None
    for i, k in enumerate(keys):
        raw, dst = img / f"{k}_raw.png", img / f"{k}.png"
        if not (reuse and raw.exists()):
            models = models or registry.detect_installed()
            log(f"FLUX 배경 생성 {k}")
            res = router.route_and_run("image_product", {
                "model": "flux2_klein_4b", "prompt": f"{BG_PROMPTS[k]}, {STILL_SUFFIX}", "negative": NEG,
                "seed": 5100 + i * 11, "width": 1344, "height": 768, "out_path": str(raw)}, models=models)
            if not res.get("ok"):
                r = res.get("result") or {}
                raise RuntimeError(f"배경 {k} 생성 실패: {r.get('error') or res.get('error')}")
        cover_fit(raw, dst)
        out[k] = dst
    return out


def free_comfy():
    """TTS 에 VRAM 을 넘기기 위해 ComfyUI 모델 해제."""
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:8188/free", json.dumps({"unload_models": True, "free_memory": True}).encode(),
                                     {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
    except Exception:
        pass


def grade_bg(src: Path, dst: Path):
    """하단 자막 가독용 그라데이션 + 살짝 어둡게 (배경 컷용)."""
    from PIL import Image, ImageEnhance
    import numpy as np
    im = ImageEnhance.Brightness(Image.open(src).convert("RGB")).enhance(0.82)
    a = np.asarray(im, dtype=np.float32)
    g = np.linspace(0, 1, H)[:, None, None]
    a *= (1 - 0.55 * np.clip((g - 0.62) / 0.38, 0, 1))
    Image.fromarray(a.clip(0, 255).astype("uint8")).save(dst)


# ---------------------------------------------------------------- ② 음성
def split_sentences(text: str) -> list[str]:
    out = []
    for line in text.split("\n"):
        out += [s.strip() for s in re.split(r"(?<=[.?!])\s+", line.strip()) if s.strip()]
    return out


def _tts_batch(items: list[dict], engine: str):
    if engine == "anchor_v2":                       # #300: 잠근 성우 복제. 폴백 없음(실패=중단)
        from studio.tools import anchor_voice as av
        if not av.available():
            raise RuntimeError("anchor_v2 사용 불가(잠금 sha·tts_venv·모델 중 하나 없음) — 폴백하지 않는다")
        log(f"Qwen3-TTS 참조 복제 {len(items)}문장 (anchor_v2_seed202_pause)")
        r = av.batch(items, engine="qwen", fallback=None, log=log)
        if r.get("engine") != "qwen3_tts_clone":
            raise RuntimeError(f"anchor_v2 합성 실패: {str(r.get('error'))[:200]} — edge 폴백 금지")
        return "qwen3_tts_clone"
    jobs =WORK / "tts_jobs.json"
    jobs.write_text(json.dumps({"speaker": "Sohee", "language": "Korean", "instruct": VOICE_INSTRUCT, "items": items},
                               ensure_ascii=False), encoding="utf-8")
    py = ROOT / "tts_venv" / "Scripts" / "python.exe"
    if engine == "qwen" and py.exists():
        log(f"Qwen3-TTS 배치 합성 {len(items)}문장 (소희)")
        from ai_gateway.vram_guard import free_gpu
        free_gpu(comfy=False, log=lambda m: log("  " + m))
        p = subprocess.Popen([str(py), str(ROOT / "tools" / "qwen3_tts_batch_worker.py"), "--jobs", str(jobs)],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        last = ""
        for line in p.stdout:
            if line.startswith("PROGRESS") and int(line.split()[1].split("/")[0]) % 20 == 0:
                log("  " + line.strip())
            last = line if line.startswith("RESULT") else last
        p.wait()
        if p.returncode == 0:
            return "qwen3_tts"
        log("  Qwen3-TTS 실패 → edge-tts 폴백: " + last[:200])
    if engine == "qwen":                        # #408: 소희 지정인데 SunHi 로 바뀌는 것 차단
        from ai_gateway.voice_guard import block_fallback
        block_fallback("qwen3_tts", "edge_sunhi", "Qwen3-TTS 실패/tts_venv 없음", log=log)
    from ai_gateway import econ_voice         # #267: 경제 채널 기본 성우(SunHi +15%·+3Hz)
    return econ_voice.speak_many(items, log=log)["engine"]   # #409: gemini_kore 또는 qwen3_tts_clone


TTS_OVERRIDE: dict[str, str] = {}      # 작업 지시서 #110: 게이트가 보정한 문장 {원래 읽기: 새 읽기}


def _speak(s: str, *, natural: bool = False) -> str:
    out = _spoken(s, natural)
    return TTS_OVERRIDE.get(out, out)


def _spoken(s: str, natural: bool = False) -> str:
    """화면 자막 문장 → 읽기용 (2호기만: 소수점은 '삼 점 칠오', 알파벳 약어는 한글 발음)."""
    from stats_longform.common import tts_text   # 작업 지시서 #80: 전 호기 숫자 한글 읽기(자막은 원문 숫자)
    if EPISODE == "07":
        from stats_longform.episodes_auto_jp_rates import TTS_REPLACE, spoken_fix
        for a_, b_ in TTS_REPLACE:
            s = s.replace(a_, b_)
        return spoken_fix(tts_text(s, natural=True))    # #299: 소수·단위 띄어 읽기
    if EPISODE == "06":
        from stats_longform.episodes_auto_fomc import TTS_REPLACE
        from stats_longform.episodes_auto_ev import spoken_fix
        for a_, b_ in TTS_REPLACE:
            s = s.replace(a_, b_)
        return spoken_fix(tts_text(s, natural=natural))
    if EPISODE == "05":
        from stats_longform.episodes_auto_tax import TTS_REPLACE, spoken_fix
        for a_, b_ in TTS_REPLACE:
            s = s.replace(a_, b_)
        return spoken_fix(tts_text(s, natural=natural))
    if EPISODE == "04":
        from stats_longform.episodes_auto_ev import TTS_REPLACE, spoken_fix
        for a_, b_ in TTS_REPLACE:
            s = s.replace(a_, b_)
        return spoken_fix(tts_text(s, natural=natural))
    if EPISODE == "02":
        s = s.replace("FOMC", "에프오엠씨").replace("FRED", "프레드").replace("25bp", "이십오 비피")
    if EPISODE == "03":
        from stats_longform.episodes_03 import TTS_REPLACE, spoken_fix
        for a_, b_ in TTS_REPLACE:
            s = s.replace(a_, b_)
        return spoken_fix(tts_text(s, natural=natural))
    return tts_text(s, natural=natural)


def make_voice(script: dict, chapters: list[dict], engine: str, reuse: bool) -> dict:
    """문장 wav → 챕터별 48kHz mono 이어붙이기(문장 간 0.3s). 반환: 챕터별 문장 타이밍(챕터 시작 기준 초)."""
    from ai_gateway.audio_mastering import master_econ_anchor_voice
    from ai_gateway import econ_voice
    want_qwen = engine == "qwen"
    want_clone = engine == "anchor_v2"
    vd = WORK / "voice" / ("clone" if want_clone else ("qwen" if want_qwen else "sunhi"))
    vd.mkdir(parents=True, exist_ok=True)
    items, sent_map = [], {}
    for ch in chapters:
        ss = split_sentences(ch["narration"])
        sent_map[ch["id"]] = ss
        for i, s in enumerate(ss):
            items.append({"text": _speak(s), "out": str(vd / f"{ch['id']}_{i:03d}.wav")})
    eng = _tts_batch(items, engine)
    if eng == "edge_sunhi" and (want_qwen or want_clone):     # qwen 실패 → SunHi 폴백: 폴더·속도를 SunHi 기준으로
        log("Qwen3-TTS 미사용 → edge_sunhi 폴백")
    eng_eff = {"qwen3_tts": "qwen3_tts", "qwen3_tts_clone": "qwen3_tts_clone", "gemini_kore": "gemini_kore"}.get(str(eng), "edge_sunhi")
    if eng_eff in ("gemini_kore", "qwen3_tts_clone"):      # 다른 엔진의 캐시 wav_48k 와 섞이지 않게
        for old in vd.glob("*_48k_x*.wav"):
            old.unlink()
    speed = tts_speed(eng_eff)
    lead_sil = 0.0 if eng_eff == "edge_sunhi" else 0.03
    timing, tracks = {}, []
    rate = 48000
    for ci, ch in enumerate(chapters):
        frames, t, cues = [], 0.0, []
        sil = lambda sec: b"\x00\x00" * int(rate * sec)  # noqa: E731
        if ci == 0:
            frames.append(sil(LEAD_S))
            t += LEAD_S
        for i, s in enumerate(sent_map[ch["id"]]):
            src = vd / f"{ch['id']}_{i:03d}.wav"
            pcm = vd / f"{ch['id']}_{i:03d}_48k_x{speed:.2f}.wav"   # 속도별 캐시(#91)
            if not pcm.exists():
                ff(["-i", str(src), "-af", f"silenceremove=start_periods=1:start_threshold=-48dB:start_silence={lead_sil:g},"
                    "areverse,silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse"
                    + ("" if speed == 1.0 else "," + atempo_for(eng_eff)),
                    "-ar", str(rate), "-ac", "1", "-sample_fmt", "s16", str(pcm)])
            with wave.open(str(pcm)) as w:
                data = w.readframes(w.getnframes())
            data = trim_tail(data, rate)          # #307
            dur = len(data) / 2 / rate
            cues.append({"text": s, "start": t, "end": t + dur})
            frames += [data, sil(GAP_S)]
            t += dur + GAP_S
        frames.append(sil(CH_GAP_S - GAP_S if ci < len(chapters) - 1 else 1.2))
        t += (CH_GAP_S - GAP_S) if ci < len(chapters) - 1 else 1.2
        wp = vd / f"{ch['id']}_all.wav"
        with wave.open(str(wp), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(b"".join(frames))
        timing[ch["id"]] = {"duration": t, "cues": cues, "wav": str(wp)}
        tracks.append(wp)
    # 챕터 wav → 전체 → 마스터링
    full = WORK / "narration_raw.wav"
    with wave.open(str(full), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        for tp in tracks:
            with wave.open(str(tp)) as r:
                w.writeframes(r.readframes(r.getnframes()))
    mastered = WORK / "narration.wav"
    m = master_econ_anchor_voice(full, mastered)
    _aj = _nat_audio_notes(script, mastered)
    return {"engine": eng, "tts_speed": speed, "tts_engine": eng_eff,
            "tts_voice": ("Kore" if eng_eff == "gemini_kore" else ("econ_kshape_b" if not want_clone else "anchor_v2_seed202_pause") if eng_eff == "qwen3_tts_clone"
                          else (econ_voice.VOICE if eng_eff == "edge_sunhi" else "Sohee")),
            "lufs": m.get("lufs"), "true_peak": m.get("true_peak"),
            "timing": timing, "narration": str(mastered), "mastering": {k: m.get(k) for k in ("ok", "lufs", "loudness") if k in m},
            **({"audio_judge": _aj} if _aj else {})}


def _nat_audio_notes(script: dict, narration: Path) -> dict | None:
    """#298: 롱폼 대본 말맛 검수(경고만, llm 없음) + 앞 90초 제미나이 음성 감수 1콜. 어떤 실패도 렌더를 막지 않는다."""
    try:
        from studio import audio_judge_gemini as ajg
        from studio import script_naturalness as sn
        sn.render_check(script, WORK, profile="longform")
        first = ((script.get("chapters") or [{}])[0].get("narration") or "")[:600]
        r = ajg.judge(Path(narration), script=first, profile="longform", max_sec=90, work=WORK, name=WORK.name)
        return {k: r.get(k) for k in ("status", "score", "verdict", "one_line", "model", "reason")}
    except Exception:
        return None


# ---------------------------------------------------------------- 자막
def cue_lines(text: str, limit: int = 16) -> list[str]:
    """한 줄 16자 이내(공백 단위로 끊고, 긴 어절은 강제 분할). 줄 끝 마침표·쉼표 제거."""
    t = re.sub(r"[\"“”]", "", text).strip()
    words, lines, cur = t.split(), [], ""
    for w in words:
        while len(w) > limit:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(w[:limit])
            w = w[limit:]
        if not cur:
            cur = w
        elif len(cur) + 1 + len(w) <= limit:
            cur += " " + w
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return [re.sub(r"[.,]+$", "", x) for x in lines]


def _ts(sec: float) -> str:
    cs = int(round(sec * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def build_ass(cues: list[dict], path: Path) -> dict:
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
            "[V4+ Styles]\nFormat: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
            "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
            f"Style: Default,Malgun Gothic,{SUB_FS},&H00FFFFFF,&H000000FF,&H00200E06,&H96000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,{SUB_MV},1\n\n"
            "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n")
    ev, max_cps, max_len, n = [], 0.0, 0, 0
    for c in cues:
        lines = cue_lines(c["text"])
        tot = sum(len(x) for x in lines) or 1
        t = c["start"]
        span = c["end"] - c["start"] + GAP_S * 0.6        # 문장 끝 직후 잠깐 더 보여 준다
        for ln in lines:
            d = span * len(ln) / tot
            ev.append(f"Dialogue: 0,{_ts(t)},{_ts(t + d)},Default,,0,0,0,,{ln}")
            max_cps = max(max_cps, len(ln.replace(' ', '')) / d)
            max_len, n = max(max_len, len(ln)), n + 1
            t += d
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")
    return {"cues": n, "max_line_chars": max_len, "max_cps": round(max_cps, 1)}


def write_srt(chapters: list[dict], timing: dict, out: Path) -> Path:
    """번인 자막(build_ass)과 같은 시간의 .srt — 업로드 게이트의 자막 숫자·타이밍 검사용 (작업 지시서 #110)."""
    def ts(x: float) -> str:
        ms = int(round(x * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    blocks, off = [], 0.0
    for ch in chapters:
        for c in timing[ch["id"]]["cues"]:
            lines = cue_lines(c["text"])
            tot = sum(len(x) for x in lines) or 1
            t = off + c["start"]
            span = c["end"] - c["start"] + GAP_S * 0.6
            for ln in lines:
                d = span * len(ln) / tot
                blocks.append(f"{len(blocks) + 1}\n{ts(t)} --> {ts(t + d)}\n{ln}\n")
                t += d
        off += timing[ch["id"]]["duration"]
    out.write_text("\n".join(blocks), encoding="utf-8")
    return out


def fade_filter(no_in: bool, no_out: bool, dur: float, si: int, n_plan: int, on: bool | None = None) -> str:
    """#319 — on 이면 컷 경계 하드컷(챕터 첫/마지막 컷만 0.25초), off 면 현행 0.35초 검정 페이드."""
    on = LAYOUTS_ON if on is None else on
    if on:
        return ",".join(x for x in ("fade=t=in:st=0:d=0.25" if si == 0 else None,
                                     f"fade=t=out:st={max(dur - 0.25, 0):.2f}:d=0.25" if si == n_plan - 1 else None) if x) or "null"
    return ",".join(x for x in (None if no_in else "fade=t=in:st=0:d=0.35",
                                 None if no_out else f"fade=t=out:st={max(dur - 0.35, 0):.2f}:d=0.35") if x) or "null"


# ---------------------------------------------------------------- 화면 배치 검사·컷 목록 (작업 지시서 #111)
def ui_boxes(chapters: list[dict], pip: bool = True) -> list[dict]:
    """앵커 PIP · 하단 뉴스 바 · 자막(16자 한 줄) · 차트 핵심 수치의 화면 좌표. pip=False 면 PIP 상자만 뺀다."""
    from stats_longform.chart_animator import number_boxes, split_number_boxes
    boxes = []
    if pip:
        from vtuber_overlay import PIP_LONGFORM as P
        boxes.append({"kind": "pip", "name": "앵커 PIP", "shape": "circle",
                      "box": [W - P["margin_r"] - P["d"], H - P["margin_b"] - P["d"], W - P["margin_r"], H - P["margin_b"]]})
    sub_w = min(16 * SUB_FS, W - 120)
    boxes.append({"kind": "subtitle", "name": "자막", "box": [(W - sub_w) // 2, H - SUB_MV - round(SUB_FS * 1.2),
                                                           (W + sub_w) // 2, H - SUB_MV]})
    if NEWS_ON and any(c.get("news") for c in chapters):
        lower_h = 78
        if LAYOUTS_ON:
            from stats_longform.layouts import LOWER_H as lower_h  # noqa: N811  (순환 import 회피: 켤 때만)
        boxes.append({"kind": "news_bar", "name": "뉴스 하단 바", "box": [0, H - lower_h, W, H]})
    for ch in chapters:
        for sc in ch["scenes"]:
            found = (number_boxes(sc["chart"]) if sc.get("chart") else
                     split_number_boxes(sc["split"]) if sc.get("split") else [])
            boxes += [{"kind": "chart_number", "name": f"{ch['id']} 수치 '{b['name']}'", "box": b["box"]} for b in found]
    return boxes


def write_cuts(chapters: list[dict], timing: dict, boxes: list[dict], out: Path) -> Path:
    """모든 컷·챕터 전환 시각(영상 전체 기준) — 업로드 게이트의 전수 프레임 검사용."""
    cuts, off = [], 0.0
    for ch in chapters:
        cuts += [{"t": round(off + p["start"], 3), "dur": round(p["dur"], 3), "type": p["type"], "chapter": ch["id"]}
                 for p in scene_plan(ch, timing[ch["id"]])]
        off += timing[ch["id"]]["duration"]
    out.write_text(json.dumps({"duration": round(off, 3), "cuts": cuts, "ui_boxes": boxes}, ensure_ascii=False),
                   encoding="utf-8")
    return out


def check_facts(script: dict, report: Path) -> dict:
    """대본·자막·차트 숫자 ↔ facts/<에피소드>/research_facts.json. 실패하면 report 에 남긴다."""
    from ai_gateway.fact_check import fact_whitelist_check, facts_path, format_report, script_texts
    rep = fact_whitelist_check(script_texts(script), facts_path(Path(__file__).resolve().parent, script.get("episode", "")))
    if rep["ok"]:
        report.unlink(missing_ok=True)
    else:
        for line in format_report(rep):
            log(line)
        report.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


# ---------------------------------------------------------------- ③ 장면 / 챕터
def scene_plan(ch: dict, timing: dict) -> list[dict]:
    """가중치 → 시간. 경계는 가장 가까운 문장 시작에 맞추고, 장면마다 최소 3.5초."""
    D = timing["duration"]
    starts = [c["start"] for c in timing["cues"]]
    ws = [s["weight"] for s in ch["scenes"]]
    tot, acc, bounds = sum(ws), 0.0, [0.0]
    for w in ws[:-1]:
        acc += w / tot * D
        cand = min(starts, key=lambda x: abs(x - acc)) if starts else acc
        bounds.append(max(cand, bounds[-1] + 3.5))
    bounds.append(D)
    plan = [dict(sc, start=bounds[i], dur=bounds[i + 1] - bounds[i]) for i, sc in enumerate(ch["scenes"])]
    return split_long_scenes(plan, ch["scenes"][0].get("bg"))


def split_long_scenes(plan: list[dict], fallback_bg: str | None, max_sec: float = 4.0) -> list[dict]:
    """작업 지시서 #80: 한 화면 정지 4초 초과 금지. 긴 장면은 ≤4초 조각으로 쪼갠다(#96: 조각마다 화면 요소가 바뀐다).
    - chart: 첫 조각만 차트 애니메이션, 이후 조각은 '마지막 프레임 줌(hold)'과 cut_bgs 컷어웨이를 번갈아
    - split: 계속 줌·숫자 유지(이어지는 조각), 3조각마다 cut_bgs 컷어웨이
    - bg: cut_bgs 가 있으면 조각마다 다른 배경으로 교차"""
    import math
    out = []
    for sc in plan:
        n = max(1, math.ceil(sc["dur"] / max_sec - 1e-9))
        cuts = sc.get("cut_bgs") or []
        if n == 1:
            out.append(dict(sc, k=0))
            continue
        step = sc["dur"] / n
        for k in range(n):
            piece = dict(sc, start=sc["start"] + k * step, dur=step, k=k, t_off=k * step)
            if k > 0 and sc["type"] == "chart":
                if k % 2 == 0 and cuts:
                    piece = {"type": "bg", "bg": cuts[(k // 2 - 1) % len(cuts)], "weight": sc.get("weight", 1.0), "start": piece["start"], "dur": step, "k": k}
                else:
                    piece = dict(piece, type="hold", cont=True)
            elif k > 0 and sc["type"] == "split":
                if k % 3 == 2 and cuts:
                    piece = {"type": "bg", "bg": cuts[(k // 3) % len(cuts)], "weight": sc.get("weight", 1.0), "start": piece["start"], "dur": step, "k": k}
                else:
                    piece = dict(piece, cont=True)
            elif k > 0 and sc["type"] == "bg" and cuts:
                piece = dict(piece, bg=([sc.get("bg")] + cuts)[k % (len(cuts) + 1)])
            out.append(piece)
    for i, sc in enumerate(out):
        sc["variant"] = f"{sc['type']}_{'l' if i % 2 else 'r'}"
    return out


def gate_items(plan: list[dict]) -> list[dict]:
    """리듬 게이트용: 차트는 종류(bars·kpis·line…)까지 구분해 1분당 시각 요소 종류를 센다."""
    return [dict(p, type=(f"chart_{p['chart']['kind']}" if p.get("type") == "chart" and p.get("chart") else p.get("type"))) for p in plan]


def scene_bg_keys(sc: dict) -> set[str]:
    ks = {sc["bg"]} if sc.get("bg") else set()
    ks |= set(sc.get("cut_bgs") or [])
    if sc.get("split"):
        ks |= {sc["split"]["left"]["bg"], sc["split"]["right"]["bg"]}
    return ks


def title_card(ch_no: int, title: str, dst: Path):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f1, f2 = ImageFont.truetype(FONT_BOLD, 40), ImageFont.truetype(FONT_BOLD, 92)
    d.rounded_rectangle((110, 330, 124, 560), 7, fill=GOLD)
    d.text((160, 338), f"CHAPTER {ch_no}", font=f1, fill=GOLD, stroke_width=3, stroke_fill=(5, 10, 25))
    d.text((160, 400), title, font=f2, fill=(240, 245, 255), stroke_width=5, stroke_fill=(5, 10, 25))
    im.save(dst)


def watermark(dst: Path):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((W - 60, 44), "숫자로 읽는 세상", font=ImageFont.truetype(FONT_BOLD, 30), fill=(242, 184, 75, 200), anchor="ra",
           stroke_width=2, stroke_fill=(5, 10, 25, 200))
    im.save(dst)


def news_overlay(news: dict, dst: Path):
    """뉴스 보도 그래픽(#108): 좌상단 섹션 태그 + 하단 헤드라인 로어 서드 바(속보 칩·헤드라인·출처) + 우상단 채널 워터마크."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fb = lambda sz: ImageFont.truetype(FONT_BOLD, sz)  # noqa: E731
    tag = news["tag"]
    f = fb(34)
    tw = d.textlength(tag, font=f)
    d.rounded_rectangle((36, 24, 36 + tw + 60, 80), 10, fill=(196, 28, 44, 245))
    d.rectangle((36, 24, 46, 80), fill=(255, 255, 255, 255))
    d.text((36 + 30, 52), tag, font=f, fill=(255, 255, 255, 255), anchor="lm")
    d.text((W - 48, 52), "숫자로 읽는 세상", font=fb(30), fill=(242, 184, 75, 220), anchor="rm", stroke_width=2, stroke_fill=(5, 10, 25, 200))
    y0 = H - 78
    d.rectangle((0, y0, W, H), fill=(7, 14, 36, 238))
    d.rectangle((0, y0, W, y0 + 4), fill=(242, 184, 75, 255))
    d.rectangle((0, y0 + 4, 170, H), fill=(196, 28, 44, 255))
    d.text((85, y0 + 41), "리포트", font=fb(32), fill=(255, 255, 255, 255), anchor="mm")
    head = news["headline"]
    fh = 40
    while fh > 28 and ImageFont.truetype(FONT_BOLD, fh).getlength(head) > 1100:
        fh -= 2
    d.text((196, y0 + 42), head, font=fb(fh), fill=(255, 255, 255, 255), anchor="lm")
    src = "출처 " + news["src"]
    fs = 22
    while fs > 15 and ImageFont.truetype(FONT_BOLD, fs).getlength(src) > 520:
        fs -= 1
    d.text((W - 30, y0 + 42), src, font=fb(fs), fill=(170, 184, 214, 255), anchor="rm")
    im.save(dst)


def render_chapter(ci: int, ch: dict, timing: dict, bgs: dict[str, Path], reuse: bool) -> Path:
    cd = WORK / "chapters"
    sd = cd / ch["id"]
    sd.mkdir(parents=True, exist_ok=True)
    final = cd / f"{ch['id']}.mp4"
    if reuse and final.exists():
        return final
    D = timing["duration"]
    plan = scene_plan(ch, timing)
    from ai_gateway.quality_gate import check_plan
    gate = check_plan(gate_items(plan))
    GATE_LOG[ch["id"]] = {"pieces": len(plan), "max_piece_sec": round(max(p["dur"] for p in plan), 2), "passes": gate["passes"],
                          "warnings": gate["warnings"], "kinds": sorted({g["type"] for g in gate_items(plan)})}
    for w in gate["warnings"]:
        log(f"  [{ch['id']}] {w}")
    if not gate["passes"]:
        raise RuntimeError(f"[{ch['id']}] 리듬 게이트 실패: {gate['reasons']}")
    parts, first_bg, last_png = [], not ch.get("no_title"), None
    for si, sc in enumerate(plan):
        clip = sd / f"s{si}.mp4"
        dur = sc["dur"]
        nxt = plan[si + 1] if si + 1 < len(plan) else None
        no_in = bool(sc.get("cont")) and sc["type"] in ("hold", "split")        # 같은 장면의 이어지는 조각: 검은 페이드 없이 이어붙인다
        no_out = bool(nxt and nxt.get("cont") and nxt["type"] in ("hold", "split"))
        fade = fade_filter(no_in, no_out, dur, si, len(plan))
        if sc["type"] in ("bg", "hold"):
            if sc["type"] == "hold":
                g = last_png
            else:
                g = sd / f"s{si}_bg.png"
                grade_bg(bgs[sc["bg"]], g)
            frames = int(dur * FPS) + 1
            zexp = f"1.0+0.1*on/{frames}" if sc["type"] == "bg" else f"1.0+0.045*on/{frames}"
            vf = (f"scale=5760:3240:flags=lanczos,zoompan=z='{zexp}':x='iw/2-(iw/zoom/2)+({'-' if si % 2 else ''}108)*on/{frames}'"
                  f":y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},{fade},format=yuv420p")
            ff(["-loop", "1", "-i", str(g), "-vf", vf, "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "16", str(clip)])
            if first_bg and sc["type"] == "bg":
                first_bg = False
                tc = sd / "title.png"
                title_card(ci + 1, ch["title"], tc)
                tmp = sd / f"s{si}_t.mp4"
                ff(["-i", str(clip), "-loop", "1", "-i", str(tc), "-filter_complex",
                    "[1]format=rgba,fade=t=in:st=0.4:d=0.6:alpha=1,fade=t=out:st=4.6:d=0.6:alpha=1[t];[0][t]overlay=shortest=1,format=yuv420p",
                    "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(tmp)])
                tmp.replace(clip)
        elif sc["type"] == "split":
            raw = sd / f"s{si}_split.mp4"
            render_split_clip(sc["split"], bgs, raw, dur, t0=sc.get("t_off", 0.0), flip=bool(si % 2), still_png=sd / f"s{si}_last.png")
            ff(["-i", str(raw), "-vf", f"{fade},format=yuv420p", "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
                "-crf", "16", str(clip)])
        else:
            base = sd / f"s{si}_anim.mp4"
            bgp = bgs.get(sc.get("bg") or "", None) or bgs[ch["scenes"][0].get("bg") or next(iter(bgs))]
            last_png = sd / f"s{si}_last.png"
            render_chart_clip(sc["chart"], base, bg_path=bgp, anim_sec=min(4.5, dur - 0.5), still_png=last_png)
            ff(["-i", str(base), "-vf", f"tpad=stop_mode=clone:stop_duration={dur:.3f},{fade},format=yuv420p", "-t", f"{dur:.3f}",
                "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", str(clip)])
        parts.append(clip)
    lst = sd / "list.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    ass = f"{ch['id']}.ass"
    sub_info = build_ass(timing["cues"], sd / ass)
    wm = sd / "wm.png"
    if NEWS_ON and ch.get("news"):
        news_overlay(ch["news"], wm)
    else:
        watermark(wm)
    fonts = WORK / "fonts"
    fonts.mkdir(exist_ok=True)
    shutil.copy2(FONT_BOLD, fonts / "malgunbd.ttf")
    shutil.copy2(r"C:\Windows\Fonts\malgun.ttf", fonts / "malgun.ttf")
    # cwd 를 장면 폴더로 두고 상대 경로만 써서 윈도우 경로 이스케이프 문제를 피한다
    shutil.copytree(fonts, sd / "fonts", dirs_exist_ok=True)
    ff(["-f", "concat", "-safe", "0", "-i", "list.txt", "-i", "wm.png", "-filter_complex",
        f"[0][1]overlay=0:0,subtitles={ass}:fontsdir=fonts,format=yuv420p[v]", "-map", "[v]", "-t", f"{D:.3f}", "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-an", str(final.resolve())], cwd=sd)
    (sd / "subs_info.json").write_text(json.dumps(sub_info), encoding="utf-8")
    return final


# ---------------------------------------------------------------- ④ 합치기·오디오·썸네일
def mix_audio(narr: Path, total: float, dst: Path):
    ff(["-i", str(narr), "-stream_loop", "-1", "-i", str(BGM), "-filter_complex",
        f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.11,afade=t=in:d=3,afade=t=out:st={total - 5:.2f}:d=5,atrim=0:{total:.2f}[b];"
        f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo[n];[n][b]amix=inputs=2:duration=first:normalize=0,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11[a]", "-map", "[a]", "-t", f"{total:.2f}", "-c:a", "aac", "-b:a", "192k", str(dst)])


def make_thumb(bg: Path, dst: Path):
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance
    import numpy as np
    im = Image.open(bg).convert("RGB").resize((1280, 720), Image.LANCZOS)
    im = ImageEnhance.Brightness(im).enhance(0.75)
    a = np.asarray(im, dtype=np.float32)
    g = np.clip(1 - np.linspace(0, 1, 1280) / 0.8, 0, 1)[None, :, None]          # 왼쪽을 어둡게(글자 가독)
    a = a * (1 - 0.7 * g) + np.array([8, 16, 40], dtype=np.float32) * 0.7 * g
    im = Image.fromarray(a.clip(0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    f = lambda s: ImageFont.truetype(FONT_BOLD, s)  # noqa: E731
    sk = dict(stroke_width=7, stroke_fill=(6, 12, 30))
    d.rounded_rectangle((60, 70, 74, 190), 6, fill=GOLD)
    d.text((95, 66), "순자산 5억 시대", font=f(56), fill=(235, 242, 255), **sk)
    d.text((95, 134), "숫자로 읽는 세상", font=f(32), fill=GOLD, stroke_width=3, stroke_fill=(6, 12, 30))
    d.text((60, 215), "상위 10%가", font=f(104), fill=(255, 255, 255), **sk)
    d.text((55, 318), "47%", font=f(215), fill=GOLD, stroke_width=10, stroke_fill=(6, 12, 30))
    d.text((64, 548), "쥐었다", font=f(92), fill=(255, 255, 255), **sk)
    d.text((64, 668), "2026.12.03 국가데이터처 발표 기준", font=f(26), fill=(200, 212, 235), stroke_width=3, stroke_fill=(6, 12, 30))
    im.save(dst)


def publish(files: list[Path], upload: bool) -> dict:
    OUT_DIR.mkdir(exist_ok=True)
    rep = {}
    for f in files:
        shutil.copy2(f, OUT_DIR / f.name)
    rep["local"] = str(OUT_DIR)
    if upload:
        try:
            DRIVE_OUT.mkdir(parents=True, exist_ok=True)
            for f in files:
                tmp = DRIVE_OUT / (f.name + ".part")
                shutil.copy2(f, tmp)
                tmp.replace(DRIVE_OUT / f.name)
            rep["uploaded_to"] = str(DRIVE_OUT)
        except Exception as e:  # noqa: BLE001
            rep["upload_error"] = str(e)
    return rep


PREVIEW_SEC = 30.0
PREVIEW_CPS = 6.5            # 한국어 내레이션 대략 초당 글자 수(공백 제외) — 10분 판정용
LONGFORM_MIN_SEC = 600.0


def _finish_preview(chapter_mp4: Path, narration: Path, name: str) -> int:
    """1장 앞 30초만 잘라 영상+내레이션(+BGM)을 합쳐 preview_30s.mp4 로 저장."""
    aud = WORK / "preview_audio.m4a"
    mix_audio(narration, PREVIEW_SEC + 1, aud)
    out = WORK / f"{name}_preview_30s.mp4"
    ff(["-i", str(chapter_mp4), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-t", f"{PREVIEW_SEC:.0f}", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(out)])
    log(f"미리보기 완료 {out} — 검수 후 `--approve-preview` 로 승인하면 나머지 장을 분할 렌더·이어붙입니다")
    return 0


def main(argv=None) -> int:
    global WORK, EPISODE, SUB_MV, SUB_FS, NEWS_ON, LAYOUTS_ON
    ap = argparse.ArgumentParser()
    ap.add_argument("--script", default=str(WORK / "script.json"))
    ap.add_argument("--only-chapters")
    ap.add_argument("--reuse", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--skip-images", action="store_true")
    ap.add_argument("--engine", default="edge", choices=["qwen", "edge", "anchor_v2"],
                    help="edge(기본) | qwen(소희) | anchor_v2(잠근 성우 복제 seed202_pause·폴백 없음)")
    ap.add_argument("--name", default="stats_01_wealth_gap")
    ap.add_argument("--episode", default="01", choices=["01", "02", "03", "04", "05", "06", "07"])
    ap.add_argument("--preview", action="store_true", help="1장 앞 30초만 먼저 렌더해 검수(10분+ 롱폼은 필수, #80)")
    ap.add_argument("--approve-preview", action="store_true", help="30초 미리보기 검수 통과 표시 → 전체 렌더 허용")
    ap.add_argument("--skip-preview", action="store_true", help="미리보기 절차 건너뜀(비권장)")
    ap.add_argument("--no-preflight", action="store_true", help="렌더 전 TTS 길이 사전검증(#296) 건너뜀 (SHORTS_PREFLIGHT=0 도 같음)")
    ap.add_argument("--layouts", action="store_true", help="#319 1단계 레이아웃·페이드 정책")
    ap.add_argument("--vtuber", action="store_true", help="(deprecated) --pip-vtuber 별칭")
    ap.add_argument("--pip-vtuber", action="store_true", help="(기본 OFF) 둥근 버튜버 PIP")
    ap.add_argument("--no-vtuber", action="store_true", help="호환용(이미 기본)")
    a = ap.parse_args(argv)
    LAYOUTS_ON = LAYOUTS_ON or a.layouts
    use_pip = (a.pip_vtuber or a.vtuber) and not a.no_vtuber
    EPISODE = a.episode
    if EPISODE == "02":
        WORK = ROOT / "work" / "stats_02"
        if a.name == "stats_01_wealth_gap":
            a.name = "stats_02_fomc_preview"
    if EPISODE == "03":
        WORK = ROOT / "work" / "stats_03"
        if a.name == "stats_01_wealth_gap":
            a.name = "stats_longform_02_crash_1206"
        if a.script == str(ROOT / "work" / "stats_01" / "script.json"):
            a.script = str(WORK / "script.json")
    if EPISODE == "04":
        WORK = ROOT / "work" / "stats_03_auto_ev"
        SUB_MV, SUB_FS, NEWS_ON = 100, 54, True
        if LAYOUTS_ON:
            SUB_MV = 118
        if a.name == "stats_01_wealth_gap":
            a.name = "stats_longform_03_auto_ev"
        if a.script == str(ROOT / "work" / "stats_01" / "script.json"):
            a.script = str(WORK / "script.json")
        import vtuber_overlay
        vtuber_overlay.PIP_LONGFORM["margin_b"] = 116 if LAYOUTS_ON else 98       # 하단 헤드라인 바(높이 78) 위로
    if EPISODE == "06":
        WORK = ROOT / "work" / "stats_05_fomc"
        SUB_MV, SUB_FS, NEWS_ON = 100, 54, True
        if LAYOUTS_ON:
            SUB_MV = 118
        if a.name == "stats_01_wealth_gap":
            a.name = "stats_longform_05_fomc"
        if a.script == str(ROOT / "work" / "stats_01" / "script.json"):
            a.script = str(WORK / "script.json")
        import vtuber_overlay
        vtuber_overlay.PIP_LONGFORM["margin_b"] = 116 if LAYOUTS_ON else 98       # 하단 헤드라인 바(높이 78) 위로
    if EPISODE == "07":
        WORK = ROOT / "work" / "stats_06_jp_rates"
        SUB_MV, SUB_FS, NEWS_ON = 100, 54, True
        if LAYOUTS_ON:
            SUB_MV = 118
        if a.name == "stats_01_wealth_gap":
            a.name = "stats_longform_06_jp_rates"
        if a.script == str(ROOT / "work" / "stats_01" / "script.json"):
            a.script = str(WORK / "script.json")
        import vtuber_overlay
        vtuber_overlay.PIP_LONGFORM["margin_b"] = 116 if LAYOUTS_ON else 98       # 하단 헤드라인 바(높이 78) 위로
    if EPISODE == "05":
        WORK = ROOT / "work" / "stats_04_solo_tax"
        SUB_MV, SUB_FS, NEWS_ON = 100, 54, True
        if LAYOUTS_ON:
            SUB_MV = 118
        if a.name == "stats_01_wealth_gap":
            a.name = "stats_longform_04_solo_yearend_tax"
        if a.script == str(ROOT / "work" / "stats_01" / "script.json"):
            a.script = str(WORK / "script.json")
        import vtuber_overlay
        vtuber_overlay.PIP_LONGFORM["margin_b"] = 116 if LAYOUTS_ON else 98       # 하단 헤드라인 바(높이 78) 위로
    t0 = time.time()
    WORK.mkdir(parents=True, exist_ok=True)
    script = json.loads(Path(a.script).read_text(encoding="utf-8"))
    chs = [c for c in script["chapters"] if not a.only_chapters or c["id"] in a.only_chapters.split(",")]
    ok_mark = WORK / "preview_ok"
    if a.approve_preview:
        ok_mark.write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
        log(f"미리보기 승인 기록 {ok_mark} — 이제 전체(분할) 렌더 가능")
        return 0
    fact = check_facts(script, WORK / "fact_check_failed.json")       # 작업 지시서 #111: GPU 를 쓰기 전에 막는다
    if not fact["ok"]:
        log("근거에 없는 숫자 → 렌더 중단 (research_facts.json 에 출처·기준일과 함께 추가하거나 대본을 고치세요)")
        return 4
    from ai_gateway.quality_gate import check_ui_overlap
    boxes = ui_boxes(chs, use_pip)
    overlaps = check_ui_overlap(boxes)
    if overlaps:
        for o in overlaps:
            log(o["detail"])
        return 4
    if not (a.preview or a.only_chapters):         # #296: 이미지·인코딩 전에 실제 TTS 길이를 잰다(fail 만 중단, 측정 불가는 경고 후 진행)
        from studio import preflight_audio_timing as pft
        code, _pf = pft.enforce({"name": WORK.name, "chapters": chs}, profile="longform", name=WORK.name,
                                mode="auto" if a.engine == "edge" else "cached", spoken=_speak, no_preflight=a.no_preflight)
        if code:
            log("길이 사전검증 불합격 → 렌더 중단 (대본을 고친 뒤 다시 실행. 끄려면 --no-preflight)")
            return code
    est_sec = sum(c.get("chars", len(c["narration"])) for c in chs) / PREVIEW_CPS
    if a.preview:
        chs = chs[:1]
    elif est_sec >= LONGFORM_MIN_SEC and not a.only_chapters and not a.skip_preview and not ok_mark.exists():
        log(f"예상 {est_sec / 60:.0f}분 롱폼 → 먼저 1장 30초 미리보기부터: python -m stats_longform.longform_render --preview "
            f"(검수 후 --approve-preview, 이후 전체 렌더)")
        return 3
    keys = sorted({k for c in chs for s in c["scenes"] for k in scene_bg_keys(s)} | {"thumb"})
    bgs = make_images(keys, reuse=True if a.skip_images else a.reuse)
    free_comfy()
    v = make_voice(script, chs, a.engine, a.reuse)
    log(f"음성 완료: 엔진 {v['engine']} · 총 {sum(t['duration'] for t in v['timing'].values()):.0f}초")
    parts = []
    for ci, ch in enumerate(chs):
        log(f"챕터 {ci + 1}/{len(chs)} 렌더 {ch['id']} ({v['timing'][ch['id']]['duration']:.0f}초)")
        parts.append(render_chapter(ci, ch, v["timing"][ch["id"]], bgs, a.reuse))
    total = sum(t["duration"] for t in v["timing"].values())
    if not a.preview and not a.only_chapters:
        write_srt(chs, v["timing"], WORK / f"{a.name}.srt")
        write_cuts(chs, v["timing"], boxes, WORK / f"{a.name}_cuts.json")
    if a.preview:
        return _finish_preview(parts[0], Path(v["narration"]), a.name)
    lst = WORK / "chapters" / "all.txt"
    lst.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    vid = WORK / "video_only.mp4"
    ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(vid)])
    aud = WORK / "audio_mix.m4a"
    mix_audio(Path(v["narration"]), total, aud)
    final = WORK / f"{a.name}.mp4"
    ff(["-i", str(vid), "-i", str(aud), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "copy", "-movflags", "+faststart",
        "-shortest", str(final)])
    if use_pip:              # #299: 앵커 PIP 기본 OFF (--pip-vtuber 로만)
        from vtuber_overlay import overlay_in_place
        log("버튜버 PIP: " + str(overlay_in_place(final, Path(v["narration"]), "longform", pip=True)))
    else:
        log("PIP: 꺼짐(차트·데이터·자막 중심)")
    from studio.pipeline import script_sidecar as _sc        # #123: 이 mp4 가 실제로 읽은 대본을 옆에 남긴다
    _sc.write(final, " ".join(_speak(x) for c in chs for x in split_sentences(c["narration"])),
              kind="longform", name=a.name, narration="\n".join(c["narration"] for c in chs))
    from ai_gateway import econ_voice as _ev, voice_guard as _vg       # #408: 업로드 게이트용 성우 메타
    want_id = {"edge": _ev.VOICE, "qwen": "Sohee"}.get(a.engine)
    want = {"engine": a.engine, "voice_id": want_id}
    if a.engine == "edge":      # #409: 경제 기본 = Gemini Kore 또는 승인된 복제 음성
        want = {"engine": v.get("tts_engine"), "voice_id": v.get("tts_voice")}
        if want["engine"] not in ("gemini_kore", "qwen3_tts_clone"):
            want = {"engine": _ev.ENGINE, "voice_id": "Kore"}
    _vg.write_voice_sidecar(final, want,
                            {"engine": v.get("tts_engine"), "voice_id": v.get("tts_voice")}, audio=v.get("narration"))
    thumb = WORK / "thumb.png"
    if EPISODE == "07":
        from stats_longform.thumb_auto_jp_rates import make_thumb_auto_jp_rates
        make_thumb_auto_jp_rates(bgs["thumb"], thumb)
    elif EPISODE == "06":
        from stats_longform.thumb_auto_fomc import make_thumb_auto_fomc
        make_thumb_auto_fomc(bgs["thumb"], thumb)
    elif EPISODE == "05":
        from stats_longform.thumb_auto_tax import make_thumb_auto_tax
        make_thumb_auto_tax(bgs["thumb"], thumb)
    elif EPISODE == "04":
        from stats_longform.thumb_auto_ev import make_thumb_auto_ev
        make_thumb_auto_ev(bgs["thumb"], thumb)
    elif EPISODE == "03":
        from stats_longform.thumb_03 import make_thumb_03
        make_thumb_03(bgs["thumb"], thumb)
    elif EPISODE == "02":
        from stats_longform.thumb_02 import make_thumb_02
        make_thumb_02(bgs["thumb"], thumb)
    else:
        make_thumb(bgs["thumb"], thumb)
    thumb_out = WORK / {"07": "stats_longform_06_jp_rates_thumb.png", "06": "stats_longform_05_fomc_thumb.png", "05": "stats_longform_04_solo_yearend_tax_thumb.png", "04": "stats_longform_03_auto_ev_thumb.png", "03": "stats_longform_02_crash_1206_thumb.png", "02": "stats_02_thumb.png"}.get(EPISODE, "stats_01_thumb.png")
    shutil.copy2(thumb, thumb_out)
    thumb_extra = []                                    # #123: 썸네일 B/C안 + 훅 목록(A/B 테스트용)
    for suf in ("_B.png", "_C.png", "_variants.json"):
        src = thumb.with_name(thumb.stem + suf)
        if src.exists():
            dst = thumb_out.with_name(thumb_out.stem + suf)
            shutil.copy2(src, dst)
            thumb_extra.append(dst)
    probe = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height,r_frame_rate:format=duration,size",
                            "-of", "json", str(final)]).stdout)
    subs = {c["id"]: json.loads((WORK / "chapters" / c["id"] / "subs_info.json").read_text()) for c in chs
            if (WORK / "chapters" / c["id"] / "subs_info.json").exists()}
    rep = {"episode": a.name, "title": script["title"], "voice_engine": v["engine"], "duration_sec": round(total, 1),
           "chars": sum(c["chars"] for c in chs), "chapters": {c["id"]: round(v["timing"][c["id"]]["duration"], 1) for c in chs},
           "probe": probe, "subs": subs, "render_sec": round(time.time() - t0), "facts_source": script["facts"]["source"],
           "unverified_numbers": {c["id"]: c["unverified_numbers"] for c in chs if c["unverified_numbers"]}}
    rep["quality_gate"] = GATE_LOG
    rep["fact_check"] = {"facts_file": fact["facts_file"], "numbers_checked": fact["checked"], "ok": fact["ok"]}
    rep["vtuber_pip"] = bool(use_pip)
    rep["tts_speed"] = v["tts_speed"]
    rep["tts_engine"], rep["tts_voice"], rep["master"] = v["tts_engine"], v["tts_voice"], "anchor266"
    rep["used_numbers"] = None
    rpt = WORK / (f"{a.name}_report.json" if EPISODE != "03" else "stats_02_report.json")
    if EPISODE in ("04", "05", "06"):
        rep["news_style"] = True
    if EPISODE == "03":
        from stats_longform.episodes_03 import USED_NUMBERS, EXCLUDED
        rep["used_numbers"], rep["excluded"] = USED_NUMBERS, EXCLUDED
        rep["upload_state"] = "drive_only_private_review (월요일 아침 사용자 확인 후 공개)"
    rpt.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.only_chapters and EPISODE in ("04", "05", "06"):
        gate_by = {"06": "finalize_auto_fomc", "05": "finalize_auto_tax"}.get(EPISODE, "finalize_auto_ev")
        rep["publish"] = {"note": f"드라이브 업로드는 품질 게이트 통과 후 {gate_by} 에서"}
    elif not a.only_chapters:
        extra = [p for p in (WORK / f"{a.name}_cuts.json",) if p.exists()] + ([rpt] if EPISODE == "03" else [])
        side_files = [p for p in (_sc.txt_path(final), _sc.json_path(final), final.with_suffix(".voice.json")) if p.exists()]
        rep["publish"] = publish([final, thumb_out, *thumb_extra, WORK / f"{a.name}.srt"] + side_files + extra,
                                 upload=not a.no_upload)
        rpt.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"완료 {final} · {total:.0f}초")
    return 0


if __name__ == "__main__":
    sys.exit(main())
