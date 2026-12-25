import json
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
from studio.blender_kit import visual_analyzer as va


def _img(w=320, h=240, color=(40, 120, 200)):
    im = np.zeros((h, w, 3), np.uint8)
    im[:] = color
    return im


def _textured():
    rng = np.random.default_rng(0)
    im = _img()
    cv2.circle(im, (200, 120), 50, (30, 30, 240), -1)
    cv2.rectangle(im, (20, 20), (120, 90), (240, 240, 40), -1)
    return np.clip(im.astype(int) + rng.integers(-8, 8, im.shape), 0, 255).astype(np.uint8)


def test_resolution_and_sharpness():
    r = va.measure_resolution(_textured())
    assert (r["width"], r["height"]) == (320, 240) and r["orientation"] == "가로"
    flat = va.measure_resolution(_img())
    assert flat["laplacian_var"] < r["laplacian_var"]
    assert flat["sharpness_label"] == "흐림"


def test_structure_edges_and_ssim():
    s = va.measure_structure(_textured())
    assert 0 < s["edge_density"] < 1
    assert va.measure_structure(_img())["edge_density"] == 0
    a = _textured()
    assert va.measure_ssim(a, a) == pytest.approx(1.0)
    assert va.measure_ssim(a, 255 - a) < 0.5


def test_tone_clip_ratios():
    im = _img(color=(255, 255, 255))
    t = va.measure_tone(im)
    assert t["overexposed_ratio"] == 1.0 and t["saturation_mean"] == 0
    assert va.measure_tone(_img(color=(0, 0, 0)))["underexposed_ratio"] == 1.0


def test_palette_five_and_delta_e():
    p = va.measure_palette(_textured())
    assert len(p) == 5 and all(x["hex"].startswith("#") and len(x["hex"]) == 7 for x in p)
    assert sum(x["share_pct"] for x in p) == pytest.approx(100, abs=0.5)
    assert p[0]["share_pct"] >= p[-1]["share_pct"]
    same, _ = va.palette_delta_e(p, p)
    assert same == pytest.approx(0, abs=1e-6)
    q = va.measure_palette(255 - _textured())
    assert va.palette_delta_e(p, q)[0] > 10
    assert va.mean_color_delta_e(_img(color=(0, 0, 0)), _img(color=(255, 255, 255))) > 90


def test_attention_centroid_follows_bright_blob():
    im = np.zeros((240, 320, 3), np.uint8)
    cv2.circle(im, (240, 60), 25, (255, 255, 255), -1)
    a = va.measure_attention(im)
    bx, by = a["brightness_centroid_xy"]
    assert bx > 0.6 and by < 0.4


def test_depth_stats_and_heatmap():
    d = np.tile(np.linspace(0, 1, 100, dtype="float32"), (50, 1))
    m = va.measure_depth(d)
    assert m["foreground_share"] + m["midground_share"] + m["background_share"] == pytest.approx(1, abs=1e-3)
    assert len(m["histogram16"]) == 16
    assert va.depth_heatmap(d).shape == (50, 100, 3)


def test_crop():
    im = _img()
    assert va.crop_xywh(im, "10,20,100,50").shape[:2] == (50, 100)
    assert va.crop_xywh(im, None) is im
    with pytest.raises(ValueError):
        va.crop_xywh(im, "300,0,100,50")


def test_depth_unavailable_no_substitution(tmp_path):
    with pytest.raises(va.DepthUnavailable):
        va.resolve_depth_model(tmp_path / "없는모델")


def test_cli_single_and_compare_no_depth(tmp_path):
    a, b = tmp_path / "ref.png", tmp_path / "cand.png"
    va.save_png(a, _textured())
    va.save_png(b, _img())
    assert va.main(["--input", str(a), "--no-depth", "--out-dir", str(tmp_path)]) == 0
    j = json.loads((tmp_path / "ref_analysis.json").read_text(encoding="utf-8"))
    assert j["depth"]["skipped"] and len(j["caption_3lines"].splitlines()) == 3
    assert (tmp_path / "ref_board.png").exists()
    assert va.main(["--ref", str(a), "--cand", str(b), "--no-depth", "--out-dir", str(tmp_path)]) == 0
    c = json.loads((tmp_path / "ref_vs_cand_compare.json").read_text(encoding="utf-8"))["compare"]
    assert {"ssim", "palette_delta_e2000", "mean_color_delta_e2000"} <= set(c)
    assert (tmp_path / "ref_vs_cand_compare.png").exists()


def test_cli_depth_missing_model_exit3(tmp_path, capsys):
    a = tmp_path / "x.png"
    va.save_png(a, _textured())
    rc = va.main(["--input", str(a), "--depth-model", str(tmp_path / "none"), "--out-dir", str(tmp_path)])
    assert rc == 3
