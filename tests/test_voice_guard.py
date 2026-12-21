"""#408: 지정 성우 무단 폴백 차단 + 성우 일관성 게이트 (네트워크·GPU 불필요)."""
import json
import wave

import numpy as np
import pytest

import ai_gateway
from ai_gateway import quality_gate as qg
from ai_gateway import voice_guard as vg
from studio.pipeline import focus_short as fs
from studio.pipeline import gemini_tts
from stats_longform import longform_render as lr
from stats_longform import shorts_02 as s2

GEMINI = {"engine": "gemini", "voice_id": "ko-kr-podcaster-4"}
EDGE = {"engine": "edge", "voice_id": "ko-KR-SunHiNeural"}


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.delenv("STRICT_VOICE", raising=False)
    monkeypatch.delenv("TTS_NO_FALLBACK", raising=False)
    monkeypatch.setenv("VOICE_ALERT_PATH", str(tmp_path / "alerts.jsonl"))


def tone(path, f0, partials=6, sec=1.5, sr=24000):
    t = np.arange(int(sr * sec)) / sr
    x = sum(np.sin(2 * np.pi * f0 * k * t) / k for k in range(1, partials + 1))
    pcm = (x / np.abs(x).max() * 20000).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def test_strict_is_default(monkeypatch):
    assert vg.strict_voice() and vg.strict_voice({})
    assert not vg.strict_voice({"strict_voice": False})
    monkeypatch.setenv("STRICT_VOICE", "0")
    assert not vg.strict_voice()
    assert vg.strict_voice({"strict_voice": True})


def test_block_fallback_raises_and_alerts(tmp_path):
    with pytest.raises(vg.VoiceFallbackError, match="한도 초과"):
        vg.block_fallback("gemini", "edge", "한도 초과")
    line = (tmp_path / "alerts.jsonl").read_text(encoding="utf-8").splitlines()[0]
    assert "한도 초과" in json.loads(line)["message"]
    logs = []
    vg.block_fallback("gemini", "edge", "x", {"strict_voice": False}, logs.append)
    assert "폴백 허용" in logs[0]


def test_meta_pass_and_fail():
    assert vg.check_voice_consistency(GEMINI, {"engine": "gemini:gemini-2.5-flash-preview-tts",
                                               "voice_id": "ko-kr-podcaster-4"})["ok"]
    bad = vg.check_voice_consistency(GEMINI, EDGE)
    assert not bad["ok"] and bad["issues"]
    assert not vg.check_voice_consistency(GEMINI, {"engine": "gemini", "voice_id": "Kore"})["ok"]
    assert not vg.check_voice_consistency(GEMINI, {})["ok"]


def test_timbre(tmp_path):
    ref = tone(tmp_path / "ref.wav", 210)
    same = tone(tmp_path / "same.wav", 215)
    other = tone(tmp_path / "other.wav", 120, partials=30)
    assert abs(vg.audio_profile(ref)["f0_hz"] - 210) < 8
    assert vg.check_voice_consistency(GEMINI, GEMINI, audio=same, reference=ref)["ok"]
    r = vg.check_voice_consistency(GEMINI, GEMINI, audio=other, reference=ref)
    assert not r["ok"] and r["timbre_checked"]
    assert not vg.check_voice_consistency(GEMINI, GEMINI, audio=same, reference=tmp_path / "none.wav")["ok"]


def test_voice_gate_sidecar(tmp_path):
    v = tmp_path / "a.mp4"
    assert vg.voice_gate(v)["skipped"]
    vg.write_voice_sidecar(v, GEMINI, GEMINI)
    assert vg.voice_gate(v)["ok"]
    vg.write_voice_sidecar(v, GEMINI, EDGE)
    assert not vg.voice_gate(v)["ok"]


@pytest.mark.parametrize("actual,ok", [(GEMINI, True), (EDGE, False)])
def test_upload_gate_voice(monkeypatch, tmp_path, actual, ok):
    v = tmp_path / "a.mp4"
    v.write_bytes(b"x")
    monkeypatch.setattr(qg, "frame_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(qg, "audio_defect_gate", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(qg, "audio_stt_audit", lambda *a, **k: {"ok": True})
    vg.write_voice_sidecar(v, GEMINI, actual)
    g = qg.run_upload_gate(v, "안녕하세요", out_dir=tmp_path / "f", use_sidecar=False)
    assert g["ok"] is ok and g["status"] == ("PASS" if ok else "qc_failed")


def test_focus_short_gemini_no_fallback(monkeypatch, tmp_path):
    voices, other = [], []

    def boom(text, out, voice=None, **kw):
        voices.append(voice)
        raise RuntimeError("429 quota")

    monkeypatch.setattr(gemini_tts, "synth", boom)
    monkeypatch.setattr(ai_gateway, "speak", lambda *a, **k: other.append(1) or {"ok": True, "model": "edge_tts"})
    order = {"tts_engine": "gemini", "tts_voice": "ko-kr-podcaster-4"}
    with pytest.raises(vg.VoiceFallbackError):
        fs._speak_order("안녕", tmp_path / "a.wav", order)
    assert voices == ["ko-kr-podcaster-4"] and not other


def test_focus_short_router_edge_blocked(monkeypatch, tmp_path):
    monkeypatch.setattr(ai_gateway, "speak", lambda *a, **k: {"ok": True, "model": "edge_tts",
                                                              "fallback_from": "qwen3_tts"})
    with pytest.raises(vg.VoiceFallbackError):
        fs._speak_order("안녕", tmp_path / "a.wav", {})
    assert fs._speak_order("안녕", tmp_path / "a.wav", {"strict_voice": False})["ok"]


def test_shorts_02_qwen_edge_blocked(monkeypatch):
    monkeypatch.setattr(s2, "ECON_ENGINE", "qwen")
    monkeypatch.setattr(s2.lr, "_tts_batch", lambda items, engine: (_ for _ in ()).throw(
        vg.VoiceFallbackError("qwen 실패")))
    with pytest.raises(vg.VoiceFallbackError):
        s2._tts([{"text": "a", "out": "a.wav"}])


def test_longform_qwen_edge_blocked(monkeypatch, tmp_path):
    from ai_gateway import econ_voice
    called = []
    monkeypatch.setattr(lr, "WORK", tmp_path)
    monkeypatch.setattr(lr, "ROOT", tmp_path)          # tts_venv 없음 → qwen 불가
    monkeypatch.setattr(econ_voice, "speak_many", lambda *a, **k: called.append(1))
    with pytest.raises(vg.VoiceFallbackError):
        lr._tts_batch([{"text": "a", "out": "a.wav"}], "qwen")
    assert not called
