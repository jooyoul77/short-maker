"""음성 모니터 — 블록 간 피치·바닥 노이즈·대본 일치·속도/라우드니스·아티팩트(클릭·꼬리 지지직) 5지표.

  python -m studio.tools.voice_monitor a.mp3 b.wav --json     (파일마다 하나의 합본/블록으로 보고 artifacts+noise+loudness)
  python -m studio.tools.voice_monitor --selftest             (GPU·네트워크 0회)
각 지표 {value, unit, warn, ok, why}, 종합 verdict(ok/warn/fail)와 warnings.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 16000
ART_BAND = (5000.0, 8000.0)
ART_DB = 12.0
ART_FRAME = 0.010
CLICK_MAX = 3
ART_MED = 20          # 지역 중앙값 ±프레임
TAIL_SEC = 0.400
SEAM_WIN = 0.020
EDGE_SEC = 0.100
EDGE_OK = 0.2
EDGE_WARN = 0.4
RANK = {"ok": 0, "warn": 1, "fail": 2}


def _run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def load(path, sr: int = SR) -> np.ndarray:
    """어떤 형식이든 ffmpeg 로 mono float32 로 읽는다."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ar", str(sr), "-ac", "1", "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-300:])
    return np.frombuffer(r.stdout, dtype="<f4").copy()


def _m(value, unit, level, why):
    return {"value": value, "unit": unit, "ok": level == "ok", "warn": level == "warn", "level": level, "why": why}


# ------------------------------------------------------------------ ⑤ 아티팩트
def artifacts(wav, seam: tuple[float, float] | None = None, x: np.ndarray | None = None) -> dict:
    """10ms 프레임 5~8kHz 에너지가 지역 중앙값(±20프레임) 대비 +12dB 초과인 프레임, 꼬리 400ms, 이음매 도약."""
    if x is None:
        x = load(wav)
    n = int(SR * ART_FRAME)
    nf = len(x) // n
    if nf < 3:
        return {"frames": [], "count": 0, "tail_exceed": False, "seam": None,
                **_m(0, "frames", "ok", "너무 짧아 측정 불가")}
    fr = x[:nf * n].reshape(nf, n) * np.hanning(n).astype(np.float32)
    spec = np.abs(np.fft.rfft(fr, axis=1)) ** 2
    f = np.fft.rfftfreq(n, 1 / SR)
    band = (f >= ART_BAND[0]) & (f <= ART_BAND[1])
    e = 10 * np.log10(spec[:, band].sum(axis=1) + 1e-12)
    tot = 10 * np.log10(spec.sum(axis=1) + 1e-12)
    share = 10 ** ((e - tot) / 10)                      # 5~8kHz 가 전체에서 차지하는 비율
    over = np.zeros(nf, bool)
    for i in range(nf):
        lo, hi = max(0, i - ART_MED), min(nf, i + ART_MED + 1)
        nb = np.concatenate([e[lo:i], e[i + 1:hi]])
        med = float(np.median(nb)) if nb.size else float(e[i])
        over[i] = (e[i] - med > ART_DB) and e[i] > -60
    # 연속 구간(run) 으로 묶는다. 마찰음(ㅅ·ㅆ)은 60ms 이상 이어지므로 ≤CLICK_MAX 프레임인 버스트만 클릭으로 본다.
    runs, i = [], 0
    while i < nf:
        if over[i]:
            j = i
            while j + 1 < nf and over[j + 1]:
                j += 1
            runs.append((i, j))
            i = j + 1
        else:
            i += 1
    clicks = [(a_, b_) for a_, b_ in runs if b_ - a_ + 1 <= CLICK_MAX and float(share[a_:b_ + 1].max()) >= 0.5]
    times = [round(a_ * ART_FRAME, 2) for a_, _b in clicks]
    tail_from = len(x) / SR - TAIL_SEC
    # 꼬리 지지직: 마지막 400ms 에서 5~8kHz 비율이 높은 채 소리가 이어지는 프레임(길이 무관)
    tf = [round(k * ART_FRAME, 2) for k in range(nf)
          if k * ART_FRAME >= tail_from and share[k] >= 0.5 and tot[k] > -50]
    hf_count = len(clicks) + (1 if tf else 0)      # 참고값(마찰음 과검출) — 판정에 쓰지 않는다
    edge = edge_max_step(x)
    level = "ok" if edge <= EDGE_OK else "warn" if edge <= EDGE_WARN else "fail"
    res = {"frames": times, "count": hf_count, "clicks": len(clicks), "over_frames": int(over.sum()),
           "tail_exceed": bool(tf), "tail_frames": tf,
           "edge_max_step": edge, "hf_spike_count": hf_count, "seam_max_step": None}
    if seam:
        a, b = seam
        w = int(SEAM_WIN * SR)
        ia, ib = int(a * SR), int(b * SR)
        pre, post = x[max(0, ia - w):ia], x[ib:ib + w]
        steps = [float(np.max(np.abs(np.diff(v)))) for v in (pre, post) if v.size > 1]
        res["seam_max_step"] = round(max(steps), 4) if steps else None
        res["seam"] = {"at": [round(a, 2), round(b, 2)], "max_jump": res["seam_max_step"],
                       "rms_pre": round(float(np.sqrt(np.mean(pre ** 2))), 5) if pre.size else None,
                       "rms_post": round(float(np.sqrt(np.mean(post ** 2))), 5) if post.size else None}
    else:
        res["seam"] = None
    res.update(_m(edge, "max|Δ|", level,
                  f"끝점 도약 {edge} (참고: 5~8kHz 스파이크 {hf_count}건, 마찰음 포함)"))
    return res


