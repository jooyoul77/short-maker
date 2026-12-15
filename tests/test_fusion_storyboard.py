import json
from pathlib import Path

from studio.fusion.storyboard import check, lock

SRC = Path(__file__).resolve().parents[1] / "docs/specs/storyboard_351_fusion.json"


def test_contract_ok():
    assert check(json.loads(SRC.read_text(encoding="utf-8"))) == []


def test_frames_sum_569_and_ends():
    sb = json.loads(SRC.read_text(encoding="utf-8"))
    assert sb["cuts"][0]["frames"][0] == 0 and sb["cuts"][-1]["frames"][1] == 569 == sb["format"]["frames"]
    assert (sb["cuts"][0]["id"], sb["cuts"][-1]["id"]) == ("C1", "C4")


def test_broken_storyboard_detected():
    sb = json.loads(SRC.read_text(encoding="utf-8"))
    sb["cuts"][-1]["elements"] = [e for e in sb["cuts"][-1]["elements"] if e["id"] != "chain"]
    assert any("?" in e for e in check(sb))


def test_lock_keeps_spec_untouched(tmp_path):
    before = SRC.read_bytes()
    h = lock(SRC, tmp_path / "sb.json")
    assert len(h) == 64 and SRC.read_bytes() == before
    out = json.loads((tmp_path / "sb.json").read_text(encoding="utf-8"))
    assert out["status"] == "locked" and out["id"] == "fusion_351"
