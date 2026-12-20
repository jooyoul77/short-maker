from ai_gateway import quality_gate as QG
from ai_gateway.tts_numbers import latin_left_in_tts, to_spoken_tts

SCRIPT = "마이크론은 육점이이퍼센트 떨어졌습니다"


def _words(s):
    return [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(s.split())]


def test_truncated_decimal_fails_unless_second_model_hears_it():
    small = lambda v: _words("마이크론은 6.2 퍼센트 떨어졌습니다")  # noqa: E731
    res = QG.audio_stt_audit("x.wav", "마이크론은 6.22퍼센트 떨어졌습니다", transcribe=small,
                             second_transcribe=lambda v: _words("마이크론은 6.2 퍼센트 떨어졌습니다"), cohere_rescue=False)
    assert res["decimal_truncated"] and not res["ok"]
    res2 = QG.audio_stt_audit("x.wav", "마이크론은 6.22퍼센트 떨어졌습니다", transcribe=small,
                              second_transcribe=lambda v: _words("마이크론은 6.22 퍼센트 떨어졌습니다"), cohere_rescue=False)
    assert not res2["decimal_truncated"]


def test_sp500_spoken_in_hangul():
    sp = to_spoken_tts("S&P500은 1.46퍼센트")
    assert "에스 앤 피" in sp and latin_left_in_tts(sp) == []
    assert latin_left_in_tts("S&P 오백은") == ["S&P"]
