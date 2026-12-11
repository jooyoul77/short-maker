"""앵커 톤 보이스 프리셋 A/B 샘플 랩 (작업 지시서 #198 D, 참고 톤 분석 #204). LLM·네트워크 없음, 합성은 --run 일 때만.

  python -m studio.tools.anchor_voice_lab [--presets all|이름,이름] [--work 폴더] [--run|--dry-run|--selftest]
  python -m studio.tools.anchor_voice_lab --analyze-audio [URL]     # 참고 클립 톤 수치만 → docs/reviews/anchor_ref_tone.json
  python -m studio.tools.anchor_voice_lab --news-samples [--upload] # 2문장 10초 샘플 3종
  python -m studio.tools.anchor_voice_lab --analyze-file WAV        # #205 로컬 파일 톤 수치 → docs/reviews/seoyeon_ref_tone.json

비교용이다. 운영 파이프라인의 instruct·속도는 바꾸지 않는다. 참고 오디오는 분석 후 바로 지운다(음성 복제 없음).
"""
from __future__ import annotations

import argparse
import array
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from stats_longform.common import ECON_TTS_SPEED, tts_text  # noqa: E402
from stats_longform.longform_render import VOICE_INSTRUCT  # noqa: E402

SCHEMA = "anchor_voice_lab_v1"
DEFAULT_WORK = ROOT / "work" / "anchor_voice_lab"
CPS = 6.5
RATE_HZ = 48000
SILENCE_DB, FRAME_SEC, MIN_PAUSE_SEC = -45.0, 0.008, 0.12

# ---- #204 참고 앵커 톤 분석: 수치만 저장한다. 오디오·복제 음성은 남기지 않는다.
REF_URL = "https://youtu.be/vDQw8V4QwHk"     # JTBC 주말 뉴스룸 한민용 앵커 (2026-12-11 주열님 제공 클립)
REF_TONE_PATH = ROOT / "docs" / "reviews" / "anchor_ref_tone.json"
ANALYZE_SEC, ANALYZE_SR = 60, 16000
F0_MIN_HZ, F0_MAX_HZ = 70.0, 350.0
F0_WIN_SEC, F0_HOP_SEC = 0.040, 0.010
VOICING, QUIET_RATIO, GAP_MERGE_SEC = 0.30, 0.06, 0.12
PAUSE_MIN_SEC, SENT_PAUSE_SEC, END_SPAN_SEC = 0.15, 0.25, 0.40
REF_FALLBACK = {"pause_ms": 300.0, "syllables_per_min": 330.0, "f0_median_hz": 150.0, "end_f0_drop_hz": 12.0}
NEWS_SAMPLE_LINES = (
    "밤사이 뉴욕 증시는 기술주 강세에 힘입어 상승 마감했습니다.",
    "원·달러 환율은 1,300원대 중반에서 좁은 폭으로 움직였습니다.",
)
SAMPLE_NAMES = {"ref_anchor_calm": "anchor_sample_1_calm",
                "ref_anchor": "anchor_sample_2_ref",
                "ref_anchor_crisp": "anchor_sample_3_crisp"}

PRESETS = {
    "anchor_default": {"label": "현재 운영값(기준선)", "instruct": VOICE_INSTRUCT,
                       "gap": 0.28, "rate": ECON_TTS_SPEED, "lead": 0.2, "tail": 0.4},
    "anchor_news_calm": {"label": "차분한 뉴스 앵커",
                         "instruct": "저녁 뉴스 앵커처럼 차분하고 낮은 톤으로, 문장 끝을 단정하게 내려서",
                         "gap": 0.32, "rate": 1.08, "lead": 0.2, "tail": 0.4},
    "anchor_news_firm": {"label": "단호한 뉴스 앵커",
                         "instruct": "속보를 전하는 뉴스 앵커처럼 또렷하고 단호하게, 핵심 숫자에 힘을 주어",
                         "gap": 0.20, "rate": 1.15, "lead": 0.15, "tail": 0.35},
    "anchor_explain": {"label": "해설하는 앵커",
                       "instruct": "뉴스 해설 앵커처럼 신뢰감 있게, 시청자에게 설명하듯 자연스럽게",
                       "gap": 0.26, "rate": 1.12, "lead": 0.2, "tail": 0.4},
}
SAMPLE_LINES = (
    "밤사이 미국 증시는 기술주 중심으로 올랐습니다.",
    "기준금리는 연 3.75퍼센트로 유지됐습니다.",
    "다음 편에서는 미 셧다운 시한을 짚어 보겠습니다.",
)


