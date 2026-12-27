import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import auto_debreath as ad

SR = 16000
W = [{"word": "a", "start": 0.5, "end": 1.0}, {"word": "b", "start": 1.1, "end": 1.5},
     {"word": "c", "start": 2.0, "end": 2.5}]


def test_plan_word_segments():
    kinds = [(s["kind"], round(s["start"], 3), round(s["end"], 3)) for s in ad.plan_word_segments(W, 3.0)]
    assert kinds[0] == ("head", 0.0, 0.47)
    assert ("gap", 1.525, 1.975) in kinds      # 500ms 간격만 (100ms 간격은 유지)
    assert kinds[-1] == ("tail", 2.55, 3.0)
    assert len(kinds) == 3


def test_onset_removes_weak_breath():
    x = np.zeros(int(SR * 3.0), dtype=np.float32)
    rng = np.random.default_rng(0)
    # 줄 시작 0.5s 앞 200ms 약한 숨(-30dB), 이후 큰 발화
    x[int(0.5 * SR):int(0.7 * SR)] = rng.normal(0, 0.01, int(0.2 * SR))
    x[int(0.7 * SR):int(1.5 * SR)] = rng.normal(0, 0.3, int(0.8 * SR))
    segs = ad.plan_onset_segments(x, SR, [{"word": "a", "start": 0.5, "end": 1.5}])
    assert segs and segs[0]["end"] > 0.6 and segs[0]["end"] < 0.7
    y = ad.apply_silence(x, SR, segs)
    assert np.abs(y[int(0.52 * SR):int(0.65 * SR)]).max() < 1e-6
    assert np.abs(y[int(0.8 * SR):int(1.4 * SR)]).max() > 0.1


def test_apply_silence_exact_zero():
    x = np.ones(SR, dtype=np.float32)
    y = ad.apply_silence(x, SR, [{"start": 0.3, "end": 0.6}])
    assert y[int(0.4 * SR):int(0.5 * SR)].max() == 0.0
    assert y[0] == 1.0 and y[-1] == 1.0


def test_merge():
    m = ad.merge([{"start": 0, "end": 1}, {"start": 0.9, "end": 2}, {"start": 3, "end": 4}])
    assert len(m) == 2 and m[0]["end"] == 2
