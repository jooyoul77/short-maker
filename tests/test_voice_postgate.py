import numpy as np

from tools.voice_postgate import head_db, head_onset, mute_head

SR = 48000


def _sig(breath_db=-38.0, lead=0.5):
    rng = np.random.default_rng(1)
    n = int(SR * 2.0)
    x = np.zeros(n, dtype="float32")
    b = int(lead * SR)
    x[:b] = rng.normal(0, 10 ** (breath_db / 20), b)                    # 들숨(저레벨 잡음)
    t = np.arange(n - b) / SR
    x[b:] = 0.3 * np.sin(2 * np.pi * 220 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))   # 발화
    return x


def test_onset_finds_speech_not_breath():
    on = head_onset(_sig(), SR)
    assert 0.45 <= on <= 0.55


def test_head_is_silenced_and_trimmed_with_fade_in():
    y, cut = mute_head(_sig(), SR)
    assert cut > 0.4
    assert head_db(y, SR, 0.08) < -100                      # 앞 80ms 완전 무음(숨소리 0)
    assert len(y) < len(_sig()) - int(0.3 * SR)             # 앞 무음 구간은 잘려 나갔다
    fade = y[int(0.08 * SR): int(0.12 * SR)]
    assert np.abs(fade[:200]).max() < np.abs(fade[-200:]).max()   # 40ms 페이드인(점점 커짐)


def test_no_breath_no_change_when_speech_starts_immediately():
    x = _sig(lead=0.0)
    y, cut = mute_head(x, SR)
    assert cut == 0.0 and len(y) == len(x)
