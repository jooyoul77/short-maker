import json
from pathlib import Path

from studio.fusion.facts import scan
from studio.fusion.props import CHAR_WINDOW, build

ROOT = Path(__file__).resolve().parents[1]
MAN = {"items": [{"key": "plate_c1_cartoon", "file": "plate_c1_cartoon.png"}],
       "character": {"poses_seen": ["explain", "warn", "question", "relief"]}}


def _props(tmp_path):
    m = tmp_path / "m.json"
    m.write_text(json.dumps(MAN), encoding="utf-8")
    return build(ROOT / "docs/specs/storyboard_351_fusion.json", m, tmp_path / "x.mp3")


def test_copy_within_whitelist(tmp_path):
    p = _props(tmp_path)
    assert scan(p["cuts"], p["facts"]) == []


def test_pose_fallback_and_format(tmp_path):
    p = _props(tmp_path)
    assert p["anchor"]["pose_fallback"] == {"emphasis": "explain"}
    assert "emphasis" not in p["anchor"] or p["anchor"]["emphasis"]
    assert p["format"]["frames"] == 569 and p["audio"]["sec"] == 18.9435


def test_char_exposure_under_3_sec(tmp_path):
    p = _props(tmp_path)
    for c in p["cuts"]:
        if c["id"] in CHAR_WINDOW:
            a, b = c["char_window"]
            assert (b - a) / 30 <= 3.0 and c["frames"][0] <= a and b <= c["frames"][1]