def _num(v, default: float) -> float:
    """0·None 도 기본값으로 (or 는 0.0 을 놓친다)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return float(default)
    return f if f else float(default)


def load_ref_tone(path=None) -> dict:
    """참고 클립 실측 수치(없으면 기본값). JSON 이 곧 프리셋의 단일 출처다."""
    try:
        d = json.loads(Path(path or REF_TONE_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    t = {"pause_ms": _num((d.get("pause") or {}).get("sentence_end_mean_ms"), REF_FALLBACK["pause_ms"]),
         "syllables_per_min": _num((d.get("rate") or {}).get("syllables_per_min_est"), REF_FALLBACK["syllables_per_min"]),
         "f0_median_hz": _num((d.get("f0_hz") or {}).get("median"), REF_FALLBACK["f0_median_hz"]),
         "end_f0_drop_hz": _num((d.get("sentence_end") or {}).get("f0_drop_hz_median"), REF_FALLBACK["end_f0_drop_hz"]),
         "source": "anchor_ref_tone.json" if d else "fallback"}
    return t


def ref_presets(tone: dict | None = None) -> dict:
    """#204: 실측 수치 → ref_anchor 3종. 쉼은 실측, 속도는 운영 기본(1.17배)보다 느린 앵커라 가속 없이 둔다."""
    t = tone or load_ref_tone()
    src = str(t.get("source", "fallback"))
    gap = round(min(0.34, max(0.20, t["pause_ms"] / 1000.0)), 2)
    base = 1.03 if t["syllables_per_min"] >= 380 else 1.00     # 380음절/분 이상일 때만 살짝 올린다
    head = "참고 앵커 실측" if src != "fallback" else "기본값(분석 전)"
    label = (f"{head}(중앙 {t['f0_median_hz']:.0f}Hz·쉼 {t['pause_ms']:.0f}ms"
             f"·{t['syllables_per_min']:.0f}음절/분)")
    tail = "문장 끝을 단정하게 내리고" if t["end_f0_drop_hz"] >= 8 else "문장 끝을 가볍게 두고"
    return {
        "ref_anchor": {"label": label, "from": src,
                       "instruct": f"주말 뉴스 앵커처럼 낮고 안정된 톤으로, {tail} 숫자는 또박또박",
                       "gap": gap, "rate": base, "lead": 0.2, "tail": 0.4},
        "ref_anchor_calm": {"label": label + " · 더 차분", "from": src,
                            "instruct": f"같은 앵커 톤에서 한 단계 더 차분하고 낮게, 호흡을 길게 두고 {tail}",
                            "gap": min(0.34, round(gap + 0.03, 2)), "rate": 0.97, "lead": 0.2, "tail": 0.4},
        "ref_anchor_crisp": {"label": label + " · 더 또렷", "from": src,
                             "instruct": f"같은 앵커 톤에서 조금 더 또렷하고 힘 있게, 자음을 분명히 살려 {tail}",
                             "gap": max(0.18, round(gap - 0.03, 2)), "rate": 1.05, "lead": 0.2, "tail": 0.4},
    }

# ---- #205 서연 톤: 수치만 쓴다. 서연 모델(CC BY-NC)·오디오는 쓰지도 남기지도 않는다.
SEOYEON_TONE_PATH = ROOT / "docs" / "reviews" / "seoyeon_ref_tone.json"
SEOYEON_REF_URL = "https://kyudan1.github.io/Korean-Qwen3-TTS/audio/voices/seoyeon.wav"
SEOYEON_REF_TEXT = "경제 소식입니다. 오늘 오전 국내 주요 지수는 안정적인 흐름으로 거래를 시작했습니다."
SEOYEON_FALLBACK = {"pause_ms": 300.0, "syllables_per_min": 300.0, "f0_median_hz": 200.0, "end_f0_drop_hz": 12.0}
SEOYEON_GAP_MIN, SEOYEON_GAP_MAX, SEOYEON_TARGET_SYL = 0.20, 0.34, 325.0


