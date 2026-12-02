"""자막 타이밍 — faster-whisper (스펙 §5-5).  타이밍은 whisper에서, 글자는 대본에서.

whisper를 못 쓰는 환경(모델 다운로드 실패 등)이면 글자 수 비례 타이밍으로 폴백하고
subtitles[].timing_source 를 "proportional" 로 남긴 뒤, 큰 경고를 출력한다.
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

from studio.core import project as proj
from studio.core.cuda_dlls import enable_nvidia_dlls

enable_nvidia_dlls()  # 스펙 §4-3: faster_whisper import 전에 DLL 경로 등록

from studio.core.paths import KitPaths  # noqa: E402

MAX_CHUNK = 16     # 한 덩어리 최대 글자(공백 제외)
MIN_CHUNK = 5      # 이보다 짧으면 이웃과 병합
MIN_DUR = 0.6
MIN_GAP = 0.05
SNAP = 0.15


def _n(s: str) -> int:
    return len(re.sub(r"\s", "", s))


# --------------------------------------------------------------------- 자막 덩어리
def chunk_text(text: str) -> list[str]:
    # 1) [.?!,] 뒤 공백에서 1차 분할
    chunks = [c.strip() for c in re.split(r"(?<=[.?!,])\s+", text.strip()) if c.strip()]
    # 2) 16자 초과면 어절 경계에서 균등 분할
    out: list[str] = []
    for c in chunks:
        if _n(c) <= MAX_CHUNK:
            out.append(c)
            continue
        words = c.split()
        parts = math.ceil(_n(c) / MAX_CHUNK)
        target = _n(c) / parts
        cur: list[str] = []
        for w in words:
            cur.append(w)
            if _n(" ".join(cur)) >= target:
                out.append(" ".join(cur))
                cur = []
        if cur:
            if out and _n(" ".join(cur)) < MIN_CHUNK:
                out[-1] += " " + " ".join(cur)
            else:
                out.append(" ".join(cur))
    # 3) 5자 미만은 앞(없으면 뒤)과 병합
    merged: list[str] = []
    for c in out:
        if merged and (_n(c) < MIN_CHUNK or _n(merged[-1]) < MIN_CHUNK):
            merged[-1] += " " + c
        else:
            merged.append(c)
    if len(merged) > 1 and _n(merged[0]) < MIN_CHUNK:
        merged[1] = merged[0] + " " + merged[1]
        merged.pop(0)
    return merged


def wrap_lines(text: str, max_chars: int = 10, max_lines: int = 2) -> str:
    """어절 경계에서 줄바꿈. 줄당 max_chars 이내, 최대 max_lines줄 (넘치면 마지막 줄에 합침)."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if cur and len(cur) + 1 + len(w) > max_chars:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    # 2줄이면 길이를 비슷하게 맞춘다
    if len(lines) == 2:
        ws = " ".join(lines).split()
        best, best_diff = lines, 10**9
        for k in range(1, len(ws)):
            a, b = " ".join(ws[:k]), " ".join(ws[k:])
            if len(a) <= max_chars + 2 and len(b) <= max_chars + 2 and abs(len(a) - len(b)) < best_diff:
                best, best_diff = [a, b], abs(len(a) - len(b))
        lines = best
    return "\n".join(lines)


# --------------------------------------------------------------------- whisper
def _load_16k(wav_path: str):
    """narration.wav(48kHz 스테레오) -> 16kHz 모노 float32 numpy 배열 (ffmpeg로 변환 후 wave로 읽는다)."""
    import wave
    import numpy as np
    from studio.pipeline import ffmpeg as ff
    src = Path(wav_path)
    tmp = src.with_name("narration_16k.wav")
    ff.run_ffmpeg(["-i", src.name, "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", tmp.name], cwd=src.parent)
    try:
        with wave.open(str(tmp), "rb") as w:
            raw = w.readframes(w.getnframes())
    finally:
        tmp.unlink(missing_ok=True)
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(wav_path: str, model_size: str, log=print) -> tuple[list[tuple[str, float, float]], str]:
    from faster_whisper import WhisperModel

    audio = _load_16k(wav_path)  # av(PyAV) 디코더를 거치지 않는다 (av 19 + faster-whisper 충돌 회피)

    def go(device: str, ctype: str):
        m = WhisperModel(model_size, device=device, compute_type=ctype)
        segs, _ = m.transcribe(audio, language="ko", word_timestamps=True, vad_filter=True)
        return [(w.word.strip(), float(w.start), float(w.end)) for s in segs for w in (s.words or [])]

    try:
        return go("cuda", "int8_float16"), f"cuda/int8_float16/{model_size}"
    except Exception as e:  # CUDA 라이브러리 누락 등 -> CPU 폴백
        log(f"  [align] CUDA 실패 -> CPU(int8)로 재시도: {str(e)[:100]}")
        return go("cpu", "int8"), f"cpu/int8/{model_size}"


