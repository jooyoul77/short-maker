"""컷 음성 정리: TTS 꼬리(말 끝 뒤 짧은 잡음 조각)·머리 조각 제거 + 40ms 마이크로 페이드. 24k mono 16bit wav 입출력."""
import wave
import numpy as np

HOP, THR, MINGAP, FRAG_MAX, FRAG_PEAK, FADE = 0.005, 0.010, 0.015, 0.12, 0.06, 0.040


def read(p):
    with wave.open(str(p)) as f:
        sr, ch, n = f.getframerate(), f.getnchannels(), f.getnframes()
        a = np.frombuffer(f.readframes(n), dtype=np.int16).astype(np.float64) / 32768
    return a.reshape(-1, ch).mean(1), sr


def segments(a, sr):
    h = int(HOP * sr)
    r = np.array([np.sqrt((a[i:i + h] ** 2).mean()) for i in range(0, len(a) - h + 1, h)])
    on = r >= THR
    segs, i = [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and on[j]:
                j += 1
            segs.append([i, j])
            i = j
        else:
            i += 1
    merged = []                       # 15ms 미만 틈은 같은 소리로 합친다
    for s in segs:
        if merged and (s[0] - merged[-1][1]) * HOP < MINGAP:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    return r, merged


def clean(src, dst):
    a, sr = read(src)
    r, sg = segments(a, sr)
    dropped = []
    dur = lambda s: (s[1] - s[0]) * HOP
    if len(sg) > 1 and dur(sg[-1]) < FRAG_MAX and r[sg[-1][0]:sg[-1][1]].max() < FRAG_PEAK:
        dropped.append(("tail", dur(sg[-1])))
        sg = sg[:-1]
    if len(sg) > 1 and dur(sg[0]) < FRAG_MAX and r[sg[0][0]:sg[0][1]].max() < FRAG_PEAK:
        dropped.append(("head", dur(sg[0])))
        sg = sg[1:]
    s0 = max(0, int((sg[0][0] * HOP - 0.04) * sr))
    s1 = min(len(a), int((sg[-1][1] * HOP + 0.008) * sr))
    y = a[s0:s1].copy()
    fl = int(FADE * sr)
    y[:fl] *= np.linspace(0, 1, fl) ** 1.5
    y[-fl:] *= np.linspace(1, 0, fl) ** 1.5
    with wave.open(str(dst), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(sr)
        f.writeframes((np.clip(y, -1, 1) * 32767).astype(np.int16).tobytes())
    return dropped
