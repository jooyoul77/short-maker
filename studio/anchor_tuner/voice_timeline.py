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


# ---- #254: 지시서 §4 자동 배치(문장 단위) → timeline.auto + blinks + gaze_windows ----
RAMP = 0.45   # motion.RAMP2 와 같은 값(motion 은 cv2 를 불러서 여기선 복제)


def _gap(a0, a1, b0, b1):
    return max(b0 - a1, a0 - b1)


def build_stage2(an: dict, motion: dict, graph_sentence: int = 2) -> dict:
    """순수 함수(테스트용). 반환 {auto, blinks, gaze_windows, warnings}."""
    from . import eyelid_curve as EC
    dur = an["duration"]; speech = speech_segments(an["silences"], dur); warns: list[str] = []
    if not speech:
        return {"auto": [], "blinks": [], "gaze_windows": [], "warnings": ["음성 문장 없음"]}
    gi = min(max(graph_sentence, 1), len(speech)) - 1
    if graph_sentence - 1 != gi:
        warns.append(f"문장이 {len(speech)}개뿐이라 그래프 문장을 {gi + 1}번째로 보정")
    ev, win = [], []
    for i, (s, e) in enumerate(speech):
        nxt = speech[i + 1][0] if i + 1 < len(speech) else dur
        if i == gi:
            end = e - (0.30 if (nxt - e) + 0.25 < RAMP else 0.25)   # 반환 램프가 쉼보다 길면 0.30초 전부터 복귀
            if end - (s + 0.15) > 0.3:
                win.append({"start": round(s + 0.15, 3), "end": round(end, 3), "target": "graph",
                            "reason": f"그래프 설명 문장 {s:.2f}~{e:.2f}초: 시작+0.15 ~ 끝-{e - end:.2f}"})
                ev.append({"t": round(s + 0.15, 3), "kind": "gaze", "value": "graph", "reason": "그래프 설명 문장"})
                ev.append({"t": round(end, 3), "kind": "gaze", "value": "front", "reason": "그래프 시선 해제(쉼 안에서 복귀)"})
            else:
                warns.append("그래프 문장이 너무 짧아 그래프 시선 생략")
        else:
            ev.append({"t": round(s, 3), "kind": "gaze", "value": "front", "reason": "문장 시작 정면"})
    others = [(e - s, s, e) for i, (s, e) in enumerate(speech) if i != gi]
    if others:
        ln, s, e = max(others)
        if ln < 1.6:
            warns.append(f"원고 후보 문장({ln:.2f}초)이 1.6초 미만 → 원고 시선 생략")
        else:
            t0 = s + 0.4 * ln
            win.append({"start": round(t0, 3), "end": round(t0 + 0.8, 3), "target": "script",
                        "reason": f"그래프 문장 제외 가장 긴 문장 {s:.2f}~{e:.2f}초의 40% 지점부터 0.8초"})
            ev.append({"t": round(t0, 3), "kind": "gaze", "value": "script", "reason": "원고 읽는 시선(짧게)"})
            ev.append({"t": round(t0 + 0.8, 3), "kind": "gaze", "value": "front", "reason": "원고 시선 해제"})
    else:
        warns.append("원고 후보 문장 없음 → 원고 시선 생략")
    ev.append({"t": round(speech[-1][1], 3), "kind": "gaze", "value": "front", "reason": "마지막 문장 끝 → 정면 복귀"})
    avoid = [(w["start"] - 0.05, w["end"] + RAMP) for w in win]
    plan = EC.pick_blink_plan(an["silences"], dur, avoid=avoid, sentence_starts=[s for s, _ in speech])
    blinks = [{"t": round(t, 3), "reason": why} for t, why in plan]
    for b in blinks:
        ev.append({"t": b["t"], "kind": "blink", "value": "stage2", "reason": b["reason"]})
    if not 2 <= len(blinks) <= 3:
        warns.append(f"깜빡임 {len(blinks)}개(목표 2~3)")
    # ⑤ 강조 끄덕임: RMS 100ms 상위 15% 피크, 최대 2회·2.0초 간격, 깜빡임·시선 구간과 겹치면 제외
    if motion["nod_strength"] > 0:
        inside = [(t, r) for t, r in zip(an["win_t"], an["win_rms"]) if any(s <= t + 0.05 <= e for s, e in speech)]
        if inside:
            vals = sorted(r for _, r in inside); thr = vals[int(len(vals) * 0.85)] if len(vals) > 6 else vals[-1]
            rm = dict(zip(an["win_t"], an["win_rms"])); peaks = []
            for t, r in inside:
                if r >= thr and r >= rm.get(round(t - 0.1, 1), 0.0) and r >= rm.get(round(t + 0.1, 1), 0.0):
                    peaks.append((r, t))
            chosen = []
            for r, t in sorted(peaks, reverse=True):
                nt = max(t - 0.15, 0.0)
                if t >= dur - 0.7 or len(chosen) >= 2 or any(abs(nt - c[1]) < 2.0 for c in chosen):
                    continue
                if any(_gap(nt, nt + 0.5, b["t"], b["t"] + EC.BLINK_LEN) < 0.4 for b in blinks):
                    continue
                if any(_gap(nt, nt + 0.5, w["start"] - 0.1, w["end"] + RAMP) < 0 for w in win):
                    continue
                chosen.append((r, nt, t))
            for r, nt, t in sorted(chosen, key=lambda c: c[1]):
                ev.append({"t": round(nt, 3), "kind": "nod", "value": "light", "reason": f"강세 후보 {t:.1f}초(RMS {r:.3f}, 상위15% 기준 {thr:.3f})"})
            if not chosen:
                warns.append("끄덕임 후보가 모두 깜빡임·시선과 겹쳐 생략")
    order = {"gaze": 0, "blink": 1, "nod": 2}
    ev.sort(key=lambda e: (e["t"], order.get(e["kind"], 9)))
    return {"auto": ev, "blinks": blinks, "gaze_windows": sorted(win, key=lambda w: w["start"]), "warnings": warns}


