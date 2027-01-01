"""auto_debreath — VoxCPM2 TTS 의 '하' 숨소리를 자동으로 완전 무음 처리하는 공통 필터.

방법: faster-whisper word_timestamps 로 실제 발화 단어 구간만 남기고
  1) 단어 사이 간격 >=220ms 의 비단어 구간(앞뒤 50ms 보호)
  2) 맨 앞(0 ~ 첫 단어-50ms), 맨 뒤(끝 단어+80ms ~ 끝)
을 -inf(0 샘플)로 만든다. 경계는 20ms 페이드. (-16dB 줄앞 제거는 폐기) 리포트 JSON 에 removed_count/removed_sec/segments.

CLI: python auto_debreath.py in.(wav|mp3) out.(wav|mp3) [--report r.json] [--model small]
"""
from __future__ import annotations
import argparse, json, subprocess, sys, tempfile, wave
from pathlib import Path
import numpy as np

SR_WORK = 48000
GAP_MIN = 0.220
GUARD = 0.050
FADE = 0.020
HEAD_PAD = 0.050
TAIL_PAD = 0.080
ONSET_WINDOW = 0.450
ONSET_DB = -16.0
BREATH_TOKENS = {"하", "흐", "후", "허", "헉", "핫", "하아", "흐음"}
FRAME = 0.010


def _ffmpeg_to_wav(src: Path, dst: Path, sr: int = SR_WORK) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(sr),
                    "-c:a", "pcm_s16le", str(dst)], check=True)


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr, n = w.getframerate(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    return x, sr


def write_wav(path: Path, x: np.ndarray, sr: int) -> None:
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())


