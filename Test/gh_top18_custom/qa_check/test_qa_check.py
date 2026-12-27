import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np
from PIL import Image
from qa_check import check_still, occlusion_ratio, thirds_offset


def _img(tmp_path, arr, name="a.png"):
    p = tmp_path / name
    Image.fromarray(arr).save(p)
    return p


def test_noise_passes(tmp_path):
    rng = np.random.default_rng(0)
    p = _img(tmp_path, (rng.random((120, 160, 3)) * 160 + 40).astype(np.uint8))
    assert check_still(p)["pass"]


def test_black_fails(tmp_path):
    p = _img(tmp_path, np.zeros((120, 160, 3), np.uint8))
    r = check_still(p)
    assert not r["pass"] and any("dead-black" in i for i in r["issues"])


def test_occlusion_and_thirds():
    s = np.zeros((90, 120), bool)
    s[20:40, 30:50] = True
    o = np.zeros_like(s)
    o[20:40, 30:45] = True
    assert occlusion_ratio(s, o) == 0.75
    assert thirds_offset(s) < 0.12
    c = np.zeros_like(s)
    c[40:50, 55:65] = True
    assert thirds_offset(c) > 0.12
