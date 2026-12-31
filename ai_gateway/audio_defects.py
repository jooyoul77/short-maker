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


FRAG_HOP = 0.005          # 말끝 조각 검출: 5ms 창
FRAG_THR = 0.010          # 이 RMS 이상이면 소리
FRAG_MERGE = 0.020        # 이보다 짧은 틈은 같은 소리
FRAG_MAX = 0.12           # 이보다 짧은 고립 소리 = 조각
FRAG_PEAK = 0.06          # 조각의 최대 RMS(말소리보다 작아야 함)
ZERO_LEVEL = 2e-4         # 디지털 무음 기준
ABRUPT_RMS = 0.012        # 디지털 무음 직전 5ms RMS 가 이 이상이면 페이드 없이 딱 끊긴 것
ZERO_MIN_SEC = 0.15       # 조각 뒤에 이만큼 무음 패딩이 이어지면 '딱 끊김'


def tail_fragments(x: np.ndarray, sr: int) -> list[dict]:
    """TTS 컷 말끝에 붙는 20~70ms 잡음 조각 검출(r4 의 32~34초·44~46초 끊김).
    '말 → 짧은 틈 → 작고 짧은 조각 → 디지털 무음 0.15초+' 패턴이면 조각 시작 시각을 돌려준다."""
    h = int(sr * FRAG_HOP)
    n = len(x) // h
    if n < 8:
        return []
    r = np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1))
    on = r >= FRAG_THR
    segs: list[list[int]] = []
    i = 0
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]:
                j += 1
            if segs and (i - segs[-1][1]) * FRAG_HOP < FRAG_MERGE:
                segs[-1][1] = j
            else:
                segs.append([i, j])
            i = j
        else:
            i += 1
    need = int(ZERO_MIN_SEC * sr)
    out = []
    for k in range(1, len(segs)):
        a, b = segs[k]
        if (b - a) * FRAG_HOP >= FRAG_MAX or r[a:b].max() >= FRAG_PEAK:
            continue
        if (a - segs[k - 1][1]) * FRAG_HOP < FRAG_MERGE:
            continue
        if (segs[k - 1][1] - segs[k - 1][0]) * FRAG_HOP < FRAG_MAX:   # 앞도 조각이면 말이 아님
            continue
        tail = x[b * h: b * h + need]
        if len(tail) == need and (np.abs(tail[int(0.01 * sr):]) < 10 * ZERO_LEVEL).all():
            out.append({"t": round(a * FRAG_HOP, 3), "dur": round((b - a) * FRAG_HOP, 3)})
    return out


CUTOFF_REL_DB = 20.0      # (rel 하한 = -(이 값+12)dB) 마지막 소리 프레임이 발화 상위 대비 이보다 크면서
CUTOFF_DROP_DB = 20.0     # 바로 다음 5ms 프레임에서 이만큼 급락하면 말끝 잘림
CUTOFF_MIN_SIL = 0.02     # 소리 판정 하한 RMS(≈-34dBFS 가 아니라 -94dB 근처 잔향은 무시)


def tail_cutoff(x: np.ndarray, sr: int) -> dict | None:
    """문장 끝 음절이 잘렸는지(tail energy) 검사. 마지막 소리 프레임(>-90dB)의 레벨이
    발화 상위(95퍼센타일) 대비 CUTOFF_REL_DB 이내면 어미가 줄어들지 못하고 끊긴 것(예: '내렸' 에서 끊김)."""
    h = int(sr * 0.005)
    n = len(x) // h
    if n < 40:
        return None
    r = np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1)) + 1e-9
    d = 20 * np.log10(r)
    act = np.where(d > -60.0)[0]
    if not len(act):
        return None
    last = int(act[-1])
    if last >= n - 2:          # 파일 끝까지 소리가 이어짐(뒤 무음 없음)은 다른 검사(abrupt_cuts)가 본다
        return None
    drop = float(d[last] - d[last + 1])
    rel = float(d[last] - np.percentile(d, 95))
    if drop >= CUTOFF_DROP_DB and rel > -CUTOFF_REL_DB - 12:
        return {"t": round((last + 1) * 0.005, 3), "level_db": round(float(d[last]), 1), "rel_db": round(rel, 1), "drop_db": round(drop, 1)}
    return None