# --------------------------------------------------------------------- 배분
def _snap(t: float, starts: list[float]) -> float:
    if not starts:
        return t
    c = min(starts, key=lambda s: abs(s - t))
    return c if abs(c - t) <= SNAP else t


def distribute(chunks: list[str], win_start: float, win_end: float, word_starts: list[float],
               scene_start: float, scene_end: float) -> list[tuple[float, float]]:
    weights = [max(1, _n(c)) for c in chunks]
    total = sum(weights)
    span = max(0.2, win_end - win_start)
    bounds = [win_start]
    acc = 0
    for w in weights[:-1]:
        acc += w
        bounds.append(_snap(win_start + span * acc / total, word_starts))
    bounds.append(win_end)
    res: list[list[float]] = []
    for i in range(len(chunks)):
        s = bounds[i]
        e = bounds[i + 1] - (MIN_GAP if i < len(chunks) - 1 else 0.0)
        res.append([s, e])
    for i, r in enumerate(res):               # 최소 표시 시간
        nxt = res[i + 1][0] - MIN_GAP if i + 1 < len(res) else scene_end
        if r[1] - r[0] < MIN_DUR:
            r[1] = min(max(r[1], r[0] + MIN_DUR), nxt)
    for i in range(1, len(res)):              # 시작이 앞 자막 끝보다 빠르면 밀어낸다
        if res[i][0] < res[i - 1][1] + MIN_GAP:
            res[i][0] = res[i - 1][1] + MIN_GAP
    out = []
    for s, e in res:                          # 씬 구간으로 클램프
        s = min(max(s, scene_start), scene_end - 0.05)
        e = min(max(e, s + 0.05), scene_end)
        out.append((round(s, 3), round(e, 3)))
    return out


def run(kit: str, model_size: str = "large-v3", report: bool = False, log=print) -> dict:
    t0 = time.time()
    kp = KitPaths(kit)
    project = proj.load(kit)
    if not kp.narration_wav.exists():
        raise FileNotFoundError(f"{kp.narration_wav} 가 없습니다. 먼저 tts 단계를 실행하세요.")

    style = project["subtitle_styles"]["shorts"]
    words: list[tuple[str, float, float]] = []
    engine = "proportional"
    note = ""
    try:
        words, engine = transcribe(str(kp.narration_wav), model_size, log)
    except Exception as e:
        note = f"{type(e).__name__}: {str(e)[:160]}"
        log("\n  " + "!" * 60)
        log(f"  [경고] faster-whisper를 쓸 수 없어 글자 수 비례 타이밍으로 대체합니다.\n  원인: {note}")
        log("  자막 싱크가 어긋날 수 있습니다. 모델/네트워크/CUDA 문제를 해결한 뒤 align을 다시 실행하세요.")
        log("  " + "!" * 60 + "\n")

    subs: list[dict] = []
    lines_report: list[str] = [f"engine: {engine}", f"model: {model_size}", f"note: {note}", ""]
    lines_report.append("== whisper 원문 ==")
    lines_report += [f"{s:7.2f} {e:7.2f}  {w}" for w, s, e in words] or ["(없음)"]
    lines_report.append("")
    k = 0
    for n in project["narration"]:
        a, b = n["start"], n["start"] + n["duration"]
        in_scene = [(w, s, e) for w, s, e in words if a - 0.05 <= (s + e) / 2 <= b + 0.05]
        if in_scene:
            ws, we = in_scene[0][1], min(b, in_scene[-1][2] + 0.1)
            src = "whisper"
        else:
            ws, we = a, b
            src = "proportional"
        chunks = chunk_text(n["text"])
        spans = distribute(chunks, ws, we, [s for _, s, _ in in_scene], a, b)
        lines_report.append(f"== {n['scene_id']} 구간 {a:.2f}~{b:.2f}  ({src}) ==")
        for c, (s, e) in zip(chunks, spans):
            k += 1
            text = wrap_lines(c.rstrip(",.").strip(), style["max_chars_per_line"], style["max_lines"])
            subs.append({"id": f"t{k:03d}", "start": s, "end": e, "text": text, "style": "shorts",
                         "timing_source": src})
            lines_report.append(f"  t{k:03d} {s:7.2f}~{e:7.2f}  글자 {_n(c):2d}  {c}")

    project["subtitles"] = subs
    proj.save(kit, project)
    if report:
        kp.align_report.write_text("\n".join(lines_report) + "\n", encoding="utf-8")
    secs = time.time() - t0
    proj.record_report(kit, "align", secs, engine=engine, subtitles=len(subs), note=note)
    return {"subtitles": len(subs), "engine": engine, "seconds": secs, "fallback": engine == "proportional"}
