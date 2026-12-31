import numpy as np
from ai_gateway import audio_defects as AD
from ai_gateway.tts_text_lint import trailing_zero_decimals, last_word_incomplete, lint_tts_lines

SR = 24000


def _tone(sec, amp=0.2):
    t = np.arange(int(SR * sec)) / SR
    return amp * np.sin(2 * np.pi * 220 * t)


def test_cutoff_detected_when_loud_then_silence():
    x = np.concatenate([_tone(1.0), np.zeros(SR)])
    assert AD.tail_cutoff(x, SR) is not None


def test_natural_decay_passes():
    env = np.exp(-np.linspace(0, 12, SR // 2))
    x = np.concatenate([_tone(1.0), _tone(0.5) * env, np.zeros(SR)])
    assert AD.tail_cutoff(x, SR) is None


def test_trailing_zero_flagged():
    assert trailing_zero_decimals("오천 백칠십칠 점 팔공으로 마감") == ["점 팔공"]
    assert trailing_zero_decimals("일점일영 퍼센트") == ["점일영"]
    assert lint_tts_lines(["문제없음", "점 팔공으로"])[0].startswith("2문단")


def test_trailing_zero_no_false_positive():
    assert trailing_zero_decimals("오천 백칠십칠 점 팔로 마감, 이 점 공격과 삼점 영역") == []


def test_last_word_incomplete():
    assert last_word_incomplete("많이 내렸습니다.", "많이 내렸")["why"] == "prefix"
    assert last_word_incomplete("많이 내렸습니다.", "많이 내렸습니다") is None