def abrupt_cuts(x: np.ndarray, sr: int) -> list[dict]:
    """디지털 무음(0.15초+) 직전 소리가 아직 큰 채로 끊기는 곳(페이드 없는 절단) 검출."""
    need, h = int(ZERO_MIN_SEC * sr), int(sr * FRAG_HOP)
    z = np.abs(x) < ZERO_LEVEL
    out, i, n = [], 0, len(x)
    while i < n:
        if z[i]:
            j = i
            while j < n and z[j]:
                j += 1
            if j - i >= need and i >= h:
                lvl = float(np.sqrt((x[i - h:i] ** 2).mean()))
                if lvl >= ABRUPT_RMS:
                    out.append({"t": round(i / sr, 3), "level": round(lvl, 3)})
            i = j
        else:
            i += 1
    return out


# ── 컷 끝 고주파 스파이크(지칙) 게이트 + TTS 공용 말미 후처리 ─────────────────────────
TAIL_WIN = 0.4            # 컷 끝에서 이만큼을 검사
HF_CUT_HZ = 4000          # 고주파 기준
HF_FRAME = 0.01           # 10ms 프레임
HF_MIN_RMS = 0.08         # 고주파 RMS 절대 하한(이보다 작으면 스파이크 아님)
HF_RATIO = 4.0            # 직전 본문 고주파 p90 의 몇 배면 급등인가
TAIL_CLIP_N = 3           # 끝 0.4초에 |x|>=0.98 샘플이 이만큼이면 클리핑 스파이크
TAIL_FADE_MS = 150        # TTS 공용 후처리 페이드아웃
TAIL_PAD_SEC = 0.2        # TTS 공용 후처리 끝 무음 패딩


def _hf_rms_frames(x: np.ndarray, sr: int) -> np.ndarray:
    """4kHz 이상 성분만 남긴 신호의 10ms 프레임 RMS."""
    if len(x) == 0:
        return np.zeros(0)
    X = np.fft.rfft(x)
    X[np.fft.rfftfreq(len(x), 1 / sr) < HF_CUT_HZ] = 0
    h = np.fft.irfft(X, len(x))
    f = max(1, int(sr * HF_FRAME))
    n = len(h) // f
    return np.sqrt((h[: n * f].reshape(n, f) ** 2).mean(1)) if n else np.zeros(0)


def tail_hf_spike(x: np.ndarray, sr: int, end: float | None = None) -> dict | None:
    """컷 끝(end 초, 기본 파일 끝) 직전 0.4초의 고주파(>4kHz) 급등·클리핑 검출.
    급등 시작 시각(초)과 사유를 돌려준다. 없으면 None. 직전 1.6초 본문의 고주파 p90 과 비교한다."""
    e = len(x) if end is None else min(len(x), int(end * sr))
    a = e - int(TAIL_WIN * sr)
    if a < 0 or e - a < int(sr * 0.1):
        return None
    tail = x[a:e]
    clip = int((np.abs(tail) >= 0.98).sum())
    b0 = max(0, a - int(1.6 * sr))
    body, f = x[b0:a], max(1, int(sr * HF_FRAME))
    hb = _hf_rms_frames(body, sr)
    rb = np.sqrt((body[: len(hb) * f].reshape(len(hb), f) ** 2).mean(1)) if len(hb) else np.zeros(0)
    act = hb[rb > 0.01] if len(hb) else hb
    ref = float(np.percentile(act, 90)) if len(act) else 0.0
    thr = max(HF_MIN_RMS, HF_RATIO * ref)
    ht = _hf_rms_frames(tail, sr)
    hot = np.flatnonzero(ht > thr)
    if len(hot) == 0 and clip < TAIL_CLIP_N:
        return None
    if len(hot):
        k = int(hot[0])
        while k > 0 and ht[k - 1] > thr * 0.4:     # 급등이 시작된 프레임까지 거슬러 올라감
            k -= 1
        t0 = (a + k * f) / sr
        why = f"고주파 급등 {float(ht.max()):.3f} (본문 p90 {ref:.3f} 의 {ht.max() / max(ref, 1e-4):.1f}배)"
    else:
        t0 = (a + int(np.flatnonzero(np.abs(tail) >= 0.98)[0])) / sr
        why = ""
    if clip >= TAIL_CLIP_N:
        why = (why + " " if why else "") + f"클리핑 샘플 {clip}개"
    return {"t": round(t0, 3), "why": why, "hf_max": round(float(ht.max()) if len(ht) else 0, 4), "ref": round(ref, 4)}


