"""#408: 지정 성우 무단 폴백 차단 + 성우 일관성 게이트. 규격 docs/specs/408_voice_guard.md."""
from __future__ import annotations

import json
import os
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
F0_MAX_SEMITONES = 3.0
CENTROID_MAX_RATIO = 0.35


class VoiceFallbackError(RuntimeError):
    pass


def strict_voice(order: dict | None = None) -> bool:
    if order and "strict_voice" in order:
        return bool(order["strict_voice"])
    return os.environ.get("STRICT_VOICE", "1").strip() != "0"


def alert(message: str) -> None:
    print(f"[voice_guard] {message}", file=sys.stderr)
    path = Path(os.environ.get("VOICE_ALERT_PATH") or ROOT / "output" / "voice_alerts.jsonl")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "message": message},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass


def block_fallback(expected: str, actual: str, reason: str, order: dict | None = None, log=None) -> None:
    """지정 성우(expected) 대신 actual 로 가려는 지점에서 부른다. strict 면 중단."""
    strict = strict_voice(order)
    msg = f"성우 {'폴백 차단' if strict else '폴백 허용'}: 지정 {expected} → {actual} (사유: {str(reason)[:300]})"
    if strict:
        alert(msg)
        raise VoiceFallbackError(msg)
    if log:
        log(msg)


def engine_family(engine) -> str:
    e = str(engine or "").strip().lower()
    if e.startswith("gemini"):
        return "gemini"
    if e in ("edge", "edge_tts", "edge-tts", "edge_sunhi"):
        return "edge"
    if e in ("anchor_v2", "qwen3_tts_clone"):
        return "qwen_clone"
    return "qwen" if e in ("qwen", "qwen3_tts") else e


def audio_profile(wav_path) -> dict:
    """유성음 창들의 기본 주파수·스펙트럼 무게중심 중앙값 (16bit PCM wav, 앞 60초)."""
    import numpy as np
    with wave.open(str(wav_path), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        data = w.readframes(min(w.getnframes(), sr * 60))
    if width != 2:
        raise ValueError("16bit PCM wav 만 지원")
    x = np.frombuffer(data, dtype="<i2").astype(float).reshape(-1, ch).mean(axis=1)
    n, hop = int(sr * 0.04), int(sr * 0.02)
    frames = [x[i:i + n] for i in range(0, len(x) - n + 1, hop)]
    rms = [float(np.sqrt(np.mean(f ** 2))) for f in frames]
    floor = max(rms, default=0.0) * 0.1
    lo, hi = int(sr / 400), min(int(sr / 60), n - 2)
    freqs, window = np.fft.rfftfreq(n, 1 / sr), np.hanning(n)
    f0s, cents = [], []
    for f, r in zip(frames, rms):
        if r <= 0 or r < floor:
            continue
        g = f - f.mean()
        ac = np.fft.irfft(np.abs(np.fft.rfft(g, 2 * n)) ** 2)[:n]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        seg = ac[lo:hi + 1]
        top = float(seg.max())
        if top >= 0.3:
            lag = next((k for k in range(lo, hi + 1)
                        if ac[k] >= 0.9 * top and ac[k] >= ac[k - 1] and ac[k] >= ac[k + 1]), lo + int(seg.argmax()))
            f0s.append(sr / lag)
        mag = np.abs(np.fft.rfft(f * window))
        if mag.sum() > 0:
            cents.append(float((freqs * mag).sum() / mag.sum()))
    return {"f0_hz": float(np.median(f0s)) if f0s else 0.0, "centroid_hz": float(np.median(cents)) if cents else 0.0}


def compare_timbre(audio, reference) -> list[str]:
    import math
    a, b = audio_profile(audio), audio_profile(reference)
    out = []
    if a["f0_hz"] > 0 and b["f0_hz"] > 0:
        semi = abs(12 * math.log2(a["f0_hz"] / b["f0_hz"]))
        if semi > F0_MAX_SEMITONES:
            out.append(f"기본 주파수 차이 {semi:.1f}반음 ({a['f0_hz']:.0f}Hz / 기준 {b['f0_hz']:.0f}Hz)")
    if a["centroid_hz"] <= 0 or b["centroid_hz"] <= 0:
        out.append("음색 분석 불가(무음)")
    elif abs(a["centroid_hz"] / b["centroid_hz"] - 1) > CENTROID_MAX_RATIO:
        out.append(f"음색(스펙트럼) 차이 ({a['centroid_hz']:.0f}Hz / 기준 {b['centroid_hz']:.0f}Hz)")
    return out


def check_voice_consistency(expected: dict, actual: dict, audio=None, reference=None) -> dict:
    expected, actual = expected or {}, actual or {}
    issues, checked = [], False
    want, got = engine_family(expected.get("engine")), engine_family(actual.get("engine"))
    if not got:
        issues.append("성우 메타에 engine 없음")
    elif want != got:
        issues.append(f"엔진 불일치: 지정 {expected.get('engine')} / 실제 {actual.get('engine')}")
    vid = str(expected.get("voice_id") or "").lower()
    if vid and vid != str(actual.get("voice_id") or "").lower():
        issues.append(f"성우 불일치: 지정 {expected.get('voice_id')} / 실제 {actual.get('voice_id')}")
    if reference:
        if not Path(reference).is_file():
            issues.append(f"기준 샘플 없음: {reference}")
        elif audio:
            try:
                issues += compare_timbre(audio, reference)
                checked = True
            except Exception as e:  # noqa: BLE001 — 분석 실패는 통과시키지 않는다
                issues.append(f"음색 분석 실패: {str(e)[:120]}")
    return {"ok": not issues, "issues": issues, "timbre_checked": checked, "expected": expected, "actual": actual}


def sidecar_path(video) -> Path:
    return Path(video).with_suffix(".voice.json")


def write_voice_sidecar(video, expected: dict, actual: dict, audio=None, reference=None) -> Path:
    if reference is None:
        ref = ROOT / "assets" / "voice_ref" / f"{engine_family(expected.get('engine'))}_{expected.get('voice_id')}.wav"
        reference = ref if ref.is_file() else None
    p = sidecar_path(video)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"expected": expected, "actual": actual,
                             "audio": str(audio) if audio else None,
                             "reference": str(reference) if reference else None},
                            ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def voice_gate(video) -> dict:
    p = sidecar_path(video)
    if not p.exists():
        return {"ok": True, "issues": [], "skipped": "성우 메타 없음"}
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
        return check_voice_consistency(d["expected"], d["actual"], d.get("audio"), d.get("reference"))
    except (OSError, ValueError, KeyError, TypeError) as e:
        return {"ok": False, "issues": [f"성우 메타 읽기 실패: {str(e)[:120]}"]}
