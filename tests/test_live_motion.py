"""#210 live_motion 레이어·메타 (GPU·네트워크 불필요)."""
import re

import numpy as np

from cozy_lofi import live_motion as L
from cozy_lofi import live_short as S


def _frame(h=L.H, w=L.W):
    return np.random.default_rng(1).integers(0, 255, (h, w, 3)).astype(np.float32)


def test_particles_deterministic():
    a = L.Particles(40, seed=3).layer(2.5)
    b = L.Particles(40, seed=3).layer(2.5)
    assert a.tobytes() == b.tobytes() and a.max() > 0


def test_vertical_shape():
    out = L.vertical(_frame(), 1.40, 0.495)
    assert out.shape == (1920, 1080, 3) and out.dtype == np.uint8


def test_meta_english_only():
    for name, cfg in S.SCENES.items():
        meta = S.build_meta(name)
        body = re.sub(r"^\[[^\]]+\]$", "", meta, flags=re.M)      # 형식 머리말([제목] 등) 제외
        assert not re.search(r"[가-힣]", body)
        assert len(cfg["title"]) <= 100 and cfg["link"] in meta.split("[설명]\n")[1].splitlines()[0]


def test_aurora_flow_zero_band_identity():
    f = _frame()
    assert np.array_equal(L.aurora_flow(f, 3.0, np.zeros((L.H, L.W), np.float32)), f)


def test_flicker_zero_amp_identity():
    f = _frame(64, 64)
    assert np.array_equal(L.flicker(f, 1.3, np.ones((64, 64), np.float32), amp=0), f)


def test_tail_wag_zero_amp_identity():
    f = _frame(64, 64)
    m = np.ones((64, 64), np.float32)
    assert np.array_equal(L.tail_wag(f, 0.7, m, (0, 32), amp=0), f)
    assert not np.array_equal(L.tail_wag(f, 0.4, m, (0, 32), amp=6), f)
