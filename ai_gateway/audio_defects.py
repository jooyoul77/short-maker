"""오디오 결함 검출·복구 (클리핑·포화 연속 샘플·True Peak 초과·말미 노이즈 버스트·컷 경계 급단절).

#econ_kshape 사고: Gemini TTS 마지막 문장 wav 끝 0.2초에 풀스케일(±1.0) 노이즈가 붙어 영상 막판에
'지직' 소리가 났는데, STT 는 문맥으로 보정해 잡지 못했다. 파형 자체를 검사한다. numpy+wave 만 사용.
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SAT_LEVEL = 0.99          # 이 이상이면 포화 샘플
SAT_MAX_COUNT = 8         # 포화 샘플이 이보다 많으면 클리핑
SAT_MAX_RUN = 3           # 연속 포화가 이보다 길면 클리핑
TP_LIMIT_DB = -0.5        # 최종 믹스 True Peak(근사) 상한 (dBTP)
JUMP_LIMIT = 0.5          # 컷 경계 급단절: 인접 샘플 차이(풀스케일 비율)
BURST_RMS = 0.25          # 말미 버스트: 20ms 창 RMS
QUIET_RMS = 0.08


def read_mono(path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        sw, ch, sr = w.getsampwidth(), w.getnchannels(), w.getframerate()
        raw = w.readframes(w.getnframes())
    dt = {2: np.int16, 4: np.int32}[sw]
    x = np.frombuffer(raw, dtype=dt).astype(np.float64) / float(2 ** (8 * sw - 1))
    return (x.reshape(-1, ch).mean(1) if ch > 1 else x), sr


def true_peak_db(x: np.ndarray, sr: int, os: int = 4) -> float:
    """4배 오버샘플 근사 True Peak(dBTP)."""
    if len(x) == 0:
        return -120.0
    n = len(x)
    X = np.fft.rfft(x)
    Y = np.zeros(n * os // 2 + 1, dtype=complex)
    Y[: len(X)] = X
    y = np.fft.irfft(Y, n * os) * os
    return float(20 * np.log10(max(np.abs(y).max(), 1e-9)))


def saturation(x: np.ndarray) -> dict:
    m = np.abs(x) >= SAT_LEVEL
    run = mx = 0
    for v in m:
        run = run + 1 if v else 0
        mx = max(mx, run)
    return {"sat_count": int(m.sum()), "sat_max_run": int(mx)}


def tail_burst(x: np.ndarray, sr: int) -> float | None:
    """말미에 '조용한 구간 뒤 갑자기 큰 소리'가 붙었으면 버스트 시작 시각(초), 없으면 None."""
    win = max(1, int(sr * 0.02))
    n = len(x) // win
    if n < 12:
        return None
    r = np.sqrt((x[: n * win].reshape(n, win) ** 2).mean(1))
    sat = np.flatnonzero(np.abs(x[: n * win]) >= SAT_LEVEL)
    if len(sat) == 0 or sat[0] < len(x) - int(sr * 0.6):   # 포화가 말미 0.6초 안에서만 시작해야 함
        return None
    k = int(sat[0] // win)
    while k > 0 and r[k - 1] >= BURST_RMS * 0.5:   # 버스트 시작점까지 거슬러 올라감
        k -= 1
    if k < 8 or not (r[k - 8:k] < QUIET_RMS).all():
        return None
    return k * win / sr


def boundary_jumps(x: np.ndarray, sr: int, bounds: list[float]) -> list[dict]:
    """컷 경계(초)에서 인접 샘플 급단절(클릭) 검출."""
    out = []
    for t in bounds:
        i = int(t * sr)
        if 1 <= i < len(x) - 1:
            seg = x[max(0, i - 3): i + 3]
            j = float(np.abs(np.diff(seg)).max())
            if j >= JUMP_LIMIT:
                out.append({"t": round(t, 3), "jump": round(j, 3)})
    return out


def audit_wav(path, bounds: list[float] | None = None, check_true_peak: bool = False) -> dict:
    """wav 한 개 점검. issues 가 비어 있으면 통과."""
    x, sr = read_mono(path)
    sat = saturation(x)
    info = {"seconds": round(len(x) / sr, 2), "peak": round(float(np.abs(x).max()) if len(x) else 0, 4), **sat}
    issues = []
    if sat["sat_count"] > SAT_MAX_COUNT or sat["sat_max_run"] > SAT_MAX_RUN:
        issues.append(f"클리핑: 포화 샘플 {sat['sat_count']}개(연속 최대 {sat['sat_max_run']})")
    tb = tail_burst(x, sr)
    if tb is not None:
        info["tail_burst_at"] = round(tb, 3)
        issues.append(f"말미 노이즈 버스트 {tb:.2f}s 이후 (지직)")
    if check_true_peak:
        tp = true_peak_db(x, sr)
        info["true_peak_db"] = round(tp, 2)
        if tp > TP_LIMIT_DB:
            issues.append(f"True Peak {tp:.2f} dBTP > {TP_LIMIT_DB}")
    if bounds:
        js = boundary_jumps(x, sr, bounds)
        if js:
            info["jumps"] = js
            issues.append(f"컷 경계 급단절 {len(js)}곳")
    info["issues"] = issues
    return info


def audit_video(video, ffmpeg: str = "ffmpeg", bounds: list[float] | None = None) -> dict:
    """영상 오디오를 wav 로 뽑아 점검(True Peak 포함)."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "a.wav"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(video), "-vn",
                        "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(wav)], check=True)
        return audit_wav(wav, bounds, check_true_peak=True)


def trim_tail_burst(path, fade_ms: int = 30) -> float | None:
    """말미 버스트가 있으면 잘라내고 30ms 페이드아웃. 잘라낸 시작 시각(초) 반환."""
    x, sr = read_mono(path)
    tb = tail_burst(x, sr)
    if tb is None:
        return None
    y = x[: int(tb * sr)].copy()
    f = min(len(y), int(sr * fade_ms / 1000))
    if f:
        y[-f:] *= np.linspace(1, 0, f)
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return tb