def edge_max_step(x: np.ndarray) -> float:
    """처음·마지막 100ms 에서 인접 샘플 차이 최대값(절단 클릭 판정의 주 지표)."""
    w = int(EDGE_SEC * SR)
    if len(x) < 4:
        return 0.0
    return round(float(max(np.max(np.abs(np.diff(x[:w]))), np.max(np.abs(np.diff(x[-w:]))))), 4)


def find_seam(x: np.ndarray, min_gap: float = 0.4) -> tuple[float, float] | None:
    """합본에서 가장 긴 무음 구간의 경계(초)."""
    n = int(SR * 0.008)
    nf = len(x) // n
    if nf < 4:
        return None
    r = np.sqrt(np.mean(x[:nf * n].reshape(nf, n) ** 2, axis=1))
    quiet = r < max(1e-4, 0.02 * float(np.percentile(r, 95)))
    best, s = None, None
    for i, q in enumerate(list(quiet) + [False]):
        if q and s is None:
            s = i
        elif not q and s is not None:
            if (i - s) * 0.008 >= min_gap and (best is None or i - s > best[1] - best[0]):
                best = (s, i)
            s = None
    if best and best[0] > 0 and best[1] < nf:
        return best[0] * 0.008, best[1] * 0.008
    return None


# ------------------------------------------------------------------ ② 노이즈
def noise(x: np.ndarray) -> dict:
    n = int(SR * 0.008)
    nf = len(x) // n
    r = np.sqrt(np.mean(x[:nf * n].reshape(nf, n) ** 2, axis=1)) + 1e-9
    db = 20 * np.log10(r)
    floor = float(np.mean(db[db <= np.percentile(db, 10)]))
    p90 = float(np.percentile(db, 90))
    level = "ok" if floor <= -55 else "warn" if floor <= -40 else "fail"
    out = _m(round(floor, 1), "dBFS", level, f"바닥 {floor:.1f}dBFS, SNR {p90 - floor:.1f}dB")
    out["snr_db"] = round(p90 - floor, 1)
    return out


