# -*- coding: utf-8 -*-
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pin_retry as pr  # noqa: E402


def _rep(d, ep, **kw):
    p = d / f"{ep}_upload_report.json"
    p.write_text(json.dumps({"status": "published_pin_failed", "url": "u", "channel": "c", **kw}, ensure_ascii=False), encoding="utf-8")
    return p


def test_scan_picks_only_pin_failed(tmp_path):
    _rep(tmp_path, "a")
    _rep(tmp_path, "b", status="published")
    _rep(tmp_path, "c", status="published_pin_unverified")
    assert [r["episode"] for r in pr.scan(14, tmp_path)] == ["a", "c"] or {r["episode"] for r in pr.scan(14, tmp_path)} == {"a", "c"}


def test_done_items_flagged(tmp_path):
    _rep(tmp_path, "a", pin_fix={"result": "pinned_ok"})
    _rep(tmp_path, "b", pin_fix={"result": "failed"})
    d = {r["episode"]: r["done"] for r in pr.scan(14, tmp_path)}
    assert d == {"a": True, "b": False}


def test_append_preserves_status(tmp_path):
    p = _rep(tmp_path, "a", extra=1)
    pr.append_pin_fix(p, "already_pinned", "ok")
    rep = json.loads(p.read_text(encoding="utf-8"))
    assert rep["status"] == "published_pin_failed" and rep["extra"] == 1 and rep["pin_fix"]["result"] == "already_pinned"
    assert not p.with_suffix(".json.tmp").exists()
