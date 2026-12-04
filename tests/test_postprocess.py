"""Phase 52: 로컬 필름 후보정 (네트워크·GPU 불필요)."""
import numpy as np
import pytest

from ai_gateway.postprocess import apply_film_finish, film_finish_array, get_ffmpeg_film_filter


def _ramp(h=64, w=48):
    x = np.linspace(0, 255, w, dtype=np.float32)
    return np.repeat(np.repeat(x[None, :, None], h, 0), 3, 2).astype(np.uint8)


def test_strength_zero_is_identity():
    a = _ramp()
    assert np.array_equal(film_finish_array(a, 0.0), a)


def test_black_lift_and_warm_tone():
    a = np.zeros((64, 64, 3), np.uint8)
    out = film_finish_array(a, 0.6).astype(np.float32)
    assert out.mean() > 3           # 검정 바닥이 들림
    mid = film_finish_array(np.full((64, 64, 3), 200, np.uint8), 0.6).astype(np.float32)
    assert mid[..., 0].mean() > mid[..., 2].mean()   # 따뜻한(빨강 > 파랑) 톤


def test_halation_glows_around_highlight():
    base = np.full((512, 512, 3), 40, np.uint8)
    lit = base.copy()
    lit[236:276, 236:276] = 255
    diff = film_finish_array(lit, 0.6, seed=1).astype(np.float32) - film_finish_array(base, 0.6, seed=1)
    ring = diff[222:232, 236:276]          # 밝은 사각형 바로 바깥 4~14px
    assert ring[..., 0].mean() > 1.0       # 주변이 번져 밝아지고
    assert ring[..., 0].mean() > ring[..., 2].mean()   # 오렌지-레드 쪽으로 물든다
    assert abs(diff[0:40, 0:40]).mean() < 0.5          # 먼 곳은 그대로


def test_apply_film_finish_file(tmp_path):
    from PIL import Image
    src, dst = tmp_path / "a.png", tmp_path / "b.png"
    Image.fromarray(_ramp()).save(src)
    r = apply_film_finish(src, dst)
    assert r["ok"] and dst.is_file() and r["elapsed_ms"] >= r["process_ms"] >= 0


@pytest.mark.parametrize("s", [0.3, 0.6, 1.0])
def test_ffmpeg_filter_shape(s):
    f = get_ffmpeg_film_filter(s)
    for part in ("noise=", "eq=", "curves=", "blend=all_mode=screen", "gblur"):
        assert part in f
