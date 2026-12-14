"""#300: TTS_NO_FALLBACK=1 이면 anchor_v2 불가 시 edge_sunhi 로 내려가지 않고 멈춘다(합성 0회)."""
import pytest

from stats_longform import shorts_02 as s2


def test_make_voice_stops_without_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("TTS_NO_FALLBACK", "1")
    monkeypatch.setattr(s2, "ECON_ENGINE", "anchor_v2")
    monkeypatch.setattr(s2, "WORK", tmp_path)
    monkeypatch.setattr(s2.av, "available", lambda *a, **k: False)
    with pytest.raises(RuntimeError, match="anchor_v2"):
        s2.make_voice(False)


def test_tts_no_fallback_passes_none(monkeypatch):
    monkeypatch.setenv("TTS_NO_FALLBACK", "1")
    monkeypatch.setattr(s2, "ECON_ENGINE", "anchor_v2")
    seen = {}

    def fake_batch(items, **kw):
        seen.update(kw)
        return {"engine": "none", "error": "x"}

    monkeypatch.setattr(s2.av, "batch", fake_batch)
    with pytest.raises(RuntimeError, match="TTS 합성 실패"):
        s2._tts([{"text": "a", "out": "a.wav"}])
    assert seen["fallback"] is None
