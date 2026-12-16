import importlib.util
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("wan22_385_smoke", ROOT / "tools" / "wan22_385_smoke.py")
m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m)
cv = m.cv

STUB_MODEL = {"id": "wan2_2_5b", "installed": True, "workflow": {
    "type": "wan22_ti2v", "unet": "wan2.2_ti2v_5b*.safetensors", "clip": "umt5_xxl*.safetensors",
    "clip_type": "wan", "vae": "wan2.2_vae*.safetensors", "shift": 8.0, "cfg": 5.0,
    "sampler": "uni_pc", "scheduler": "simple"}}


def _nodes(g, cls):
    return [n for n in g.values() if n.get("class_type") == cls]


def test_frames_for_49():
    assert cv.frames_for(2.0, 24) == 49


def test_patch_weight_dtype():
    g = {"1": {"class_type": "UNETLoader", "inputs": {"unet_name": "a", "weight_dtype": "default"}},
         "2": {"class_type": "Other", "inputs": {"x": 1}}}
    out = m.patch_weight_dtype(g)
    assert all(n["inputs"]["weight_dtype"] == "fp8_e4m3fn" for n in _nodes(out, "UNETLoader"))
    assert out["2"]["inputs"] == {"x": 1}
    assert g["1"]["inputs"]["weight_dtype"] == "default"
    with pytest.raises(ValueError):
        m.patch_weight_dtype({"2": {"class_type": "Other", "inputs": {}}})


def test_build_graph():
    g = m.build_graph(STUB_MODEL, "start.png")
    assert _nodes(g, "UNETLoader")[0]["inputs"]["weight_dtype"] == "fp8_e4m3fn"
    lat = _nodes(g, "Wan22ImageToVideoLatent")[0]["inputs"]
    assert (lat["width"], lat["height"], lat["length"]) == (480, 832, 49)
    ks = _nodes(g, "KSampler")[0]["inputs"]
    assert ks["steps"] == 20 and ks["cfg"] == 5.0 and ks["sampler_name"] == "uni_pc" and ks["scheduler"] == "simple"
    assert _nodes(g, "ModelSamplingSD3")[0]["inputs"]["shift"] == 8.0
    assert float(_nodes(g, "CreateVideo")[0]["inputs"]["fps"]) == 24.0
    pos = g["5"]["inputs"]["text"].lower()
    assert "push in" in pos and "fp8" not in pos


def test_prompt_guard():
    import re
    assert m.sanitize_ok() is True
    low = m.PROMPT.lower()
    for w in ("hand", "hands", "finger", "fingers", "palm", "thumb", "wrist"):
        assert not re.search(r"\b" + w + r"\b", low)
    assert "dolli" in low or "dolly" in low or "push in" in low
    assert "morphing" in m.NEGATIVE


def test_prepare_start(tmp_path):
    import cv2
    src, dst = tmp_path / "s.png", tmp_path / "d.png"
    cv2.imwrite(str(src), np.zeros((1344, 756, 3), np.uint8))
    r = m.prepare_start(src, dst)
    assert r["dst_size"] == [480, 832] and dst.exists() and dst.stat().st_size > 0


def test_ffprobe_missing(tmp_path):
    r = m.ffprobe_info(tmp_path / "nope.mp4")
    assert isinstance(r, dict) and "error" in r


def test_drive_copy_skipped(tmp_path):
    r = m.drive_copy({"ok": True}, drive_dir=tmp_path / "no_such_drive" / "a" / "b")
    assert r["status"] == "skipped"


def test_diff_mean():
    a, b = np.zeros((4, 4, 3), np.uint8), np.full((4, 4, 3), 255, np.uint8)
    assert m.frame_diff_mean([a, b]) == 255.0
    assert m.frame_diff_mean([a, a.copy()]) == 0.0
