"""쇼츠 음성 후처리 기본 게이트(주열님 지시 2027-01-01): 모든 컷 음성은 합성 직후 이것을 거친다.

1) 배경 잡음 게이트(-45dB 이하, 발화 30ms 보호·15ms 페이드)
2) 들숨·숨소리 제거: 첫 단어 직전까지(맨 앞)와 단어 사이 220ms 이상 비발화 구간을 무음 처리,
   발화 쪽 경계는 40ms 페이드인(`Test/audio_utils/auto_debreath.py`, faster-whisper 단어 시각 기준)
CLI: python -m tools.voice_postgate in.wav out.wav   (studio venv 필요: faster-whisper)
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np

HEAD_FADE = 0.04
TAIL_SLACK = 0.25
_ROOT = Path(__file__).resolve().parents[1]


def _db(x):
    return 20 * np.log10(x + 1e-9)


def noise_gate(x: np.ndarray, sr: int, prot_ms: int = 30, fade_ms: int = 15, target: float = -45.0) -> np.ndarray:
    h = int(sr * .01)
    n = len(x)
    nf = n // h
    if nf < 3:
        return x
    rms = np.array([np.sqrt(np.mean(x[i * h:(i + 1) * h] ** 2) + 1e-12) for i in range(nf)])
    d = _db(rms)
    sp = d > np.percentile(d, 95) - 30
    k = round(prot_ms / 10)
    prot = sp.copy()
    for s in range(1, k + 1):
        prot[:-s] |= sp[s:]
        prot[s:] |= sp[:-s]
    g = np.where(prot, 1.0, np.minimum(1.0, 10 ** (target / 20) * 0.7 / rms))
    gs = np.pad(np.repeat(g, h), (0, n - nf * h), constant_values=1.0)
    f = int(sr * fade_ms / 1000)
    gs = np.convolve(np.pad(gs, (f // 2, f // 2), mode="edge"), np.ones(f) / f, mode="valid")[:n]
    return x * gs


def head_db(x: np.ndarray, sr: int, sec: float = 0.3) -> float:
    """맨 앞 sec 초의 최대 프레임(10ms RMS) dB. 숨소리가 있으면 -40dB 근처 이상으로 나온다."""
    h = int(sr * .01)
    seg = x[: int(sec * sr)]
    nf = max(1, len(seg) // h)
    return float(max(_db(np.sqrt(np.mean(seg[i * h:(i + 1) * h] ** 2) + 1e-12)) for i in range(nf)))


def head_onset(x: np.ndarray, sr: int, rel_db: float = 22.0, min_frames: int = 3) -> float:
    """발화 시작 시각(초): 10ms 프레임 RMS 가 (상위 5% 레벨 - rel_db) 를 min_frames 연속 넘는 첫 지점.
    Whisper 는 첫 단어 start 를 0.0 으로 잡는 일이 잦아 숨소리 판정에 못 쓴다 → 에너지 기준."""
    h = int(sr * .01)
    nf = len(x) // h
    d = np.array([_db(np.sqrt(np.mean(x[i * h:(i + 1) * h] ** 2) + 1e-12)) for i in range(nf)])
    thr = np.percentile(d, 95) - rel_db
    for i in range(nf - min_frames):
        if (d[i:i + min_frames] > thr).all():
            return i * 0.01
    return 0.0


def mute_head(x: np.ndarray, sr: int, fade: float = HEAD_FADE, guard: float = 0.03, lead: float = 0.08) -> tuple[np.ndarray, float]:
    """발화 시작 직전 구간(들숨·숨소리)을 무음 + 발화 직전 fade 초 선형 페이드인."""
    on = head_onset(x, sr)
    end = max(0.0, on - guard)
    if end <= 0.02:
        return x, 0.0
    g = np.ones(len(x), dtype=np.float32)
    e, f = int(end * sr), int(min(fade, end) * sr)
    g[:e - f] = 0.0
    g[e - f:e] = np.linspace(0, 1, f, dtype=np.float32)
    y = x * g
    cut = max(0, e - f - int(lead * sr))            # 앞쪽 무음은 잘라낸다(발화 직전 lead 초만 남김)
    return y[cut:], round(end, 3)


def postprocess_voice(raw_wav, out_wav, fade: float = HEAD_FADE, words: list[dict] | None = None) -> dict:
    sys.path.insert(0, str(_ROOT / "Test" / "audio_utils"))
    import auto_debreath as ad
    with tempfile.TemporaryDirectory() as td:
        src, g = Path(td) / "src.wav", Path(td) / "gated.wav"
        ad._ffmpeg_to_wav(Path(raw_wav), src)                 # 48k 모노 16bit
        x, sr = ad.read_wav(src)
        ad.write_wav(g, noise_gate(x, sr).astype(np.float32), sr)
        if words is None:                                  # 말끝 음절이 깎이지 않게 마지막 단어 끝에 여유를 준다(Whisper 끝 시각이 이른 편)
            words = ad.transcribe_words(g)
            if words:
                words[-1]['end'] += TAIL_SLACK
        rep = ad.auto_debreath(g, out_wav, fade=fade, words=words)
    y, _ = ad.read_wav(Path(out_wav))
    y, head_cut = mute_head(y.astype(np.float32), sr, fade)          # 맨 앞 들숨 제거(에너지 온셋 기준)
    ad.write_wav(Path(out_wav), y, sr)
    first = rep["words"][0]["start"] if rep["words"] else None
    after = head_db(y, sr, 0.08) if head_cut > 0.05 else None
    return {"src": str(raw_wav), "dst": str(out_wav), "sec": round(len(y) / sr, 3), "first_word": first,
            "head_removed_sec": head_cut,
            "head_db_before": round(head_db(x, sr), 1), "head_db_after": None if after is None else round(after, 1),
            "removed_count": rep["removed_count"], "words": [w["word"] for w in rep["words"]]}


if __name__ == "__main__":
    import json
    print(json.dumps(postprocess_voice(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=1))
