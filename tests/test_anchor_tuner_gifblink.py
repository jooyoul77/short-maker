import numpy as np

from studio.anchor_tuner import stage6_gates as G, variants_gifblink as V


def test_sha16_known_bytes(tmp_path):
    p = tmp_path / "a.bin"; p.write_bytes(b"abc")
    assert V.sha16(p) == "ba7816bf8f01cfea"


def test_drv_constant():
    assert V.DRV.as_posix().endswith("assets/anchor/blink_gif_258/driving_258_1080x1920.mp4")
    assert V.DRV_SHA16 == "0e3bbbe1e517f80f" and V.BBOX_ORDER == (0, -2, 2)


def test_dark_ratio_black_and_white():
    black = np.zeros((1920, 1080), np.uint8); white = np.full((1920, 1080), 255, np.uint8)
    assert G.dark_ratio(black) == 1.0 and G.dark_ratio(white) == 0.0


def test_frame_times_blink_peak():
    assert G.frame_times([46])[0] == 1.84


def test_count_runs():
    assert G.count_runs([0.2, 0.05, 0.05, 0.2, 0.01, 0.3, 0.02]) == 3


def test_mad_and_ssim_identical():
    a = np.random.RandomState(0).randint(0, 255, (1920, 1080), np.uint8)
    assert G.mad(a, a, G.EYE) == 0.0 and G.ssim(a, a, G.EYE)[0] > 0.999


def test_no_forbidden_calls():
    src = open(V.__file__, encoding="utf-8").read()
    assert "build_driving(" not in src and "import eyelid_curve" not in src and "eyelid_curve import" not in src
