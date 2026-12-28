"""mode·spec 계약(draft|live 2개) 잠금 + error_tail 빈칸 금지 회귀."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from tools import channel_ops, mode_contract as mc  # noqa: E402
import approved_publish as ap  # noqa: E402


def test_mode_contract_values():
    assert mc.MODES == ("draft", "live")
    assert mc.check_mode("live") == "live"
    for bad in ("safe", "normal", "", None, "LIVE", "public"):
        with pytest.raises(ValueError):
            mc.check_mode(bad)


@pytest.mark.parametrize("raw,want", [("live", "live"), ("draft", "draft"), (None, "draft"), ("", "draft"),
                                       ("safe", "draft"), ("normal", "draft")])
def test_publish_mode_mapping(raw, want):
    e = {} if raw is None else {"mode": raw}
    assert mc.publish_mode(e) == want


def test_publish_mode_rejects_unknown():
    with pytest.raises(ValueError):
        mc.publish_mode({"mode": "bogus"})


@pytest.mark.parametrize("ch", list(channel_ops.REGISTRY))
def test_dispatch_rejects_non_contract_mode(ch):
    for bad in ("safe", "public"):
        r = channel_ops.dispatch(ch, "create", {"spec": {"title": "t", "video": "v"}}, mode=bad)
        assert r["ok"] is False and "mode" in r["error"]


def _entry(**kw):
    return {"id": "naver_blog_update_x", "kind": "naver_blog_update", "post_id": "1", "expected_title": "T",
            "spec": {"title": "T"}, **kw}


@pytest.mark.parametrize("raw,want", [("live", "live"), ("safe", "draft"), (None, "draft")])
def test_exec_channel_passes_only_contract_mode(tmp_path, raw, want):
    seen = {}

    def fake(ch, action, payload, title, dry_run=True, mode=None):
        seen["mode"] = mode
        return {"ok": True, "state": "ok", "url": "u"}
    e = _entry(**({} if raw is None else {"mode": raw}))
    rec = ap.exec_channel(e, dispatch=fake, runs_dir=tmp_path)
    assert rec["stage"] == "updated" and seen["mode"] == want


def test_exec_channel_bad_mode_never_dispatches(tmp_path):
    called = []
    rec = ap.exec_channel(_entry(mode="bogus"), dispatch=lambda *a, **k: called.append(1) or {"ok": True},
                          runs_dir=tmp_path)
    assert not called and rec["stage"] == "failed" and rec["error_tail"].strip()


def test_error_tail_never_empty(tmp_path):
    rec = ap.exec_channel(_entry(), dispatch=lambda *a, **k: {"ok": False}, runs_dir=tmp_path)
    assert rec["stage"] == "failed" and rec["error_tail"].strip()
    assert "naver_blog" in rec["error_tail"]


def test_failure_logged_with_cause(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "BASE", tmp_path)
    ap.exec_channel(_entry(), dispatch=lambda *a, **k: {"ok": False, "error": "boom"}, runs_dir=tmp_path / "r",
                    screenshot=lambda: str(tmp_path / "s.png"))
    import json
    line = json.loads((tmp_path / "failures.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert line["id"] == "naver_blog_update_x" and "boom" in line["cause"] and line["screenshot"].endswith("s.png")