def make_stage2_config(base="studio/anchor_tuner/configs/anchor_studio_stage1_v1.json", name="anchor_tuning_stage2_v1", graph_sentence=2):
    """#253 설정을 읽어 새 이름으로만 저장(schema.save_config 는 기존 이름 덮어쓰기·잠금 파일 수정 거부)."""
    import copy
    cfg = copy.deepcopy(schema.load_config(schema.ROOT / base))
    an = analyze(cfg["timeline"]["audio"], cfg["timeline"]["duration_s"])
    r = build_stage2(an, cfg["motion"], graph_sentence)
    cfg["name"] = name; cfg["locked"] = False
    cfg["timeline"].update(auto=r["auto"], blinks=r["blinks"], gaze_windows=r["gaze_windows"], stage2_warnings=r["warnings"])
    cfg["motion"]["gaze"] = {k: dict(v) for k, v in __import__("studio.anchor_tuner.motion", fromlist=["GAZE_AMP"]).GAZE_AMP.items()}
    return schema.save_config(cfg)


if __name__ == "__main__":
    import sys
    if "--stage2" in sys.argv:
        print(make_stage2_config())


# ---- #255: 쉼 전용 불규칙 깜빡임 + 그래프 시선 1곳(원고 시선 없음) + 시안 3종 정의 ----
VARIANTS = {"A": {"blink": False, "depth": 0.0, "gaze": False, "name": "깜빡임 끔·정면(입 기준선)"},
            "B": {"blink": True, "depth": 0.8, "gaze": False, "name": "쉼 깜빡임 2회·depth 0.8·정면"},
            "C": {"blink": True, "depth": 0.8, "gaze": True, "name": "B + 그래프 시선 1곳"}}