def load_seoyeon_tone(path=None) -> dict:
    """서연 샘플 실측 수치(없거나 깨지면 기본값)."""
    try:
        d = json.loads(Path(path or SEOYEON_TONE_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = {}
    if not isinstance(d, dict):
        d = {}
    keys = {"pause_ms": ("pause", "sentence_end_mean_ms"), "syllables_per_min": ("rate", "syllables_per_min_est"),
            "f0_median_hz": ("f0_hz", "median"), "end_f0_drop_hz": ("sentence_end", "f0_drop_hz_median")}
    t = {k: _num((d.get(a) or {}).get(b), SEOYEON_FALLBACK[k]) for k, (a, b) in keys.items()}
    t["source"] = "seoyeon_ref_tone.json" if d else "fallback"
    return t


def seoyeon_presets(tone: dict | None = None) -> dict:
    """#205: seoyeon_style 1종. pitch_hz 는 기록용이며 합성에 적용되지 않는다(톤은 instruct 로만 전달)."""
    t = tone or load_seoyeon_tone()
    src = str(t.get("source", "fallback"))
    raw_gap = t["pause_ms"] / 1000.0
    gap = round(min(SEOYEON_GAP_MAX, max(SEOYEON_GAP_MIN, raw_gap)), 2)
    rate = round(min(1.20, max(1.00, SEOYEON_TARGET_SYL / t["syllables_per_min"])), 2)
    if src == "fallback":
        label = "서연 톤 기본값(분석 전)"
    else:
        label = (f"서연 톤 실측(중앙 {t['f0_median_hz']:.0f}Hz·쉼 {t['pause_ms']:.0f}ms"
                 f"·{t['syllables_per_min']:.0f}음절/분)")
        if raw_gap > SEOYEON_GAP_MAX:
            label += f" · 쉼 상한 {SEOYEON_GAP_MAX}초 적용"
    end = "문장 끝을 단정하게 내리고" if t["end_f0_drop_hz"] >= 8 else "문장 끝을 가볍게 두고"
    return {"seoyeon_style": {"label": label, "from": src,
                              "instruct": f"경제 뉴스 여성 앵커처럼 낮고 안정된 톤으로, {end}, 숫자는 또박또박 천천히",
                              "gap": gap, "rate": rate, "lead": 0.2, "tail": 0.4,
                              "pitch_hz": t["f0_median_hz"]}}


PRESETS = {**PRESETS, **ref_presets(), **seoyeon_presets()}     # 기준선 4종 → ref 3종 → 서연(순서 보존)


# ---------------------------------------------------------------- #204 참고 오디오 분석
def _read_16k(wav) -> np.ndarray:
    with wave.open(str(wav)) as r:
        if r.getsampwidth() != 2:
            raise ValueError("16bit PCM wav 만 잽니다")
        sr, ch = r.getframerate(), r.getnchannels()
        pcm = np.frombuffer(r.readframes(r.getnframes()), dtype="<i2")
    if ch > 1:
        pcm = pcm[::ch]
    if sr != ANALYZE_SR:
        raise ValueError(f"16kHz wav 가 아닙니다: {sr}")
    return pcm.astype(np.float32) / 32768.0


def _f0_rms(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """40ms 창·10ms 홉 자기상관(FFT) → 프레임별 F0(없으면 NaN)와 RMS. 60초에 0.2초 안팎."""
    win, hop = int(ANALYZE_SR * F0_WIN_SEC), int(ANALYZE_SR * F0_HOP_SEC)
    lo, hi = int(ANALYZE_SR / F0_MAX_HZ), int(ANALYZE_SR / F0_MIN_HZ)
    n = 1 + max(0, (len(x) - win) // hop)
    f0 = np.full(n, np.nan, dtype=np.float32)
    rms = np.zeros(n, dtype=np.float32)
    w = np.hanning(win).astype(np.float32)
    for i in range(n):
        fr = x[i * hop:i * hop + win]
        rms[i] = float(np.sqrt(np.mean(fr * fr)))
        fr = (fr - fr.mean()) * w
        ac = np.fft.irfft(np.abs(np.fft.rfft(fr, 2 * win)) ** 2)[:win]
        if ac[0] <= 0:
            continue
        k = int(np.argmax(ac[lo:hi + 1])) + lo
        if 2 * k <= hi and ac[2 * k] >= 0.90 * ac[k]:      # 반옥타브 아래로 튄 프레임 보정
            k *= 2
        if ac[k] >= VOICING * ac[0]:
            f0[i] = ANALYZE_SR / k
    out = f0.copy()                                        # 옥타브 점프 outlier 제거(중앙값 5프레임)
    for i in range(n):
        seg = f0[max(0, i - 2):i + 3]
        seg = seg[~np.isnan(seg)]
        if seg.size:
            out[i] = float(np.median(seg))
    return out, rms


def _segments(rms: np.ndarray, hop_sec: float) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """RMS 문턱으로 발화 구간과 그 사이 쉼(프레임)을 낸다. 120ms 이하 끊김은 한 구간으로 본다."""
    thr = QUIET_RATIO * float(np.percentile(rms, 95))
    idx = np.flatnonzero(rms > thr)
    segs: list[list[int]] = []
    if idx.size:
        start = prev = int(idx[0])
        for i in idx[1:]:
            if (int(i) - prev) * hop_sec > GAP_MERGE_SEC:
                segs.append([start, prev])
                start = int(i)
            prev = int(i)
        segs.append([start, prev])
    pauses = [(segs[j][1], segs[j + 1][0]) for j in range(len(segs) - 1)]
    return [(s, e) for s, e in segs], pauses


def _syllable_peaks(env: np.ndarray, hop_sec: float, min_gap_sec: float = 0.11) -> list[int]:
    """RMS 포락선의 지역 최대 → 음절 핵 추정(추정치다. STT 없이 0원으로 잰다)."""
    k = 5
    sm = np.convolve(env, np.ones(k) / k, mode="same")
    if sm.max() <= 0:
        return []
    thr = 0.10 * float(sm.max())
    peaks: list[int] = []
    for i in range(6, len(sm) - 7):
        if sm[i] < thr or sm[i] < sm[i - 6:i + 7].max():
            continue
        if peaks and (i - peaks[-1]) * hop_sec < min_gap_sec:
            if sm[i] > sm[peaks[-1]]:
                peaks[-1] = i
            continue
        peaks.append(i)
    return peaks


def _end_drops(f0: np.ndarray, rms: np.ndarray, end_frames: list[int], hop_sec: float):
    """문장 끝 0.4초 구간의 앞 절반 → 뒤 절반 피치(Hz)·에너지(dB) 하강 폭."""
    hz, db = [], []
    span = int(END_SPAN_SEC / hop_sec)
    for end in end_frames:
        s = max(0, end - span)
        f = f0[s:end + 1]
        f = f[~np.isnan(f)]
        r = rms[s:end + 1]
        if f.size >= 6:
            half = max(2, len(f) // 2)
            hz.append(float(f[:half].mean() - f[-half:].mean()))
        if r.size >= 6:
            half = max(2, len(r) // 2)
            db.append(float(20 * math.log10(max(float(r[:half].mean()), 1e-6) / max(float(r[-half:].mean()), 1e-6))))
    return hz, db


def measure_ref_style(wav) -> dict:
    """참고 클립 60초 → 피치·속도·쉼·문장 끝 하강. 값이 없으면 None(지어내지 않는다)."""
    x = _read_16k(wav)
    hop_sec = F0_HOP_SEC
    total = len(x) / ANALYZE_SR
    f0, rms = _f0_rms(x)
    v = f0[~np.isnan(f0)]
    segs, pauses = _segments(rms, hop_sec)
    speech_sec = sum((e - s + 1) * hop_sec for s, e in segs)
    dur = lambda p: (p[1] - p[0]) * hop_sec  # noqa: E731
    sent = [p for p in pauses if dur(p) >= SENT_PAUSE_SEC]
    rule = f"pause>={int(SENT_PAUSE_SEC * 1000)}ms"
    if not sent and pauses:                                # 쉼이 짧은 앵커면 가장 긴 5개를 문장 끝으로 본다
        sent, rule = sorted(pauses, key=dur, reverse=True)[:5], "top5 longest"
    peaks = _syllable_peaks(rms, hop_sec)
    hz, db = _end_drops(f0, rms, [p[0] for p in sent], hop_sec)
    dbfs = 20 * np.log10(np.maximum(rms.astype(np.float64), 1e-8))
    quiet = dbfs[dbfs < SILENCE_DB]
    quiet_db = float(np.median(quiet)) if quiet.size else None
    p90 = float(np.percentile(dbfs, 90))
    peak = float(np.abs(x).max()) if x.size else 0.0
    return {
        "seconds": round(total, 2),
        "f0_hz": {"median": round(float(np.median(v)), 1) if v.size else None,
                  "p05": round(float(np.percentile(v, 5)), 1) if v.size else None,
                  "p95": round(float(np.percentile(v, 95)), 1) if v.size else None,
                  "range": round(float(np.percentile(v, 95) - np.percentile(v, 5)), 1) if v.size else None,
                  "voiced_ratio": round(float(v.size / max(1, f0.size)), 3)},
        "rate": {"syllables_per_min_est": round(len(peaks) / speech_sec * 60, 1) if speech_sec > 0 else None,
                 "speech_sec": round(speech_sec, 2),
                 "speech_ratio": round(speech_sec / total, 3) if total else None},
        "pause": {"sentence_end_count": len(sent), "rule": rule,
                  "sentence_end_mean_ms": round(float(np.mean([dur(p) * 1000 for p in sent])), 1) if sent else None,
                  "all_pause_mean_ms": round(float(np.mean([dur(p) * 1000 for p in pauses])), 1) if pauses else None},
        "sentence_end": {"f0_drop_hz_median": round(float(np.median(hz)), 1) if hz else None,
                         "rms_drop_db_median": round(float(np.median(db)), 1) if db else None},
        "noise": {"quiet_dbfs": round(quiet_db, 1) if quiet_db is not None else None,
                  "speech_p90_dbfs": round(p90, 1),
                  "snr_db_est": round(p90 - quiet_db, 1) if quiet_db is not None else None,
                  "peak_dbfs": round(20 * math.log10(peak), 2) if peak > 0 else None,
                  "clipped": int(np.count_nonzero(np.abs(x) >= 0.999))},
    }


def measure_number_gap(wav, text: str) -> dict:
    """숫자 토큰 직전 쉼. STT 정렬이 없어 글자 위치 비율로 시각을 추정한다. 숫자가 없으면 측정 불가."""
    text = str(text or "")
    found = [m.start() for m in re.finditer(r"\d[\d,.]*", text)]
    if not found:
        return {"measurable": False, "reason": "샘플 문장에 숫자 없음"}
    _, rms = _f0_rms(_read_16k(wav))
    segs, pauses = _segments(rms, F0_HOP_SEC)
    total = sum(e - s + 1 for s, e in segs)
    if not total:
        return {"measurable": False, "reason": "발화 구간 없음"}
    chars = len(re.sub(r"\s", "", text))
    values = []
    for pos in found:
        target = total * len(re.sub(r"\s", "", text[:pos])) / chars    # 발화 프레임 기준 위치
        spoken, near = 0, []
        for j, (s, e) in enumerate(segs[:-1]):
            spoken += e - s + 1
            near.append((abs(spoken - target), j))
        dist, j = min(near) if near else (None, None)
        hit = dist is not None and dist * F0_HOP_SEC <= 0.5
        values.append(round((pauses[j][1] - pauses[j][0]) * F0_HOP_SEC * 1000, 1) if hit else 0.0)
    return {"measurable": True, "n": len(values), "mean_ms": round(float(np.mean(values)), 1),
            "values_ms": values, "method": "글자 위치 비율 추정(±0.5초)"}


def fetch_ref_audio(url: str = REF_URL, seconds: int = ANALYZE_SEC, offset: float = 0.0) -> tuple[Path, Path]:
    """참고 클립 offset 초부터 seconds 초만 모노 16kHz wav 임시 추출. 받은 원본 오디오는 바로 지운다."""
    d = Path(tempfile.mkdtemp(prefix="anchor_ref_"))
    src = d / "src.%(ext)s"
    opts = {"outtmpl": str(src), "format": "bestaudio/best", "quiet": True, "no_warnings": True,
            "noprogress": True, "noplaylist": True, "retries": 2}
    err = None
    try:
        import yt_dlp  # type: ignore
        with yt_dlp.YoutubeDL(opts) as y:
            y.extract_info(url, download=True)
    except ImportError:
        r = subprocess.run(["yt-dlp", "-f", "bestaudio/best", "-o", str(src), "-q", url],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        err = None if r.returncode == 0 else (r.stderr or r.stdout or "")[-300:]
    except Exception as e:  # noqa: BLE001 — 봇 확인·지역 제한 등
        err = f"{type(e).__name__}: {str(e)[:300]}"
    got = [p for p in d.glob("src.*") if p.suffix.lower() not in (".part", ".json", ".ytdl")]
    if not got:
        shutil.rmtree(d, ignore_errors=True)
        raise RuntimeError(f"yt-dlp 실패: {err or '오디오 없음'}")
    wav = d / "ref_16k.wav"
    try:
        r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{offset:.2f}",
                            "-t", str(seconds), "-i", str(got[0]),
                            "-vn", "-ac", "1", "-ar", str(ANALYZE_SR), "-sample_fmt", "s16", str(wav)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    finally:
        for p in got:                                      # 원본 오디오 즉시 삭제(저장 금지)
            p.unlink(missing_ok=True)
    if r.returncode != 0 or not wav.is_file():
        shutil.rmtree(d, ignore_errors=True)
        raise RuntimeError(f"ffmpeg 실패: {(r.stderr or '')[-200:]}")
    return wav, d


def analyze(url: str = REF_URL, out_json=None, keep: bool = False, offset: float = 0.0) -> dict:
    """참고 클립 → 수치 JSON. 임시 오디오는 남기지 않는다(keep=True 는 디버그 전용)."""
    wav, tmp = fetch_ref_audio(url, offset=offset)
    try:
        st = measure_ref_style(wav)
    finally:
        if not keep:
            wav.unlink(missing_ok=True)
            shutil.rmtree(tmp, ignore_errors=True)
    tone = {"pause_ms": _num(st["pause"]["sentence_end_mean_ms"], REF_FALLBACK["pause_ms"]),
            "syllables_per_min": _num(st["rate"]["syllables_per_min_est"], REF_FALLBACK["syllables_per_min"]),
            "f0_median_hz": _num(st["f0_hz"]["median"], REF_FALLBACK["f0_median_hz"]),
            "end_f0_drop_hz": _num(st["sentence_end"]["f0_drop_hz_median"], REF_FALLBACK["end_f0_drop_hz"]),
            "source": "anchor_ref_tone.json"}
    rep = {"schema": "anchor_ref_tone_v1",
           "source": {"url": url, "clip_sec": ANALYZE_SEC, "from_sec": offset, "sample_rate": ANALYZE_SR,
                      "analyzed_at": datetime.now().isoformat(timespec="seconds"),
                      "note": "수치만 저장한다. 참고 오디오·복제 음성은 저장하지 않는다."},
           **st,
           "presets": {k: {"gap": v["gap"], "rate": v["rate"]} for k, v in ref_presets(tone).items()}}
    p = Path(out_json or REF_TONE_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def _probe_audio(path: Path) -> dict:
    """원본 파일의 표본율·채널 수(ffprobe)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=sample_rate,channels", "-of", "json", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe 실패: {(r.stderr or '')[-300:]}")
    st = json.loads(r.stdout)["streams"][0]
    return {"sample_rate": int(st["sample_rate"]), "channels": int(st["channels"])}


def analyze_file(src, out_json=None, keep: bool = False, text: str = SEOYEON_REF_TEXT) -> dict:
    """#205: 로컬 오디오 → 수치 JSON. 변환본은 남기지 않는다(keep=True 는 디버그 전용). 원본 삭제는 호출자 몫."""
    src = Path(src)
    if not src.is_file():
        raise FileNotFoundError(f"입력 파일 없음: {src}")
    info = _probe_audio(src)
    tmp = Path(tempfile.mkdtemp(prefix="seoyeon_ref_"))
    wav = tmp / "ref_16k.wav"
    try:
        r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1",
                            "-ar", str(ANALYZE_SR), "-sample_fmt", "s16", str(wav)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        if r.returncode != 0 or not wav.is_file():
            raise RuntimeError(f"ffmpeg 실패: {(r.stderr or '')[-300:]}")
        st = measure_ref_style(wav)
        number_gap = measure_number_gap(wav, text)
    finally:
        if not keep:
            shutil.rmtree(tmp, ignore_errors=True)
    rep = {"schema": "seoyeon_ref_tone_v1",
           "source": {"url": SEOYEON_REF_URL, "file_name": src.name, "bytes": src.stat().st_size,
                      "orig_sample_rate": info["sample_rate"], "orig_channels": info["channels"],
                      "seconds": st["seconds"], "analyzed_at": datetime.now().isoformat(timespec="seconds"),
                      "note": "수치만 저장한다. 참고 오디오·복제 음성은 저장하지 않는다."},
           **st, "number_gap": number_gap}
    p = Path(out_json or SEOYEON_TONE_PATH)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    preset = seoyeon_presets(load_seoyeon_tone(p))["seoyeon_style"]      # 저장한 수치로 계산(단일 출처)
    rep["preset"] = {k: v for k, v in preset.items() if k != "from"}
    p.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


# ---------------------------------------------------------------- 합성·조립·측정
def _spoken_chars(lines=None) -> int:
    return sum(len(re.sub(r"\s", "", tts_text(s))) for s in (lines or SAMPLE_LINES))


def expected_sec(preset: str) -> float:
    p = PRESETS[preset]
    return round(_spoken_chars() / CPS / p["rate"] + p["lead"] + p["tail"] + p["gap"] * (len(SAMPLE_LINES) - 1), 1)


def sample_jobs(preset: str, out_dir, lines=None) -> dict:
    """배치 워커용 jobs JSON 을 쓰고 {"path", "jobs"} 를 돌려준다. lines 로 대본을 바꿀 수 있다."""
    p = PRESETS[preset]
    texts = list(lines or SAMPLE_LINES)
    d = Path(out_dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    jobs = {"speaker": "Sohee", "language": "Korean", "instruct": p["instruct"],
            "items": [{"text": tts_text(s), "out": str(d / f"line_{i}.wav")} for i, s in enumerate(texts)]}
    path = d / "jobs.json"
    path.write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(path), "jobs": jobs}


def compose(wavs, gap: float, rate: float, lead: float, tail: float, out_wav) -> dict:
    """앞뒤 무음 제거 + atempo → 문장 사이 무음을 넣어 48k 모노 16bit 로 잇는다."""
    try:
        wavs = [Path(w) for w in wavs]
        missing = [w.name for w in wavs if not w.is_file()]
        if not wavs or missing:
            raise FileNotFoundError(f"입력 wav 없음: {', '.join(missing) or '(목록이 빔)'}")
        out = Path(out_wav)
        out.parent.mkdir(parents=True, exist_ok=True)
        trim = ("silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.03,areverse,"
                "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.05,areverse,")
        silence = lambda s: b"\x00\x00" * int(RATE_HZ * s)  # noqa: E731
        frames = [silence(lead)]
        with tempfile.TemporaryDirectory(dir=out.parent) as td:
            for i, w in enumerate(wavs):
                part = Path(td) / f"p{i}.wav"
                subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(w),
                                "-af", f"{trim}atempo={rate:.2f}", "-ar", str(RATE_HZ), "-ac", "1",
                                "-sample_fmt", "s16", str(part)], check=True, capture_output=True, timeout=120)
                with wave.open(str(part)) as r:
                    data = r.readframes(r.getnframes())
                frames += [silence(gap), data] if i else [data]
        frames.append(silence(tail))
        with wave.open(str(out), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE_HZ)
            f.writeframes(b"".join(frames))
        return {"ok": True, "out": str(out)}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}


def measure(wav, chars=None) -> dict:
    """16bit PCM wav 를 8ms RMS 로 재서 쉼·속도·피크를 낸다. chars 를 주면 그 대본 길이로 센다."""
    with wave.open(str(wav)) as r:
        if r.getsampwidth() != 2:
            raise ValueError("16bit wav 만 잽니다")
        hz, ch = r.getframerate(), r.getnchannels()
        pcm = array.array("h", r.readframes(r.getnframes()))
    if ch > 1:
        pcm = pcm[::ch]
    seconds = len(pcm) / hz
    step = max(1, int(hz * FRAME_SEC))
    limit = 32768 * 10 ** (SILENCE_DB / 20)
    pauses, start = [], None
    for at in range(0, len(pcm) + step, step):
        block = pcm[at:at + step]
        quiet = bool(block) and math.sqrt(sum(x * x for x in block) / len(block)) < limit
        if quiet and start is None:
            start = at / hz
        elif not quiet and start is not None:
            end = min(at, len(pcm)) / hz
            if end - start >= MIN_PAUSE_SEC:
                pauses.append({"start": round(start, 3), "end": round(end, 3)})
            start = None
    pause_sec = sum(p["end"] - p["start"] for p in pauses)
    peak = max((abs(x) for x in pcm), default=0)
    chars = _spoken_chars() if chars is None else int(chars)
    return {"seconds": round(seconds, 3), "speech_chars": chars,
            "chars_per_sec": round(chars / seconds, 2) if seconds else 0.0,
            "pauses": pauses, "pause_sec": round(pause_sec, 3),
            "silence_ratio": round(pause_sec / seconds, 3) if seconds else 0.0,
            "peak_dbfs": round(20 * math.log10(peak / 32768), 2) if peak else None}


def probe_cosyvoice(root: Path = ROOT) -> dict:
    """가중치 + cosyvoice·hyperpyyaml import 가능 여부만 본다(모델은 올리지 않음)."""
    weights = (Path(root) / "models_audio" / "FunAudioLLM__CosyVoice2-0.5B").is_dir()
    mods = ("cosyvoice", "hyperpyyaml")
    ready = all(importlib.util.find_spec(m) is not None for m in mods)
    py = Path(root) / "tts_venv" / "Scripts" / "python.exe"
    if not ready and py.exists():
        try:
            ready = subprocess.run([str(py), "-c", "import " + ", ".join(mods)], capture_output=True,
                                   timeout=60).returncode == 0
        except (OSError, subprocess.SubprocessError):
            ready = False
    status = "weights_missing" if not weights else "ready" if ready else "env_missing"
    return {"status": status, "weights": weights, "code": ready}


def _synth(jobs_path: str, force: bool) -> str | None:
    """배치 워커 1회. 성공 None, 실패 이유 문자열."""
    py = ROOT / "tts_venv" / "Scripts" / "python.exe"
    if not py.exists():
        return "tts_venv 파이썬 없음"
    cmd = [str(py), str(ROOT / "tools" / "qwen3_tts_batch_worker.py"), "--jobs", jobs_path]
    try:
        r = subprocess.run(cmd + (["--force"] if force else []), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=1200)
    except (OSError, subprocess.SubprocessError) as e:
        return f"{type(e).__name__}: {str(e)[:200]}"
    return None if r.returncode == 0 else ((r.stdout or "") + (r.stderr or ""))[-300:].strip()


def run(presets="all", work=None, force=False, dry_run=False) -> dict:
    names = list(PRESETS) if presets == "all" else (
        [x.strip() for x in presets.split(",") if x.strip()] if isinstance(presets, str) else list(presets))
    unknown = [n for n in names if n not in PRESETS]
    if unknown:
        raise ValueError(f"모르는 프리셋: {unknown[0]} (가능: {', '.join(PRESETS)})")
    work = Path(work or DEFAULT_WORK)
    rep = {"schema": SCHEMA, "dry_run": dry_run, "presets": {}, "cosyvoice": probe_cosyvoice()}
    for name in names:
        p = PRESETS[name]
        item = {"instruct": p["instruct"], "gap": p["gap"], "rate": p["rate"], "ok": False}
        try:
            made = sample_jobs(name, work / name)
            if dry_run:
                item.update(ok=True, jobs=made["path"], expected_sec=expected_sec(name))
            else:
                error = _synth(made["path"], force)
                if error is None:
                    out = work / name / "sample_10s.wav"
                    res = compose([i["out"] for i in made["jobs"]["items"]], p["gap"], p["rate"], p["lead"],
                                  p["tail"], out)
                    error = res.get("error")
                    if res["ok"]:
                        item.update(ok=True, wav=str(out), metrics=measure(out))
                if error:
                    item["error"] = error
        except Exception as e:  # noqa: BLE001 — 한 프리셋이 실패해도 계속
            item["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        rep["presets"][name] = item
    if not dry_run:
        work.mkdir(parents=True, exist_ok=True)
        (work / "anchor_voice_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def _publish_samples(files) -> dict:
    """샘플 wav/mp3 를 드라이브 shorts-queue/rendered/anchor_voice_samples 로 복사한다."""
    q = None
    try:
        from studio.worker import find_queue                     # 워커와 같은 규칙(G: 우선)
        q = find_queue(None)
    except Exception:  # noqa: BLE001 — import 만 실패해도 폴더 탐색으로 간다
        q = None
    if q is None:
        q = next((Path(f"{c}:/") / "내 드라이브" / "shorts-queue" for c in "GHIJK" if Path(f"{c}:/").is_dir()), None)
    if q is None:
        return {"ok": False, "error": "드라이브 shorts-queue 폴더를 찾지 못했습니다"}
    dst = Path(q) / "rendered" / "anchor_voice_samples"
    copied = []
    try:
        dst.mkdir(parents=True, exist_ok=True)
        for f in files:
            for src in (Path(f), Path(f).with_suffix(".mp3")):
                if src.is_file():
                    shutil.copy2(src, dst / src.name)
                    copied.append(str(dst / src.name))
    except OSError as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}", "files": copied}
    return {"ok": bool(copied), "dir": str(dst), "files": copied}


def news_samples(work=None, upload=True, force=False) -> dict:
    """#204: 실제 경제 뉴스 2문장(약 10초) 3종 → work/anchor_voice_lab/samples + 드라이브."""
    base = Path(work or DEFAULT_WORK) / "samples"
    base.mkdir(parents=True, exist_ok=True)
    chars = _spoken_chars(NEWS_SAMPLE_LINES)
    rep = {"schema": "anchor_voice_samples_v1", "lines": list(NEWS_SAMPLE_LINES), "samples": {}}
    for preset, name in SAMPLE_NAMES.items():
        p = PRESETS[preset]
        item = {"preset": preset, "instruct": p["instruct"], "gap": p["gap"], "rate": p["rate"], "ok": False}
        try:
            made = sample_jobs(preset, base / preset, lines=NEWS_SAMPLE_LINES)
            err = _synth(made["path"], force)
            if err is None:
                wav = base / f"{name}.wav"
                res = compose([i["out"] for i in made["jobs"]["items"]], p["gap"], p["rate"], p["lead"], p["tail"], wav)
                if res["ok"]:
                    mp3 = wav.with_suffix(".mp3")
                    r = subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
                                        "-codec:a", "libmp3lame", "-b:a", "128k", str(mp3)],
                                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
                    item.update(ok=True, wav=str(wav), mp3=str(mp3) if r.returncode == 0 and mp3.is_file() else None,
                                metrics=measure(wav, chars))
                    sec = item["metrics"]["seconds"]
                    if not 8.0 <= sec <= 12.0:
                        item["warn"] = f"길이 {sec}초 — 10초 목표 밖"
                else:
                    item["error"] = res.get("error")
            else:
                item["error"] = err
        except Exception as e:  # noqa: BLE001
            item["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        rep["samples"][name] = item
    if upload:
        rep["drive"] = _publish_samples([v["wav"] for v in rep["samples"].values() if v.get("wav")])
    (base / "samples_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def selftest() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        jobs = sample_jobs("anchor_news_calm", tmp / "j")["jobs"]
        tone = array.array("h", (int(8000 * math.sin(i / 5)) for i in range(16000))).tobytes()
        with wave.open(str(tmp / "t.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(tone + b"\x00\x00" * 8000 + tone)
        m = measure(tmp / "t.wav")
        ref = _synth_ref_wav(tmp / "ref.wav")
        st = measure_ref_style(ref)
        results = {
            "프리셋 8개": len(PRESETS) == 8,
            "서연 프리셋": "seoyeon_style" in PRESETS and 0.20 <= PRESETS["seoyeon_style"]["gap"] <= 0.34
                          and 1.00 <= PRESETS["seoyeon_style"]["rate"] <= 1.20,
            "ref 프리셋 3종": all(n in PRESETS for n in SAMPLE_NAMES),
            "jobs 구조": jobs["speaker"] == "Sohee" and len(jobs["items"]) == len(SAMPLE_LINES),
            "쉼 측정": len(m["pauses"]) == 1 and abs(m["pause_sec"] - 0.5) < 0.03 and abs(m["seconds"] - 2.5) < 0.01,
            "입력 없는 compose": compose([tmp / "none.wav"], 0.2, 1.1, 0.2, 0.4, tmp / "o.wav")["ok"] is False,
            "참고 분석 피치": 110 <= (st["f0_hz"]["median"] or 0) <= 175,
            "참고 분석 쉼": (st["pause"]["sentence_end_count"] or 0) >= 2,
        }
    for name, ok in results.items():
        print(f"  {'OK' if ok else 'NG'} {name}")
    ok = all(results.values())
    print("SELFTEST 통과" if ok else "SELFTEST 실패")
    return ok


def _synth_ref_wav(path) -> Path:
    """selftest 용 합성 음성: 문장 3개 × 음절 5개, 문장 끝 0.4초 쉼, 끝 음절 피치 하강."""
    x = np.zeros(int(8.4 * ANALYZE_SR), dtype=np.float32)
    t = 0.15
    for _ in range(3):
        for k in range(5):
            n = int(0.26 * ANALYZE_SR)
            idx = np.arange(n) / ANALYZE_SR
            f = 150.0 - 6.0 * k - (18.0 if k == 4 else 0.0)
            a = int(t * ANALYZE_SR)
            seg = 0.35 * np.sin(2 * np.pi * f * idx) * np.hanning(n) ** 0.5
            x[a:a + n] += seg[:max(0, min(n, len(x) - a))]
            t += 0.33
        t += 0.40
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ANALYZE_SR)
        w.writeframes(pcm.tobytes())
    return path


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m studio.tools.anchor_voice_lab")
    ap.add_argument("--presets", default="all")
    ap.add_argument("--work", default=None)
    ap.add_argument("--analyze-audio", nargs="?", const=REF_URL, default=None,
                    help="참고 클립 앞 60초 톤 수치 분석 → docs/reviews/anchor_ref_tone.json")
    ap.add_argument("--analyze-file", default=None,
                    help="로컬 오디오 톤 수치 분석 → docs/reviews/seoyeon_ref_tone.json (네트워크 없음)")
    ap.add_argument("--out-json", default=None, help="--analyze-file 저장 경로")
    ap.add_argument("--news-samples", action="store_true", help="경제 뉴스 2문장 10초 샘플 3종 합성")
    ap.add_argument("--upload", action="store_true", help="--news-samples 결과를 드라이브로 복사")
    ap.add_argument("--from-sec", type=float, default=0.0, help="분석 시작 위치(초). 앞부분이 인트로면 30 처럼")
    ap.add_argument("--keep-audio", action="store_true", help="(디버그) 분석용 임시 wav 를 남긴다")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="로컬 Qwen3-TTS 로 실제 합성")
    mode.add_argument("--dry-run", action="store_true", help="jobs·예상 길이만 (기본)")
    mode.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return 0 if selftest() else 1
    if a.analyze_audio:
        try:
            rep = analyze(a.analyze_audio, keep=a.keep_audio, offset=a.from_sec)
        except Exception as e:  # noqa: BLE001 — 실패하면 JSON 을 만들지 않는다
            print(f"[오류] {e}")
            return 3
        print(json.dumps({k: rep[k] for k in ("seconds", "f0_hz", "rate", "pause", "sentence_end")},
                         ensure_ascii=False, indent=1))
        print(f"저장: {REF_TONE_PATH}")
        return 0
    if a.analyze_file:
        try:
            rep = analyze_file(a.analyze_file, a.out_json, keep=a.keep_audio)
        except Exception as e:  # noqa: BLE001 — 실패하면 JSON 을 만들지 않는다
            print(f"[오류] {str(e)[:300]}")
            return 3
        print(json.dumps({k: rep[k] for k in ("f0_hz", "rate", "pause", "sentence_end", "noise", "number_gap")},
                         ensure_ascii=False, indent=1))
        print(f"저장: {a.out_json or SEOYEON_TONE_PATH}")
        return 0
    if a.news_samples:
        rep = news_samples(upload=a.upload)
        for name, item in rep["samples"].items():
            m = item.get("metrics") or {}
            print(f"{name}: {'OK' if item['ok'] else '실패 ' + str(item.get('error'))} {m.get('seconds')}초 · "
                  f"{m.get('chars_per_sec')}자/초 · 쉼 {m.get('pause_sec')}초 · {item.get('wav')}")
            if item.get("warn"):
                print(f"  경고: {item['warn']}")
        print(f"드라이브: {rep.get('drive')}")
        return 0 if all(i["ok"] for i in rep["samples"].values()) else 1
    try:
        rep = run(a.presets, a.work, dry_run=not a.run)
    except ValueError as e:
        print(f"[오류] {e}")
        return 2
    for name, item in rep["presets"].items():
        if not item["ok"]:
            print(f"{name}: 실패 {item.get('error')}")
        elif rep["dry_run"]:
            print(f"{name}: 예상 {item['expected_sec']}초 · jobs {item['jobs']}")
        else:
            m = item["metrics"]
            print(f"{name}: {m['seconds']}초 · {m['chars_per_sec']}자/초 · 쉼 {m['pause_sec']}초 · "
                  f"피크 {m['peak_dbfs']}dBFS · {item['wav']}")
    print(f"cosyvoice: {rep['cosyvoice']['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