def tail_spike_issues(x: np.ndarray, sr: int, ends: list[float] | None = None) -> list[dict]:
    """각 컷 끝(ends, 초; 기본 파일 끝)마다 tail_hf_spike 검사."""
    out = []
    for e in (ends or [len(x) / sr]):
        r = tail_hf_spike(x, sr, e)
        if r:
            out.append({"end": round(e, 3), **r})
    return out


def finalize_tts_array(x: np.ndarray, sr: int, fade_ms: int = TAIL_FADE_MS, pad_s: float = TAIL_PAD_SEC,
                       trim_noise: bool = True) -> np.ndarray:
    """TTS 컷 공용 말미 후처리: 끝 고주파 노이즈 버스트 제거 → 끝 무음 정리 → fade_ms 페이드아웃 → pad_s 무음 패딩."""
    y = np.asarray(x, dtype=np.float64).copy()
    if len(y) == 0:
        return y
    def _strip(a):                                          # 끝 -50dB 이하 무음 제거
        nz = np.flatnonzero(np.abs(a) > 10 ** (-50 / 20))
        return a[: nz[-1] + 1] if len(nz) else a[:0]
    y = _strip(y)
    if trim_noise:
        sp = tail_hf_spike(y, sr)
        if sp is not None:
            y = _strip(y[: int(sp["t"] * sr)])
    f = min(len(y), int(sr * fade_ms / 1000))
    if f:
        y[-f:] *= np.linspace(1.0, 0.0, f)
    return np.concatenate([y, np.zeros(int(sr * pad_s))])


def finalize_wav(path, out=None, **kw) -> dict:
    """wav 파일에 finalize_tts_array 적용(기본 제자리). 바뀐 길이 정보를 돌려준다."""
    x, sr = read_mono(path)
    y = finalize_tts_array(x, sr, **kw)
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(out or path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return {"before_sec": round(len(x) / sr, 3), "after_sec": round(len(y) / sr, 3)}


def audit_wav(path, bounds: list[float] | None = None, check_true_peak: bool = False,
              cut_ends: list[float] | None = None) -> dict:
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
    fr = tail_fragments(x, sr)
    if fr:
        info["tail_fragments"] = fr
        issues.append("말끝 잡음 조각 후 딱 끊김 " + ", ".join(f"{f['t']:.1f}s" for f in fr[:6]))
    ab = abrupt_cuts(x, sr)
    if ab:
        info["abrupt_cuts"] = ab
        issues.append("페이드 없이 딱 끊김 " + ", ".join(f"{a['t']:.1f}s" for a in ab[:6]))
    tc = tail_cutoff(x, sr)
    if tc:
        info["tail_cutoff"] = tc
        issues.append(f"말끝 음절 잘림 의심 {tc['t']:.2f}s (끝 레벨 상위 대비 {tc['rel_db']}dB, 급락 {tc['drop_db']}dB)")
    sp = tail_spike_issues(x, sr, cut_ends)
    if sp:
        info["tail_spikes"] = sp
        issues.append("컷 끝 고주파 스파이크(지칙) " + ", ".join(f"{q['end']:.1f}s→{q['t']:.2f}s" for q in sp[:6]))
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


def trim_tail_fragment(path, fade_ms: int = 30) -> float | None:
    """컷 wav 맨 끝에 붙은 20~70ms 고립 잡음 조각(말 → 짧은 틈 → 작은 조각)을 잘라내고 fade_ms 페이드아웃.
    잘랐으면 조각 시작 시각(초), 없으면 None(파일 불변). tail_fragments 게이트가 잡는 말끝 잡음의 원인 제거용."""
    x, sr = read_mono(path)
    h = int(sr * FRAG_HOP)
    n = len(x) // h
    if n < 8:
        return None
    r = np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1))
    on = np.flatnonzero(r >= FRAG_THR)
    if len(on) == 0:
        return None
    b = int(on[-1]) + 1
    a = b
    while True:                                   # 20ms 미만 틈은 같은 소리로 합쳐 조각 시작점을 찾는다
        while a > 0 and r[a - 1] >= FRAG_THR:
            a -= 1
        gap = a - 1
        while gap >= 0 and r[gap] < FRAG_THR:
            gap -= 1
        if gap >= 0 and (a - 1 - gap) * FRAG_HOP < FRAG_MERGE:
            a = gap + 1
            continue
        break
    if gap < 0:
        return None
    if (b - a) * FRAG_HOP >= FRAG_MAX or r[a:b].max() >= FRAG_PEAK:
        return None
    y = x[: (gap + 1) * h].copy()
    f = min(len(y), int(sr * fade_ms / 1000))
    y[-f:] *= np.linspace(1.0, 0.0, f)
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return round(a * FRAG_HOP, 3)


