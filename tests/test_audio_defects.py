import wave
import numpy as np
from ai_gateway import audio_defects as AD

SR = 48000


def _wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def _speech(sec=1.0, amp=0.2):
    t = np.arange(int(SR * sec)) / SR
    return amp * np.sin(2 * np.pi * 220 * t)


def test_clean_passes(tmp_path):
    _wav(tmp_path / "a.wav", _speech())
    assert AD.audit_wav(tmp_path / "a.wav", check_true_peak=True)["issues"] == []


def test_tail_burst_detected_and_trimmed(tmp_path):
    rng = np.random.default_rng(0)
    x = np.concatenate([_speech(0.5), _speech(0.5, 0.02), np.clip(rng.normal(0, 0.6, int(SR * 0.2)), -1, 1)])
    p = tmp_path / "b.wav"; _wav(p, x)
    r = AD.audit_wav(p)
    assert r["issues"] and "tail_burst_at" in r
    assert AD.trim_tail_burst(p) is not None
    assert AD.audit_wav(p)["issues"] == []


def test_true_peak_over_limit(tmp_path):
    _wav(tmp_path / "c.wav", _speech(1.0, 0.98))
    assert any("True Peak" in i for i in AD.audit_wav(tmp_path / "c.wav", check_true_peak=True)["issues"])


def test_boundary_jump(tmp_path):
    x = np.concatenate([np.full(SR // 2, 0.7), np.full(SR // 2, -0.7)])
    _wav(tmp_path / "d.wav", x)
    assert AD.audit_wav(tmp_path / "d.wav", bounds=[0.5])["jumps"]
