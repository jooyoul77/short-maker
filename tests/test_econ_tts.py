"""#409 경제 채널 성우 잠금 — 네트워크·GPU 없이."""
import pytest

from ai_gateway import econ_tts as et
from ai_gateway.voice_guard import VoiceFallbackError


def _items(tmp_path):
    return [{"text": f"문장 {i}", "out": str(tmp_path / f"{i}.wav")} for i in range(3)]


def test_gemini_ok(tmp_path):
    r = et.speak_batch(_items(tmp_path), gemini_fn=lambda i, log: None,
                       clone_fn=lambda i, log: pytest.fail("clone"))
    assert (r["engine"], r["voice_id"], r["count"]) == ("gemini_kore", "Kore", 3)


def test_fallback_redoes_all(tmp_path):
    seen = []

    def boom(i, log):
        raise RuntimeError("429 per day")
    r = et.speak_batch(_items(tmp_path), gemini_fn=boom, clone_fn=lambda i, log: seen.extend(i), log=lambda m: None)
    assert len(seen) == 3
    assert (r["engine"], r["voice_id"]) == ("qwen3_tts_clone", "econ_kshape_b")
    assert "429" in r["fallback_reason"]


def test_both_fail_blocks(tmp_path, monkeypatch):
    monkeypatch.setenv("VOICE_ALERT_PATH", str(tmp_path / "a.jsonl"))

    def boom(i, log):
        raise RuntimeError("x")
    with pytest.raises(VoiceFallbackError):
        et.speak_batch(_items(tmp_path), gemini_fn=boom, clone_fn=boom, log=lambda m: None)
    assert (tmp_path / "a.jsonl").exists()