def frame_db(x: np.ndarray, sr: int) -> np.ndarray:
    n = max(1, int(sr * FRAME))
    m = len(x) // n
    if m == 0:
        return np.array([-120.0])
    r = np.sqrt(np.mean(x[: m * n].reshape(m, n) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(r + 1e-9)


def plan_word_segments(words: list[dict], total: float) -> list[dict]:
    """단어 목록(start,end,word) → 무음화 구간(kind: head|gap|tail). 순수 함수."""
    words = sorted(words, key=lambda w: w["start"])
    segs: list[dict] = []
    if not words:
        return [{"start": 0.0, "end": total, "kind": "all"}] if total > 0 else []
    h = words[0]["start"] - HEAD_PAD
    if h > 0:
        segs.append({"start": 0.0, "end": h, "kind": "head"})
    for a, b in zip(words, words[1:]):
        if b["start"] - a["end"] >= GAP_MIN:
            s, e = a["end"] + GUARD, b["start"] - GUARD
            if e > s:
                segs.append({"start": s, "end": e, "kind": "gap"})
    t = words[-1]["end"] + TAIL_PAD
    if t < total:
        segs.append({"start": t, "end": total, "kind": "tail"})
    return segs


def plan_onset_segments(x: np.ndarray, sr: int, words: list[dict]) -> list[dict]:
    """줄 시작 단어 앞 0~450ms 의 약한 숨(구절 피크 -16dB 이하) 구간."""
    words = sorted(words, key=lambda w: w["start"])
    segs: list[dict] = []
    for i, w in enumerate(words):
        if i > 0 and w["start"] - words[i - 1]["end"] < GAP_MIN:
            continue  # 줄 시작이 아님
        j = i
        while j + 1 < len(words) and words[j + 1]["start"] - words[j]["end"] < GAP_MIN:
            j += 1
        a, b = int(w["start"] * sr), int(words[j]["end"] * sr)
        db = frame_db(x[a:b], sr)
        peak = float(np.max(db))
        n = int(ONSET_WINDOW / FRAME)
        thr = peak + ONSET_DB
        k = 0
        while k < min(n, len(db)) and db[k] < thr:
            k += 1
        # k 프레임 = 약한 선행 구간. 40ms 미만이면 무시, 발성 직전 25ms 는 보호.
        end = w["start"] + k * FRAME - GUARD
        if k * FRAME >= 0.040 and end > w["start"]:
            segs.append({"start": w["start"], "end": end, "kind": "onset"})
    return segs


def merge(segs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for s in sorted(segs, key=lambda s: s["start"]):
        if out and s["start"] <= out[-1]["end"]:
            out[-1]["end"] = max(out[-1]["end"], s["end"])
        else:
            out.append(dict(s))
    return out


def apply_silence(x: np.ndarray, sr: int, segs: list[dict], fade: float = FADE) -> np.ndarray:
    g = np.ones(len(x), dtype=np.float32)
    f = int(fade * sr)
    for s in segs:
        a, b = int(s["start"] * sr), min(len(x), int(s["end"] * sr))
        if b <= a:
            continue
        g[a:b] = 0.0
        # 페이드는 무음 구간 바깥(발화 쪽)이 아니라 안쪽에서 처리: 무음 시작 직전 f 샘플 페이드아웃은
        # 보호 구간(25ms) 안에서 일어나도록 앞쪽 f 샘플을 선형으로 낮춘다.
        if a > 0:
            aa = max(0, a - f); g[aa:a] = np.minimum(g[aa:a], np.linspace(1, 0, a - aa, dtype=np.float32))
        if b < len(x):
            bb = min(len(x), b + f); g[b:bb] = np.minimum(g[b:bb], np.linspace(0, 1, bb - b, dtype=np.float32))
    return x * g


def transcribe_words(wav: Path, model_size: str = "small") -> list[dict]:
    from faster_whisper import WhisperModel
    m = WhisperModel(model_size, device="cpu", compute_type="int8")
    # shortcut: venv 의 PyAV 가 구버전(metadata_errors 미지원)이라 파일 대신 16k ndarray 를 넘긴다.
    w16 = wav.with_name(wav.stem + "_16k.wav")
    _ffmpeg_to_wav(wav, w16, 16000)
    audio, _sr = read_wav(w16)
    segs, _ = m.transcribe(audio, language="ko", word_timestamps=True, vad_filter=False,
                           condition_on_previous_text=False)
    out = []
    for s in segs:
        for w in s.words or []:
            out.append({"word": w.word.strip(), "start": float(w.start), "end": float(w.end)})
    return [w for w in out if not (w["word"].strip(".,!? ") in BREATH_TOKENS and w["end"] - w["start"] < 0.4)]


def auto_debreath(src: str | Path, dst: str | Path, report: str | Path | None = None,
                  model_size: str = "small", words: list[dict] | None = None, fade: float = FADE) -> dict:
    src, dst = Path(src), Path(dst)
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "in.wav"
        _ffmpeg_to_wav(src, wav)
        x, sr = read_wav(wav)
        total = len(x) / sr
        if words is None:
            words = transcribe_words(wav, model_size)
        # 안전모드: -16dB 줄앞 onset 제거 규칙 비활성(첫자음 깎임 방지). plan_onset_segments 는 미사용.
        segs = merge(plan_word_segments(words, total))
        y = apply_silence(x, sr, segs, fade)
        out_wav = Path(td) / "out.wav"
        write_wav(out_wav, y, sr)
        if dst.suffix.lower() == ".wav":
            dst.write_bytes(out_wav.read_bytes())
        else:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out_wav), "-codec:a", "libmp3lame",
                            "-q:a", "2", str(dst)], check=True)
    rep = {"src": str(src), "dst": str(dst), "duration_sec": round(total, 3),
           "removed_count": len(segs), "removed_sec": round(sum(s["end"] - s["start"] for s in segs), 3),
           "segments": [{**s, "start": round(s["start"], 3), "end": round(s["end"], 3)} for s in segs],
           "words": [{**w, "start": round(w["start"], 3), "end": round(w["end"], 3)} for w in words]}
    if report:
        Path(report).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def mute_only(src, dst, report) -> dict:
    """기존 리포트 segments 위치를 길이 변경 없이 0 볼륨(20ms 페이드)으로 덮는다. 자르기 없음."""
    src, dst = Path(src), Path(dst)
    segs = json.loads(Path(report).read_text(encoding="utf-8"))["segments"]
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "in.wav"
        _ffmpeg_to_wav(src, wav)
        x, sr = read_wav(wav)
        y = apply_silence(x, sr, merge(segs))
        out = Path(td) / "out.wav"
        write_wav(out, y, sr)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(out), "-codec:a", "libmp3lame",
                        "-q:a", "2", str(dst)], check=True)
    return {"duration_sec": round(len(x) / sr, 3), "muted_count": len(segs)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--report"); ap.add_argument("--model", default="small")
    ap.add_argument("--mute-only", action="store_true", help="--report 의 segments 를 자르지 않고 무음 덮기")
    a = ap.parse_args()
    if a.mute_only:
        print(json.dumps(mute_only(a.src, a.dst, a.report), ensure_ascii=False)); sys.exit(0)
    r = auto_debreath(a.src, a.dst, a.report, a.model)
    print(json.dumps({k: r[k] for k in ("removed_count", "removed_sec")}, ensure_ascii=False))
