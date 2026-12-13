import numpy as np

from studio.anchor_tuner import schema, stage7_gates as G, variants_desklipsync as V


def test_sha16():
    s = V.sha16(b"abc")
    assert len(s) == 16 and int(s, 16) >= 0


def test_extract_frame_missing():
    assert G.extract_frame("nonexistent_zzz.mp4", 0) is None


def test_count_runs():
    assert G.count_runs([0.2, 0.2, 0.05, 0.2]) == 1


def test_dark_ratio():
    assert G.dark_ratio(np.full((10, 10), 255, np.uint8), None) == 0.0
    assert G.dark_ratio(np.zeros((10, 10), np.uint8), None) == 1.0


def test_config_static():
    c = schema.load_config(V.CFG)
    V.check_cfg(c)
    assert c["motion"]["nod_strength"] == 0.0 and c["mouth"]["blink_curve"] is False


def test_bands():
    assert G.MOUTH == (820, 1060, 330, 750) and G.FACE == (420, 1200, 150, 930) and G.EYE == (540, 700, 250, 830)