def trim_tail_tick(path, fade_ms: int = 25, tail_ms: int = 120, last_word_end: float | None = None) -> dict:
    """말끝 고립 틱만 안전하게 제거. trim_tail_fragment 는 끝 음절('낮습니다')까지 자를 위험이 있었다(#8022086842).
    조각이 잡음(스펙트럼 평탄 + 피치 없음)이고 40ms 이하일 때만 무음 처리한다. 유성음(피치 있음)·40ms 초과면 손대지 않는다.
    last_word_end(STT 마지막 단어 끝, 초)를 주면 조각이 그 단어 밖(≥30ms 뒤)일 때만 무음 처리한다(음성 판정은 STT 기준).
    마지막 발화 뒤 tail_ms 여유 + fade_ms 페이드를 유지한다(음절 손실 금지).
    반환 {"action": "none|muted|kept_voiced", "t": 조각시작초, "dur_ms": 조각길이, ...}."""
    x, sr = read_mono(path)
    h = int(sr * FRAG_HOP)
    n = len(x) // h
    if n < 8:
        return {"action": "none"}
    r = np.sqrt((x[: n * h].reshape(n, h) ** 2).mean(1))
    on = np.flatnonzero(r >= FRAG_THR)
    if len(on) == 0:
        return {"action": "none"}
    b = int(on[-1]) + 1
    a = b
    while True:
        while a > 0 and r[a - 1] >= FRAG_THR:
            a -= 1
        gap = a - 1
        while gap >= 0 and r[gap] < FRAG_THR:
            gap -= 1
        if gap >= 0 and (a - 1 - gap) * FRAG_HOP < FRAG_MERGE:
            a = gap + 1
            continue
        break
    if gap < 0 or (b - a) * FRAG_HOP >= FRAG_MAX or r[a:b].max() >= FRAG_PEAK:
        return {"action": "none"}
    info = {"t": round(a * FRAG_HOP, 3), "dur_ms": round((b - a) * FRAG_HOP * 1000)}
    seg = x[a * h: b * h]
    s = seg * np.hanning(max(len(seg), 2))
    S = np.abs(np.fft.rfft(s, 2048)) + 1e-12
    flat = float(np.exp(np.log(S).mean()) / S.mean())
    ac = np.correlate(s, s, "full")[len(s) - 1:]
    lo, hi = int(sr / 400), int(sr / 70)
    pk = float(ac[lo:hi].max() / (ac[0] + 1e-12)) if hi < len(ac) else 1.0
    info.update(flat=round(flat, 3), pitch=round(pk, 2))
    if last_word_end is not None:
        voiced = info["t"] - last_word_end < 0.03
        info["word_end"] = round(last_word_end, 3)
    else:
        voiced = info["dur_ms"] > 40 or pk >= 0.5 or flat < 0.18
    if voiced:
        return {"action": "kept_voiced", **info}
    e = (gap + 1) * h
    y = x.copy()
    y[e:] = 0.0
    f = min(int(sr * fade_ms / 1000), e)
    y[e - f:e] *= np.linspace(1.0, 0.0, f)
    y = y[: min(len(y), e + int(sr * tail_ms / 1000))]
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm)
    return {"action": "muted", **info}
