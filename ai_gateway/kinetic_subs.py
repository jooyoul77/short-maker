"""Phase 60 (작업 지시서 #53): faster-whisper 단어 타임스탬프 → 동적 강조 자막(.ass).

말하는 어절만 브랜드 옐로(#FFE500) + 확대 팝업(100→126→112%), 나머지 어절은 흰색.
줄 묶기는 넷플릭스 한국어 지침(한 줄 12자·줄 끝 마침표 없음)을 따른다.

    studio\\.venv\\Scripts\\python.exe -m ai_gateway.kinetic_subs                    테스트 클립(8초) + 프리뷰 + 드라이브 업로드
    ... --audio a.wav --image b.png --script "대본" --no-upload                   다른 소리·그림
    ... --ass-only --audio a.wav --out x.ass                                       자막 파일만

파이썬에서:
    from ai_gateway.kinetic_subs import transcribe_words, build_ass
    words = transcribe_words("narration.wav", script="대본 원문")   # 대본을 주면 오인식 글자를 대본으로 바꿔 끼움
    build_ass(words, "out.ass")                                       # ffmpeg -vf "ass=out.ass"

모델: faster-whisper `small`(기본, `base` 가능). CUDA(float16) 먼저, 실패하면 CPU(int8) 자동 폴백.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRIVE_OUT = Path(r"G:\내 드라이브\shorts-queue\rendered")
OUT_DIR = ROOT / "output" / "bench"
RENDERED = ROOT / "rendered"

W, H = 1080, 1920
YELLOW = "&H0000E5FF&"   # #FFE500 (ASS 는 BGR)
WHITE = "&H00FFFFFF&"
STYLE = {"font": "Malgun Gothic", "size": 92, "outline": 7, "shadow": 3, "margin_v": 470,
         "pop_peak": 126, "pop_hold": 112, "pop_in_ms": 90, "pop_settle_ms": 160}
MAX_LINE_CHARS = 12      # 넷플릭스 지침: 80~92px 폰트 → 화면 폭 기준 한 줄 12자 (공백 0.35자)
MAX_GAP_SEC = 0.6        # 어절 사이 쉼이 이보다 길면 줄을 끊는다
DEFAULT_SCRIPT = "같은 날 반도체는 3.9퍼센트 오르고, 비트코인은 12퍼센트 빠졌습니다. 대체 무슨 일일까요?"

_whisper_cache: dict = {}


def _ensure_cuda_dlls() -> None:
    """studio venv 에 cuBLAS 가 없어 Whisper 가 CPU 로 떨어지는 것을 막는다: tts_venv 의 torch/lib DLL 경로를 빌려 쓴다."""
    import os
    d = ROOT / "tts_venv" / "Lib" / "site-packages" / "torch" / "lib"
    if d.is_dir() and str(d) not in os.environ.get("PATH", ""):
        try:
            os.add_dll_directory(str(d))
        except (AttributeError, OSError):
            pass
        os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ── 1. 음성 → 단어 타임스탬프 ─────────────────────────────────────────────
def load_whisper(model_size: str = "small", device: str = "auto"):
    """(WhisperModel, device, compute_type). CUDA 실패(cuBLAS/cuDNN DLL 없음 등)면 CPU int8."""
    _ensure_cuda_dlls()
    from faster_whisper import WhisperModel
    tries = [("cuda", "float16"), ("cpu", "int8")] if device == "auto" else \
        [(device, "float16" if device == "cuda" else "int8")]
    last = None
    for dev, ct in tries:
        key = (model_size, dev, ct)
        if key in _whisper_cache:
            return _whisper_cache[key], dev, ct
        try:
            m = WhisperModel(model_size, device=dev, compute_type=ct)
            _whisper_cache[key] = m
            return m, dev, ct
        except Exception as e:  # noqa: BLE001
            last = e
            log(f"whisper {dev}/{ct} 실패 → 다음 후보: {str(e)[:120]}")
    raise RuntimeError(f"faster-whisper 로드 실패: {last}")


def _load_16k(audio: str | Path):
    """ffmpeg 로 16kHz 모노 float32 배열. faster-whisper 내장 디코더(PyAV)는 av 버전에 따라
    `open() got an unexpected keyword argument 'metadata_errors'` 로 깨져서 직접 디코딩한다 (Phase 72)."""
    import numpy as np
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"오디오 디코딩 실패: {audio}: {r.stderr[-300:]!r}")
    return np.frombuffer(r.stdout, dtype="<f4").copy()


def transcribe_words(audio: str | Path, model_size: str = "small", device: str = "auto",
                     language: str = "ko", script: str | None = None, info: dict | None = None, *,
                     prompt: str | None = None) -> list[dict]:
    """[{word, start, end, prob}] — 한국어 어절 단위. script 를 주면 align_to_script 로 글자 교정.

    script 는 whisper initial_prompt 로 넣지 않는다 — 대본을 프롬프트로 받은 whisper 는 단어
    타임스탬프가 실제 말 위치에서 밀렸다(short_23 v1: 첫 단어가 앞 무음을 먹고 1.4초 이르게,
    v3(GPU): 문장 6~10 이 24초 뒤로). 전사는 프롬프트 없이(prompt 를 명시로 줄 때만 힌트) 하고
    글자만 대본에 맞춘다 — 업로드 게이트가 prompt 없는 whisper 로 재는 시각과 같은 기준.
    """
    model, dev, ct = load_whisper(model_size, device)
    t0 = time.time()
    try:
        segs, meta = model.transcribe(_load_16k(audio), language=language, word_timestamps=True,
                                      vad_filter=False, beam_size=5,
                                      initial_prompt=(prompt or None))
        words = [{"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3),
                  "prob": round(w.probability, 3)} for s in segs for w in (s.words or []) if w.word.strip()]
    except Exception as e:  # noqa: BLE001 — CUDA 런타임 DLL 은 transcribe 시점에 터지기도 한다
        if dev != "cuda" or device != "auto":
            raise
        log(f"whisper cuda 실행 실패 → cpu 재시도: {str(e)[:120]}")
        return transcribe_words(audio, model_size, "cpu", language, script, info, prompt=prompt)
    if info is not None:
        info.update({"model": f"faster-whisper-{model_size}", "device": dev, "compute_type": ct,
                     "elapsed_sec": round(time.time() - t0, 2), "raw_words": [dict(w) for w in words],
                     "raw_text": " ".join(w["word"] for w in words)})
    if script:
        words = align_to_script(words, script)
    return words


def _norm(s: str) -> str:
    return re.sub(r"[\s.,!?…~'\"“”‘’]", "", s)


def align_to_script(words: list[dict], script: str) -> list[dict]:
    """whisper 어절 시간 + 대본 어절 글자. 공백·문장부호를 뺀 글자열을 difflib 로 맞춰
    대본 어절마다 (첫 글자 시작, 끝 글자 끝) 시간을 준다. 매칭이 안 된 어절은 앞뒤에서 보간."""
    if not words:
        return []
    # whisper 글자별 시간 (어절 시간을 글자 수로 균등 분할)
    hyp_chars, hyp_t = [], []
    for w in words:
        cs = _norm(w["word"]) or w["word"][:1]
        dur = (w["end"] - w["start"]) / max(1, len(cs))
        for i, c in enumerate(cs):
            hyp_chars.append(c)
            hyp_t.append((w["start"] + i * dur, w["start"] + (i + 1) * dur))
    tokens = script.split()
    ref_chars, owner = [], []
    for ti, tok in enumerate(tokens):
        for c in _norm(tok):
            ref_chars.append(c)
            owner.append(ti)
    sm = difflib.SequenceMatcher(a=ref_chars, b=hyp_chars, autojunk=False)
    ref_t: list[tuple | None] = [None] * len(ref_chars)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            ref_t[a + k] = hyp_t[b + k]
    # 대체(replace) 구간은 길이 비례로 채운다 — "3.9" ↔ "삼점구" 같은 숫자 읽기 차이
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == "replace" and b1 > b0:
            s, e = hyp_t[b0][0], hyp_t[b1 - 1][1]
            step = (e - s) / (a1 - a0)
            for k in range(a0, a1):
                ref_t[k] = (s + (k - a0) * step, s + (k - a0 + 1) * step)
    out = []
    for ti, tok in enumerate(tokens):
        ts = [ref_t[i] for i in range(len(ref_chars)) if owner[i] == ti and ref_t[i]]
        out.append({"word": tok, "start": ts[0][0] if ts else None, "end": ts[-1][1] if ts else None,
                    "prob": None, "matched": bool(ts)})
    _interpolate(out, words[0]["start"], words[-1]["end"])
    for w in out:
        w["start"], w["end"] = round(w["start"], 3), round(w["end"], 3)
    return out


def clamp_word_starts(words: list[dict], audio: str | Path, *, max_shift: float = 0.9,
                      hop_sec: float = 0.01, gap_min: float = 0.15, lift_db: float = 8.0,
                      search_margin: float = 0.8, silent_frac: float = 0.3) -> list[dict]:
    """whisper 가 앞 무음·앞 단어 꼬리를 단어 start 로 잡은 단어를 실제 말 시작(onset) 쪽으로 늦춘다.

    단어 구간 [start, end) 안에서 '침묵(gap_min 이상) → 말소리(gap_min 이상)' 전이가 보이면 그 프레임을 onset 으로 본다.
    단어 구간의 음성 비율이 30% 미만이면(단어가 거의 무음 위에 놓임) 단어 끝 + search_margin 까지 onset 을 찾는다.
    늦추는 폭은 max_shift(기본 0.9초) 로 제한한다 — 업로드 게이트는 같은 whisper 의 단어 시작을 기준으로
    ±1.0초(SYNC_START_MAX) 안에서 자막과 대조하므로 그 안에 머물러야 게이트를 넘긴다. 늦추기만 하고 앞당기지 않는다.
    short_23 v5: GPU whisper 가 영상 소리에서 '사람이'(25.18↔실제 26.65)·'밝기는'(35.00↔36.85)·'다만'(41.18↔43.05)을
    앞 문장 꼬리/무음에 걸쳐 잡아 자막이 1.5~1.9초 먼저 떴다.
    """
    import numpy as np
    if not words:
        return words
    x = _load_16k(audio)
    hop = int(round(16000 * hop_sec))
    n = len(x) // hop
    if n < 30:
        return words
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    lv = 20.0 * np.log10(np.maximum(rms, 1e-9))
    floor, peak = float(np.percentile(lv, 10)), float(np.percentile(lv, 90))
    if peak - floor < lift_db:
        return words
    thr = floor + max(6.0, (peak - floor) * 0.35)
    loud = lv >= thr
    need = max(2, int(round(gap_min / hop_sec)))
    out = []
    for w in words:
        s, e = float(w["start"]), float(w["end"])
        i0 = max(0, min(n - 1, int(round(s / hop_sec))))
        i1 = max(i0 + 1, min(n, int(round(e / hop_sec))))
        frac = float(loud[i0:i1].mean()) if i1 > i0 else 0.0
        limit = i1 if frac >= silent_frac else min(n, int(round((e + search_margin) / hop_sec)))
        j, silence, onset = i0, 0, None
        while j < limit:
            if loud[j]:
                run, k = 0, j
                while k < limit and loud[k]:
                    run += 1
                    k += 1
                if silence >= need and run >= need:
                    onset = j
                    break
                if run >= need:
                    silence = 0          # 말소리가 이어지는 중 → 앞 침묵은 무효
                else:
                    silence += run       # 짧은 잡음(need 미만)은 침묵으로 친다 — 15프레임 미만 블립이 침묵 카운터를 끊지 않게
                j = k
            else:
                silence += 1
                j += 1
        if onset is not None:
            o = round(onset * hop_sec, 3)
            if o - s > 0.05:
                w = {**w, "start": round(min(o, s + max_shift), 3)}
        out.append(w)
    return out


def _interpolate(items: list[dict], t_begin: float, t_end: float) -> None:
    n = len(items)
    i = 0
    while i < n:
        if items[i]["start"] is not None:
            i += 1
            continue
        j = i
        while j < n and items[j]["start"] is None:
            j += 1
        s = items[i - 1]["end"] if i > 0 else t_begin
        e = items[j]["start"] if j < n else t_end
        step = max(0.05, (e - s) / (j - i))
        for k in range(i, j):
            items[k]["start"] = s + (k - i) * step
            items[k]["end"] = s + (k - i + 1) * step
        i = j
    for k in range(1, n):  # 겹침 정리
        if items[k]["start"] < items[k - 1]["end"]:
            items[k]["start"] = items[k - 1]["end"]
        if items[k]["end"] <= items[k]["start"]:
            items[k]["end"] = items[k]["start"] + 0.05


# ── 2. 줄 묶기 (넷플릭스 지침) ───────────────────────────────────────────
def _width(text: str) -> float:
    return sum(0.35 if c == " " else 1.0 for c in text)


def group_lines(words: list[dict], max_chars: int = MAX_LINE_CHARS, max_gap: float = MAX_GAP_SEC) -> list[list[dict]]:
    """어절을 한 줄(≤max_chars) 단위로 묶는다. 문장 끝(. ? !)·긴 쉼에서 끊는다."""
    lines: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        if cur:
            joined = " ".join(x["word"] for x in cur + [w])
            gap = w["start"] - cur[-1]["end"]
            if _width(joined) > max_chars or gap > max_gap or re.search(r"[.?!…]$", cur[-1]["word"]):
                lines.append(cur)
                cur = []
        cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def _clean(word: str, last: bool) -> str:
    """줄 끝 마침표 제거(물음표·느낌표·말줄임표 유지), 줄 끝 쉼표도 제거."""
    if last:
        word = re.sub(r"(?<!\.)[.,]$", "", word)
    return word.replace("{", "(").replace("}", ")")


# ── 3. ASS 생성 ─────────────────────────────────────────────────────────
def _ts(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def ass_header(style: dict | None = None) -> str:
    s = {**STYLE, **(style or {})}
    return (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {W}\nPlayResY: {H}\nYCbCr Matrix: TV.709\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        f"Style: Kinetic,{s['font']},{s['size']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H78000000,-1,0,0,0,100,100,0,0,1,"
        f"{s['outline']},{s['shadow']},2,60,60,{s['margin_v']},1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )


def build_events(words: list[dict], style: dict | None = None, max_chars: float | None = None) -> list[dict]:
    """줄마다, 그 줄의 어절 수만큼 이벤트를 만든다. 이벤트 k 에서 k번째 어절만 옐로+팝업.
    max_chars: 큰 글씨(Phase 72 제품 쇼츠 96px → 10자)처럼 한 줄 글자 수를 바꿀 때."""
    s = {**STYLE, **(style or {})}
    pop = (f"\\fscx{s['pop_peak']}\\fscy{s['pop_peak']}"
           f"\\t(0,{s['pop_in_ms']},\\fscx{s['pop_peak']}\\fscy{s['pop_peak']})"
           f"\\t({s['pop_in_ms']},{s['pop_in_ms'] + s['pop_settle_ms']},\\fscx{s['pop_hold']}\\fscy{s['pop_hold']})")
    lines = group_lines(words, max_chars or MAX_LINE_CHARS)
    events = []
    for li, line in enumerate(lines):
        # 다음 줄 첫 이벤트는 0.05초 일찍 뜨므로, 그 시각에 이 줄을 끝내 두 줄이 겹쳐 보이지 않게 한다 (Phase 75)
        nxt_start = (max(0.0, lines[li + 1][0]["start"] - 0.05) if li + 1 < len(lines)
                     else line[-1]["end"] + 0.4)
        line_end = min(nxt_start, line[-1]["end"] + 0.4)
        for k, w in enumerate(line):
            start = w["start"] if k else min(w["start"], max(0.0, w["start"] - 0.05))
            end = line[k + 1]["start"] if k + 1 < len(line) else line_end
            parts = []
            for j, x in enumerate(line):
                txt = _clean(x["word"], j == len(line) - 1)
                if j == k:
                    parts.append(f"{{\\c{YELLOW}{pop}}}{txt}{{\\c{WHITE}\\fscx100\\fscy100}}")
                else:
                    parts.append(txt)
            fade = "{\\fad(60,0)}" if k == 0 else ""
            events.append({"start": round(start, 3), "end": round(max(end, start + 0.05), 3),
                           "line": li, "active": w["word"], "text": fade + " ".join(parts)})
    return events


def build_ass(words: list[dict], out_path: str | Path, style: dict | None = None) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"Dialogue: 0,{_ts(e['start'])},{_ts(e['end'])},Kinetic,,0,0,0,,{e['text']}\n"
                   for e in build_events(words, style))
    out.write_text(ass_header(style) + body, encoding="utf-8-sig")
    return out


# ── 4. 테스트 클립·프리뷰 ───────────────────────────────────────────────
def render_clip(image: Path, audio: Path, ass: Path, out_mp4: Path, duration: float = 8.0) -> dict:
    """9:16 꽉 채움 + 느린 줌인(1.00→1.06) + 동적 자막. ass 경로 이스케이프를 피하려고 cwd=ass 폴더."""
    frames = int(duration * 30)
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"scale={W * 3}:{H * 3}:flags=lanczos,zoompan=z='1+0.06*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s={W}x{H}:fps=30,ass={ass.name},format=yuv420p")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(image.resolve()), "-i", str(audio.resolve()),
           "-t", f"{duration}", "-vf", vf, "-af", "apad", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
           "-c:a", "aac", "-b:a", "192k", "-r", "30", "-movflags", "+faststart", str(out_mp4.resolve())]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=str(ass.parent), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"ok": p.returncode == 0 and out_mp4.exists(), "elapsed_sec": round(time.time() - t0, 2),
            "error": p.stderr[-600:] if p.returncode else None}


def build_preview(mp4: Path, times: list[float], labels: list[str], out_png: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont
    tiles = []
    for i, t in enumerate(times):
        f = out_png.with_name(f"_kin_frame{i}.png")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(mp4), "-frames:v", "1",
                        str(f)], check=True)
        tiles.append(Image.open(f).convert("RGB").resize((540, 960)))
        f.unlink(missing_ok=True)
    pad, head = 16, 70
    grid = Image.new("RGB", (pad + len(tiles) * (540 + pad), head + 960 + pad), (18, 18, 24))
    d = ImageDraw.Draw(grid)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    for i, (tile, lab) in enumerate(zip(tiles, labels)):
        x = pad + i * (540 + pad)
        grid.paste(tile, (x, head))
        d.text((x + 6, 18), lab, fill=(255, 229, 0), font=font)
    grid.save(out_png)


def pick_image() -> Path:
    for p in [OUT_DIR / "img" / "vtuber_analyst__flux2_klein_webtoon_pro.png",
              OUT_DIR / "img" / "vtuber_analyst__anima_turbo_v1_2.png",
              OUT_DIR / "img" / "econ_cartoon__flux2_klein_webtoon_pro_p57.png"]:
        if p.exists():
            return p
    raise FileNotFoundError("vtuber/webtoon_pro 이미지 없음 — tools\\vtuber_analyst_ab.py 먼저")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audio", default=str(RENDERED / "qwen3_tts_sample.wav"))
    ap.add_argument("--image", default=None)
    ap.add_argument("--script", default=DEFAULT_SCRIPT, help="대본 원문(오인식 교정용). '' 면 whisper 글자 그대로")
    ap.add_argument("--model", default="small", choices=["tiny", "base", "small", "medium", "large-v3"])
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--duration", type=float, default=8.0)
    ap.add_argument("--out", default=None, help="--ass-only 일 때 .ass 경로")
    ap.add_argument("--ass-only", action="store_true")
    ap.add_argument("--no-upload", action="store_true")
    a = ap.parse_args(argv)

    audio = Path(a.audio)
    info: dict = {}
    log(f"faster-whisper {a.model} 단어 타임스탬프 추출: {audio.name}")
    words = transcribe_words(audio, a.model, a.device, script=a.script or None, info=info)
    log(f"  → {info['device']}/{info['compute_type']} {info['elapsed_sec']}s, 어절 {len(words)}개: {info['raw_text']}")
    if a.ass_only:
        print(build_ass(words, a.out or audio.with_suffix(".ass")))
        return 0

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ass = build_ass(words, OUT_DIR / "kinetic_subs_test.ass")
    image = Path(a.image) if a.image else pick_image()
    mp4 = OUT_DIR / "kinetic_subs_test.mp4"
    png = OUT_DIR / "kinetic_subs_preview.png"
    log(f"8초 클립 렌더: {image.name}")
    clip = render_clip(image, audio, ass, mp4, a.duration)
    rep = {"phase": 60, "audio": str(audio), "image": str(image), "script": a.script, "whisper": info,
           "words": words, "lines": [" ".join(w["word"] for w in ln) for ln in group_lines(words)],
           "style": {**STYLE, "active_color": "#FFE500", "base_color": "#FFFFFF", "max_line_chars": MAX_LINE_CHARS},
           "clip": clip, "outputs": {"mp4": str(mp4), "ass": str(ass), "preview": str(png)}}
    if clip["ok"]:
        evs = build_events(words)
        picks = [evs[0], evs[len(evs) // 2], evs[-2 if len(evs) > 2 else -1]]
        times = [min(a.duration - 0.1, e["start"] + 0.2) for e in picks]  # 팝업이 자리 잡은 직후
        build_preview(mp4, times, [f"{t:.1f}s · {e['active']}" for t, e in zip(times, picks)], png)
        rep["preview_times"] = times
        log(f"  → {mp4.name} {clip['elapsed_sec']}s, 프리뷰 {png.name}")
    else:
        log(f"렌더 실패: {clip['error']}")
    report = OUT_DIR / "kinetic_subs_report.json"
    report.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    files = [p for p in (mp4, png, ass, report) if p.exists()]
    RENDERED.mkdir(exist_ok=True)
    for p in files:
        shutil.copy2(p, RENDERED / p.name)
    if not a.no_upload:
        if DRIVE_OUT.exists():
            for p in files:
                shutil.copy2(p, DRIVE_OUT / p.name)
            log(f"드라이브 업로드: {', '.join(p.name for p in files)}")
        else:
            log(f"드라이브 폴더 없음: {DRIVE_OUT}")
    return 0 if clip["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
