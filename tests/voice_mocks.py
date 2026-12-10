"""작업 지시서 #184 테스트용 모의 STT·wav."""
from __future__ import annotations

import math
import wave
from array import array


def words(*sentences: str) -> list[dict]:
    out, t = [], 0.1
    for s in sentences:
        for w in s.split():
            out.append({"word": w, "start": round(t, 3), "end": round(t + 0.3, 3)})
            t += 0.35
        t += 0.3
    return out


def tone(path, sec=3.0, lead=0.0, amp=8000, rate=24000):
    x = array("h", [0] * int(rate * lead))
    x.extend(int(max(-32768, min(32767, amp * math.sin(2 * math.pi * 220 * i / rate)))) for i in range(int(rate * sec)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(x.tobytes())
    return path
