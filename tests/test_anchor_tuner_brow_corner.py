"""#257 눈썹 아래 상한 + 눈꼬리 감쇠 — GPU·MuseTalk·네트워크 없이."""
import numpy as np
from studio.anchor_tuner import eyelid_curve as EC

W, H = 220, 260


def make_P():
    P = np.zeros((478, 2), np.float64)
    for k, x0 in (("R", 60.0), ("L", 140.0)):
        up, lo = EC.E[k]
        for i, ix in enumerate(up):
            P[ix] = (x0 + 5 * i, 120 - 12 * np.sin(np.pi * i / 8))
        for i, ix in enumerate(lo):
            P[ix] = (x0 + 40 - 5 * i if k == "R" else x0 + 5 * i, 120 + 8 * np.sin(np.pi * i / 8))
        for i, ix in enumerate(EC.BROW_LOW[k]):
            P[ix] = (x0 - 15 + 17.5 * i, 82 + (4 if i in (0, 4) else 0))
    return P


def make_img(rng=np.random.default_rng(3)):
    g = np.tile(np.linspace(80, 200, H)[:, None, None], (1, W, 3)) + rng.normal(0, 6, (H, W, 3))
    return np.clip(g, 0, 255).astype(np.uint8)


def test_brow_rows_bit_identical():
    P = make_P(); img = make_img()
    for a in (0.5, 0.8, 1.0):
        f = EC.frame_for_upper257(img, P, a); assert not np.array_equal(f, img)
        for k in "RL":
            G = EC.upper_geom257(P, k, a)
            assert (G["Y0"] >= G["browFloor"] - 1e-9).all() or (G["Y0"] == G["YU"] - 3.0).any()
            for j, x in enumerate(G["xs"]):
                y1 = int(np.floor(G["browFloor"][j]))
                assert np.array_equal(f[:y1, x], img[:y1, x])


def test_legacy_pulls_brow_but_257_does_not():
    P = make_P(); img = make_img()
    old = EC.frame_for_upper(img, P, 0.8); new = EC.frame_for_upper257(img, P, 0.8)
    assert np.abs(old[60:82, 90:110].astype(int) - img[60:82, 90:110]).max() > 0
    assert np.abs(new[60:82, 90:110].astype(int) - img[60:82, 90:110]).max() == 0


def test_lower_lid_and_noop():
    P = make_P(); img = make_img()
    assert np.array_equal(EC.frame_for_upper257(img, P, 0), img)
    f = EC.frame_for_upper257(img, P, 0.8)
    for k in "RL":
        G = EC.upper_geom257(P, k, 0.8)
        for j, x in enumerate(G["xs"]):
            y0 = int(np.ceil(G["YL"][j] + 2)); assert np.array_equal(f[y0:y0 + 30, x], img[y0:y0 + 30, x])


def test_outer_corner_taper_smoother_and_bounded():
    P = make_P()
    for k in "RL":
        g6 = EC.upper_geom(P, k, 0.8); g7 = EC.upper_geom257(P, k, 0.8)
        assert (g7["d"] <= g7["H0"] + 1e-9).all() and (g7["d"] <= g6["d"] + 1e-9).all()
        assert (g7["d"][g7["H0"] <= 0] == 0).all()
        n = len(g7["xs"]); sl = slice(0, n // 4) if k == "R" else slice(3 * n // 4, n)   # 바깥 코너 쪽 25%
        assert np.abs(np.diff(g7["d"][sl])).max() <= np.abs(np.diff(g6["d"][sl])).max() + 1e-9


def test_brow_floor_monotone_margin():
    P = make_P(); xs = np.arange(50, 120)
    a = EC.brow_floor(P, "R", xs, 0.0); b = EC.brow_floor(P, "R", xs, 2.0)
    assert np.allclose(b - a, 2.0) and np.isfinite(b).all()