def build_stage3(an: dict, motion: dict, graph_sentence: int = 2) -> dict:
    """순수 함수(테스트용). 반환 {auto, blinks, gaze_windows, warnings, verify, variants}."""
    from . import eyelid_curve as EC
    dur = an["duration"]; speech = speech_segments(an["silences"], dur); warns: list[str] = []
    if not speech:
        return {"auto": [], "blinks": [], "gaze_windows": [], "warnings": ["음성 문장 없음"], "verify": [], "variants": VARIANTS}
    gi = min(max(graph_sentence, 1), len(speech)) - 1
    plan = EC.pick_blink_plan3(an["silences"], dur)
    blinks = [{"t": round(t, 3), "reason": why} for t, why in plan]
    s, e = speech[gi]
    start, end = s + 0.15, e - 0.25
    for b in blinks:   # 시선 해제 램프가 깜빡임과 겹치면 해제를 앞당긴다
        if b["t"] < end + RAMP and b["t"] + EC.BLINK_LEN3 > start - 0.05 and b["t"] > start:
            end = min(end, b["t"] - RAMP - 0.02)
    win, ev = [], []
    if end - start > 0.3:
        win.append({"start": round(start, 3), "end": round(end, 3), "target": "graph",
                    "reason": f"그래프 설명 문장 {s:.2f}~{e:.2f}초: 시작+0.15 ~ {end:.2f}(깜빡임과 램프 겹침 방지로 앞당김 포함)"})
        ev += [{"t": win[0]["start"], "kind": "gaze", "value": "graph", "reason": "그래프 설명 문장"},
               {"t": win[0]["end"], "kind": "gaze", "value": "front", "reason": "그래프 시선 해제(쉼 안에서 복귀)"}]
    else:
        warns.append("그래프 문장이 너무 짧아 그래프 시선 생략")
    for b in blinks:
        ev.append({"t": b["t"], "kind": "blink", "value": "stage3", "reason": b["reason"]})
    n_sil = sum(1 for a_, b_ in an["silences"] if b_ - a_ >= EC.BLINK_LEN3 + 0.1)
    if len(blinks) < 3:
        warns.append(f"쉼 {n_sil}곳 → {len(blinks)}회, 간격 {max(len(blinks) - 1, 0)}개")
    if blinks and blinks[0]["t"] > 4.0:
        warns.append(f"처음 {blinks[0]['t']:.1f}초에는 깜빡임이 없다(쉼 전용 규칙)")
    verify = []
    for b in blinks:
        t = b["t"]; ins = any(s0 - 0.1 <= t <= e0 + 0.1 for s0, e0 in an["silences"])
        ws = [r for tt, r in zip(an["win_t"], an["win_rms"]) if tt + 0.1 > t and tt < t + EC.BLINK_LEN3]
        mx = max(ws) if ws else 0.0; db = 20 * __import__("math").log10(max(mx, 1e-9))
        verify.append({"t": t, "inside_silence_pm0.1": ins, "max_rms_100ms": round(mx, 5), "max_rms_db": round(db, 1), "below_-35dB": db < -35.0})
    ev.sort(key=lambda x: x["t"])
    return {"auto": ev, "blinks": blinks, "gaze_windows": win, "warnings": warns, "verify": verify, "variants": VARIANTS}


def make_stage3_config(base="studio/anchor_tuner/configs/anchor_tuning_stage2_v1.json", name="anchor_tuning_stage3_v1", graph_sentence=2, graph_iris=-2.0):
    """#254 설정을 읽기만 하고 새 이름으로 저장. 머리 기준선 nod=tilt=0."""
    import copy
    cfg = copy.deepcopy(schema.load_config(schema.ROOT / base))
    an = analyze(cfg["timeline"]["audio"], cfg["timeline"]["duration_s"])
    r = build_stage3(an, cfg["motion"], graph_sentence)
    cfg["name"] = name; cfg["locked"] = False
    cfg["motion"]["nod_strength"] = 0.0; cfg["motion"]["tilt_strength"] = 0.0
    cfg["motion"]["gaze"]["graph"]["iris"] = graph_iris
    cfg["timeline"].update(auto=r["auto"], blinks=r["blinks"], gaze_windows=r["gaze_windows"], stage2_warnings=r["warnings"], stage3_verify=r["verify"])
    cfg["mouth"] = {**cfg["mouth"], "blink_depth": 0.8, "variants": r["variants"]}
    return schema.save_config(cfg)
