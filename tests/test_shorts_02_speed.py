"""작업 지시서 #213: anchor_v2 운영 속도 1.0(트림만), ECON_TTS_SPEED 명시 때만 오버라이드."""
import pytest

from stats_longform import common as c


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.delenv("ECON_TTS_SPEED", raising=False)


def test_default_rules():
    assert c.tts_speed("qwen3_tts_clone") == 1.0
    assert c.tts_speed("edge_sunhi") == 1.0
    assert c.tts_speed("fallback") == 1.17
    assert c.tts_speed(None) == 1.17
    assert c.ECON_TTS_SPEED == 1.17
    assert c.atempo_for("qwen3_tts_clone") == "atempo=1.00"
    assert c.econ_atempo() == "atempo=1.17"


def test_env_override(monkeypatch):
    monkeypatch.setenv("ECON_TTS_SPEED", "1.10")
    assert c.tts_speed("qwen3_tts_clone") == 1.0      # #267: 배속 금지 엔진은 환경변수도 무시
    assert c.tts_speed("edge_sunhi") == 1.0
    assert c.tts_speed("fallback") == pytest.approx(1.10)


def test_env_clamp_and_garbage(monkeypatch):
    monkeypatch.setenv("ECON_TTS_SPEED", "1.5")
    assert c.tts_speed("fallback") == 1.2
    monkeypatch.setenv("ECON_TTS_SPEED", "abc")
    assert c.tts_speed("qwen3_tts_clone") == 1.0
    assert c.tts_speed("fallback") == 1.17


def test_cut_filter_and_import():
    from stats_longform import shorts_02 as s
    f1 = s.cut_filter(1.0)
    assert "atempo" not in f1 and "silenceremove=start_periods=1" in f1
    assert s.cut_filter(1.17).endswith("atempo=1.17")


def test_cut_filter_edge_sunhi_lead_zero():
    from stats_longform import shorts_02 as s
    f = s.cut_filter(1.0, lead_silence=0.0)
    assert "start_silence=0," in f and "atempo" not in f
    assert "start_silence=0.03" in s.cut_filter(1.0)