# ------------------------------------------------------------------ ① 피치
def _f0_stats(x: np.ndarray) -> dict:
    from studio.tools.anchor_voice_lab import _f0_rms
    f0, _ = _f0_rms(x)
    v = f0[~np.isnan(f0)]
    if v.size == 0:
        return {"median": None, "std": None, "iqr": None, "voiced": 0.0}
    q1, q3 = np.percentile(v, [25, 75])
    return {"median": round(float(np.median(v)), 1), "std": round(float(np.std(v)), 1),
            "iqr": round(float(q3 - q1), 1), "voiced": round(float(v.size / len(f0)), 3)}


def pitch(xs: list[np.ndarray], ref_f0_hz: float = 197.5) -> dict:
    st = [_f0_stats(x) for x in xs]
    meds = [s["median"] for s in st if s["median"] is not None]
    d = round(max(meds) - min(meds), 1) if len(meds) >= 2 else 0.0
    level = "ok" if d <= 3 else "warn" if d <= 5 else "fail"
    why = f"ΔF0 {d}Hz" + (" — 성우 바뀜 의심" if level == "fail" else "")
    out = _m(d, "Hz", level, why)
    out.update(blocks=st, ref_f0_hz=ref_f0_hz,
               ref_offset=[round(m - ref_f0_hz, 1) for m in meds])
    return out


# ------------------------------------------------------------------ ④ 속도·라우드니스
def loudness(path) -> dict:
    r = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
              "loudnorm=I=-16:TP=-1.5:print_format=json", "-f", "null", "-"])
    try:
        i = float(re.search(r'"input_i"\s*:\s*"(-?[\d.]+)"', r.stderr).group(1))
        tp = float(re.search(r'"input_tp"\s*:\s*"(-?[\d.]+)"', r.stderr).group(1))
    except Exception:  # noqa: BLE001
        return {"lufs": None, "tp": None}
    return {"lufs": round(i, 2), "tp": round(tp, 2)}


def pace_loud(path, seconds: float, chars: int | None) -> dict:
    ld = loudness(path)
    sps = round(chars / seconds, 2) if chars and seconds else None
    bad = []
    if sps is not None and not 4 <= sps <= 6:
        bad.append(f"속도 {sps}음절/초")
    if ld["lufs"] is not None and abs(ld["lufs"] + 16) > 1:
        bad.append(f"LUFS {ld['lufs']}")
    if ld["tp"] is not None and ld["tp"] > -1.0:
        bad.append(f"TP {ld['tp']}")
    out = _m(sps, "syl/s", "ok" if not bad else "warn", ", ".join(bad) or "속도·LUFS·TP 범위 안")
    out.update(ld)
    return out


# ------------------------------------------------------------------ ③ 대본 일치
WANT_DEFAULT = [816, 19, 822, 6, 11]


def script_match(path, text: str, want=None) -> dict:
    from studio.pipeline.align import transcribe
    from studio.tools import voice_metrics as vm
    segs, _ = transcribe(str(path), "small", log=lambda *a, **k: None)
    heard = " ".join(t for t, _s, _e in segs).strip()
    cer = round(vm.jamo_cer(vm.canon(text), vm.canon(heard)), 4)
    nums = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", vm.canon(heard))]
    miss = vm.missing_values(list(want or WANT_DEFAULT), nums)
    level = "fail" if miss or cer > 0.05 else "warn" if cer > 0.02 else "ok"
    out = _m(cer, "CER", level, f"CER {cer}, 숫자 누락 {len(miss)}건")
    out.update(stt=heard, missing_numbers=miss)
    return out


# ------------------------------------------------------------------ 종합
def measure(blocks: list[Path], full: Path, script: list[str], ref_f0_hz: float = 197.5,
            with_stt: bool = True) -> dict:
    xs = [load(b) for b in blocks]
    xf = load(full)
    m: dict = {"pitch": pitch(xs, ref_f0_hz), "noise": noise(xf)}
    secs = len(xf) / SR
    chars = len(re.sub(r"\s", "", "".join(script))) if script else None
    m["pace_loudness"] = pace_loud(full, secs, chars)
    if with_stt and script:
        try:
            m["script_match"] = script_match(full, " ".join(script))
        except Exception as e:  # noqa: BLE001
            m["script_match"] = _m(None, "CER", "warn", f"STT 실패 {type(e).__name__}")
    m["artifacts"] = artifacts(full, find_seam(xf), x=xf)
    lv = [v["level"] for v in m.values() if isinstance(v, dict) and "level" in v]
    worst = max(lv, key=lambda k: RANK[k]) if lv else "ok"
    return {"metrics": m, "verdict": worst,
            "warnings": [f"{k}: {v['why']}" for k, v in m.items() if isinstance(v, dict) and v.get("level") in ("warn", "fail")]}


