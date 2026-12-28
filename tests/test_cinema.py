import numpy as np
from studio.blender_kit import cinema as c


def test_part_rnd_deterministic_range():
    assert c.part_rnd("a") == c.part_rnd("a") != c.part_rnd("b")
    assert all(0 <= c.part_rnd(str(i)) < 1 for i in range(50))


def test_jitter_rgb():
    assert c.jitter_rgb((0.4, 0.5, 0.6), 0.5) == (0.4, 0.5, 0.6)
    lo, hi = c.jitter_rgb((0.5, 0.5, 0.5), 0.0), c.jitter_rgb((0.5, 0.5, 0.5), 1.0)
    assert lo[0] < 0.5 < hi[0] and len(lo) == 3
    assert max(c.jitter_rgb((0.99, 0.99, 0.99), 1.0)) <= 1.0


def test_haze_far_pixels_pale_and_input_untouched():
    img = np.zeros((4, 4, 3), np.float32); dist = np.full((4, 4), 10.0); dist[:, 2:] = 3000.0
    orig = img.copy()
    out = c.apply_haze(img, dist, dens=0.001, color=(0.8, 0.8, 0.8))
    assert (img == orig).all() and out.dtype == np.float32
    assert out[0, 0, 0] < 0.02 and out[0, 3, 0] > 0.7
    assert np.allclose(c.apply_haze(img, dist, dens=0), img)
    d2 = dist.copy(); d2[0, 0] = np.inf
    assert np.isfinite(c.apply_haze(img, d2)).all()


def test_shafts_add_light_only_where_lit():
    img = np.zeros((2, 2, 3), np.float32); dist = np.full((2, 2), 100.0)
    rays = np.zeros((2, 2, 3), np.float32); rays[..., 0] = 1
    lit = lambda P: (P[..., 1] >= 0).astype(np.float32) * (P[..., 2] >= 0)
    base = c.apply_haze(img, dist, dens=0.01)
    on = c.apply_haze(img, dist, dens=0.01, rays=rays, cam_pos=(0, 0, 0), lit_fn=lit, shaft_gain=5.0)
    off = c.apply_haze(img, dist, dens=0.01, rays=rays, cam_pos=(0, -5, 0), lit_fn=lit, shaft_gain=5.0)
    assert on.sum() > base.sum() and np.allclose(off, base)


def test_tile_boxes_cover():
    b = c.tile_boxes(1072, 1921, 4, 3)
    assert len(b) == 12 and "r1_c2" in b
    m = np.zeros((1072, 1921), int)
    for x, y, w, h in b.values(): m[y:y + h, x:x + w] += 1
    assert (m == 1).all()


def test_check_tiles_flags():
    r = np.random.default_rng(0)
    img = r.random((60, 80, 3)).astype(np.float32) * 0.5 + 0.25
    assert c.check_tiles(img, 4, 3) == []
    img[:20, :20] = 0.0
    img[20:40, 20:40] = 1.0
    img[40:, 60:] = 0.5
    kinds = dict((t, k) for t, k in c.check_tiles(img, 4, 3))
    assert kinds["r0_c0"] == "black" and kinds["r1_c1"] == "blown" and kinds["r2_c3"] == "flat"
    h = np.full((60, 80, 3), 0.5, np.float32); h += r.random(h.shape).astype(np.float32) * 0.02
    h[5, 5] = 1.0; h[5, 6] = 0.0
    assert ("r0_c0", "hot_pixels") in c.check_tiles(h, 1, 1, hot_frac=0.0001)
