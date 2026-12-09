"""WAV 음성에서 평소보다 크게 말한 강조 구간을 찾고 몇 번째 컷인지 매긴다 (stdlib 전용, 파이프라인 미연결)."""
from __future__ import annotations

import array
import math
import statistics
import wave
from pathlib import Path


def read_wav_mono(path: str | Path) -> tuple[list[float], int]:
    """16-bit PCM 만. 그 외 ValueError. 다채널은 평균 모노. 샘플은 -1.0~1.0."""
    with wave.open(str(path), "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError(f"16-bit PCM WAV 만 지원: sampwidth={w.getsampwidth()}바이트")
        if w.getcomptype() != "NONE":
            raise ValueError(f"16-bit PCM WAV 만 지원: 압축 {w.getcomptype()}")
        ch, sr = w.getnchannels(), w.getframerate()
        raw = array.array("h")
        raw.frombytes(w.readframes(w.getnframes()))
    if ch == 1:
        return [s / 32768.0 for s in raw], sr
    return [sum(raw[i:i + ch]) / (ch * 32768.0) for i in range(0, len(raw) - ch + 1, ch)], sr


def _window_db(samples: list[float], sample_rate: int, window_sec: float) -> list[tuple[float, float, float]]:
    n = max(1, int(window_sec * sample_rate))
    out = []
    for i in range(0, len(samples), n):
        win = samples[i:i + n]
        rms = math.sqrt(sum(x * x for x in win) / len(win))
        if rms > 0:                                   # 무음(-inf) 제외
            out.append((i / sample_rate, (i + len(win)) / sample_rate, 20 * math.log10(rms)))
    return out


def find_emphasis_spans(samples: list[float], sample_rate: int, *, window_sec: float = 0.05,
                        min_gap_sec: float = 0.12, rel_db: float = 6.0, max_spans: int = 8) -> list[dict]:
    """창별 RMS dB 가 (중앙값 + rel_db) 이상인 구간. 간격이 min_gap_sec 미만이면 병합."""
    wins = _window_db(samples, sample_rate, window_sec)
    if not wins:
        return []
    limit = statistics.median(d for _, _, d in wins) + rel_db
    groups: list[list[tuple[float, float, float]]] = []
    for w in wins:
        if w[2] < limit:
            continue
        if groups and w[0] - groups[-1][-1][1] < min_gap_sec:
            groups[-1].append(w)
        else:
            groups.append([w])
    spans = [{"start": g[0][0], "end": g[-1][1], "peak_db": max(d for _, _, d in g),
              "mean_db": sum(d for _, _, d in g) / len(g)} for g in groups]
    spans = sorted(spans, key=lambda s: s["peak_db"], reverse=True)[:max(0, max_spans)]
    return sorted(spans, key=lambda s: s["start"])


def spans_to_cut_index(spans: list[dict], cut_sec: list[float]) -> list[int]:
    """cut_sec 누적합 기준으로 span 시작이 속한 컷 번호(0부터). 범위 밖은 마지막 컷."""
    ends, t = [], 0.0
    for c in cut_sec:
        t += c
        ends.append(t)
    last = max(len(ends) - 1, 0)
    out = []
    for s in spans:
        idx = last
        for k, e in enumerate(ends):
            if s["start"] < e:
                idx = k
                break
        out.append(idx)
    return out