# ------------------------------------------------------------------ selftest
def _tone(sec, f=200.0, amp=0.3):
    t = np.arange(int(sec * SR)) / SR
    return (amp * np.sin(2 * np.pi * f * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)


def selftest() -> bool:
    import tempfile
    import wave
    rng = np.random.default_rng(0)
    bad = []
    clean = np.concatenate([_tone(1.0), np.zeros(int(0.6 * SR), np.float32), _tone(1.0)])
    clean = clean + rng.normal(0, 1e-4, len(clean)).astype(np.float32)
    dirty = clean.copy()
    s = int(0.5 * SR)
    for k in range(4):   # 5~8kHz 클릭 4개
        i = s + k * 1600
        t = np.arange(160) / SR
        dirty[i:i + 160] += (0.4 * np.sin(2 * np.pi * 6500 * t)).astype(np.float32)
    a0, a1 = artifacts(None, x=clean), artifacts(None, x=dirty)
    if a0["hf_spike_count"] != 0:
        bad.append(f"clean count {a0['hf_spike_count']}")
    if a1["hf_spike_count"] < 3:
        bad.append(f"dirty hf {a1['hf_spike_count']}")
    if a0["level"] != "ok" or a0["edge_max_step"] > 0.2:
        bad.append(f"clean edge {a0['edge_max_step']}")
    cut = clean.copy()
    cut[-1600:] = cut[-1600:] * 0 + 0.55 * np.sign(np.sin(np.arange(1600) * 0.5)).astype(np.float32)
    if artifacts(None, x=cut)["level"] != "fail":
        bad.append("cut tail not fail")
    tail = clean.copy()
    tail[-1200:-1040] += (0.4 * np.sin(2 * np.pi * 6500 * np.arange(160) / SR)).astype(np.float32)
    if not artifacts(None, x=tail)["tail_exceed"]:
        bad.append("tail")
    sm = find_seam(clean)
    if not sm or abs(sm[0] - 1.0) > 0.05:
        bad.append(f"seam {sm}")
    sj = artifacts(None, seam=sm, x=clean)["seam"]
    if not sj or sj["max_jump"] is None:
        bad.append("seam jump")
    n0, n1 = noise(clean), noise(clean + rng.normal(0, 0.03, len(clean)).astype(np.float32))
    if n0["level"] != "ok" or n1["level"] == "ok":
        bad.append(f"noise {n0['level']} {n1['level']}")
    p_ok = pitch([_tone(1.0, 200), _tone(1.0, 201)])
    p_bad = pitch([_tone(1.0, 190), _tone(1.0, 210)])
    if p_ok["level"] != "ok" or p_bad["level"] != "fail":
        bad.append(f"pitch {p_ok['value']} {p_bad['value']}")
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "t.wav"
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((clean * 32767).astype("<i2").tobytes())
        if len(load(p)) != len(clean):
            bad.append("load")
        r = measure([p, p], p, [], with_stt=False)
        if r["verdict"] not in RANK or "artifacts" not in r["metrics"]:
            bad.append("measure")
    print("voice_monitor selftest", "FAIL " + ", ".join(bad) if bad else "OK")
    return not bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 2
    out = {}
    for f in a.files:
        x = load(f)
        out[f] = {"artifacts": artifacts(f, find_seam(x), x=x), "noise": noise(x), "loudness": loudness(f),
                  "pitch": _f0_stats(x)}
    print(json.dumps(out, ensure_ascii=False, indent=2) if a.json else out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
