import json
from pathlib import Path

from studio.fusion.facts import scan

SB = json.loads((Path(__file__).resolve().parents[1] / "docs/specs/storyboard_351_fusion.json").read_text(encoding="utf-8"))


def test_storyboard_has_no_violations():
    assert scan(SB["cuts"], SB["facts"]) == []


def test_unlisted_number_is_caught():
    cuts = [{"id": "CX", "copy_all": ["100엔 = 830.11원"]}]
    v = scan(cuts, SB["facts"])
    assert v and v[0].token == "830.11"


def test_allowed_display_passes():
    assert scan([{"id": "CX", "copy_all": ["▲ 6원 가까이", "12·11 822.26"]}], SB["facts"]) == []
