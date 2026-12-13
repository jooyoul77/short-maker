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
    # MOUTH 는 #259 실제 프레임에서 입 위치로 교정된 값(1차 820~1060 은 가슴이었다)
    assert G.MOUTH == (670, 800, 420, 720) and G.FACE == (420, 1200, 150, 930) and G.EYE == (540, 700, 250, 830)
    y0, y1, x0, x1 = G.MOUTH
    assert G.FACE[0] <= y0 < y1 <= G.FACE[1] and G.FACE[2] <= x0 < x1 <= G.FACE[3]
