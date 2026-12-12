"""B안 음성 분석(문장·쉼·강세) → 자동 배치 + unsupported. 입력은 11.05초 클립(TTS 재합성 없음)."""
from __future__ import annotations

import re
import subprocess

from . import schema

FF = "ffmpeg"


def analyze(audio: str, duration: float = schema.DURATION) -> dict:
    import numpy as np
    src = str(schema.ROOT / audio)
    r = subprocess.run([FF, "-hide_banner", "-t", str(duration), "-i", src, "-af", "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", r.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    sil = []
    for i, s in enumerate(starts):
        sil.append((max(s, 0.0), ends[i] if i < len(ends) else duration))
    pcm = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-t", str(duration), "-i", src, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True).stdout
    x = np.frombuffer(pcm, np.float32)
    n = len(x) // 1600
    rms = np.sqrt((x[: n * 1600].reshape(n, 1600) ** 2).mean(1)) if n else np.zeros(0)
    return {"silences": sil, "win_t": [i * 0.1 for i in range(n)], "win_rms": [float(v) for v in rms], "duration": duration}


def speech_segments(silences, duration):
    segs, cur = [], 0.0
    for s, e in sorted(silences):
        if s - cur >= 0.15:
            segs.append((cur, s))
        cur = max(cur, e)
    if duration - cur >= 0.15:
        segs.append((cur, duration))
    return segs


def build_timeline(an: dict, motion: dict, graph_sentence: int = 2) -> list[dict]:
    """순수 함수(테스트용). 지시서 §5 ①~⑤ 순서 고정."""
    dur = an["duration"]
    speech = speech_segments(an["silences"], dur)
    if not speech:
        return []
    close = schema.EYELID_SPEEDS[motion["eyelid_speed"]]
    blink_len = close * 2.5 + 0.04
    ev: list[dict] = []
    gi = min(max(graph_sentence, 1), len(speech)) - 1
    base_gaze = motion["gaze_target"]
    for i, (s, e) in enumerate(speech):
        if i == gi:
            note = "" if graph_sentence - 1 == gi else f" (문장이 {len(speech)}개뿐이라 {gi + 1}번째로 보정)"
            ev.append({"t": s, "kind": "gaze", "value": "graph", "reason": f"그래프 설명 문장{note}"})
            if motion["gesture"]["enabled"]:
                ev.append({"t": s + 0.3, "kind": "gesture", "value": motion["gesture"]["point_dir"], "reason": "그래프 설명 제스처 요청 1회(손 에셋 없으면 unsupported)"})
        else:
            ev.append({"t": s, "kind": "gaze", "value": base_gaze, "reason": "문장 시작"})
    # ③ 쉼 구간 → 깜빡임 1회 + 눈동자 고정
    pauses = []
    for i in range(len(speech)):
        end = speech[i][1]
        nxt = speech[i + 1][0] if i + 1 < len(speech) else dur
        if nxt - end >= 0.2:
            pauses.append((end, nxt))
    pause_blinks = []
    can_blink = motion["blink_interval_s"] is not None
    for ps, pe in pauses:
        ev.append({"t": ps, "kind": "pupil", "value": "fixed", "reason": f"쉼 {ps:.2f}~{pe:.2f}초 눈동자 고정", "until": round(pe, 3)})
        if not can_blink:
            continue
        t = ps + 0.08
        if t + blink_len <= min(pe + 0.1, dur - 0.05):
            ev.append({"t": t, "kind": "blink", "value": "pause", "reason": f"쉼 구간 깜빡임(쉼 우선, 쉼 {ps:.2f}~{pe:.2f})"})
            pause_blinks.append(t)
        else:
            ev.append({"t": ps, "kind": "note", "value": "blink_skipped", "reason": "쉼이 짧아 깜빡임이 쉼 안에 안 끝남 → 생략(클립 끝 정면 유지)"})
    if can_blink:  # 주기 깜빡임: 쉼과 겹치면 쉼 우선
        iv = motion["blink_interval_s"]; k = 0.5
        while iv * k < dur - blink_len - 0.1:
            t = iv * k; k += 1
            in_pause = any(ps - 0.1 <= t <= pe for ps, pe in pauses)
            if in_pause or any(abs(t - pb) < 1.0 for pb in pause_blinks):
                continue
            ev.append({"t": t, "kind": "blink", "value": "interval", "reason": f"주기 {iv}초"})
    # ④ 강세 후보(RMS 100ms 상위 15% 피크) → 끄덕임
    if motion["nod_strength"] > 0:
        inside = [(t, r) for t, r in zip(an["win_t"], an["win_rms"]) if any(s <= t + 0.05 <= e for s, e in speech)]
        if inside:
            vals = sorted(r for _, r in inside)
            thr = vals[int(len(vals) * 0.85)] if len(vals) > 6 else vals[-1]
            rm = dict(zip(an["win_t"], an["win_rms"]))
            peaks = []
            for t, r in inside:
                a, b = rm.get(round(t - 0.1, 1), 0.0), rm.get(round(t + 0.1, 1), 0.0)
                if r >= thr and r >= a and r >= b:
                    peaks.append((r, t))
            chosen = []
            for r, t in sorted(peaks, reverse=True):
                if all(abs(t - c) >= 1.0 for _, c in chosen) and len(chosen) < 3 and t < dur - 0.7:
                    chosen.append((r, t))
            for r, t in sorted(chosen, key=lambda x: x[1]):
                ev.append({"t": max(t - 0.15, 0.0), "kind": "nod", "value": "light", "reason": f"강세 후보 {t:.1f}초(RMS {r:.3f}, 상위15% 기준 {thr:.3f})"})
    ev.append({"t": speech[-1][1], "kind": "gaze", "value": "front", "reason": "마지막 문장 끝 → 정면 복귀"})
    order = {"gaze": 0, "gesture": 1, "pupil": 2, "blink": 3, "nod": 4, "note": 5}
    ev.sort(key=lambda e: (round(e["t"], 3), order.get(e["kind"], 9)))
    for e in ev:
        e["t"] = round(e["t"], 3)
    return ev


def auto_timeline(cfg: dict, graph_sentence: int = 2) -> tuple[list[dict], dict]:
    an = analyze(cfg["timeline"]["audio"], cfg["timeline"]["duration_s"])
    return build_timeline(an, cfg["motion"], graph_sentence), an
