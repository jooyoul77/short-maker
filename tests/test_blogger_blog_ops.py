import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import blogger_blog_ops as ops

SPEC = {"title": "테스트 글", "html": "<p>본문</p>"}


def _boom(*a, **k):
    raise AssertionError("외부 호출 금지")


def test_create_dry_run_no_driver():
    r = ops.create(SPEC, driver=_boom)
    assert r["state"] == "dry_run" and r["dry_run"]


def test_create_invalid():
    assert ops.create({"title": "", "html": "x"})["state"] == "failed"


def test_update_dry_run_and_confirm():
    assert ops.update("1234567", SPEC, "테스트 글", rows=[], driver=_boom)["state"] == "dry_run"
    assert ops.update("1234567", SPEC, "다른 제목", rows=[])["state"] == "failed"


def test_update_apply_calls_driver():
    calls = []

    def drv(pid, t, h, l):
        calls.append(pid)
        return {"state": "updated", "url": "u", "error": ""}

    r = ops.update("1234567", SPEC, "테스트 글", dry_run=False, driver=drv, rows=[])
    assert r["state"] == "updated" and calls == ["1234567"]


def test_delete_default_dry_run():
    assert ops.delete("1234567", "테스트 글", driver=_boom)["state"] == "dry_run"


def test_delete_validation():
    assert ops.delete("abc", "t")["state"] == "failed"
    assert ops.delete("1234567", " ")["state"] == "failed"


def test_delete_real_path_and_login():
    assert ops.delete("1234567", "t", dry_run=False, driver=lambda p, t: {"state": "deleted"})["state"] == "deleted"
    assert ops.delete("1234567", "t", dry_run=False, driver=lambda p, t: {"state": "needs_login"})["state"] == "needs_login"
    assert ops.delete("1234567", "t", dry_run=False, driver=_boom)["state"] == "failed"


def test_title_matches_draft_label_and_whitespace():
    t = "[TEST] 20261227 통합엔진 임시테스트"
    assert ops._title_matches("[TEST] 20261227 통합엔진 임시테스트\n초안", t)
    assert ops._title_matches("  [TEST]   20261227\n통합엔진  임시테스트  ", t)
    assert ops._title_matches("초안\n" + t + "\n2026. 12. 27.", t)
    assert not ops._title_matches("[TEST] 다른 글\n초안", t)
    assert not ops._title_matches("anything", " ")


def test_live_update_uses_api_driver_first(monkeypatch):
    from tools import blogger_blog_ops as ops
    calls = []
    monkeypatch.setattr(ops, "_api_update_driver", lambda pid, t, h: calls.append(("api", pid)) or {"state": "updated", "url": "", "error": ""})
    r = ops.update("123456789", {"title": "[TEST] T", "html": "<p>x</p>"}, "[TEST] T", dry_run=False, mode="live")
    assert r["state"] == "updated" and calls == [("api", "123456789")]


def test_api_update_driver_returns_url(monkeypatch):
    import os
    from tools import blogger_blog_ops as ops, google_official_api as g

    class _P:
        def get(self, **k):
            class R:
                def execute(self_):
                    return {"title": "[TEST] T", "url": "https://x.blogspot.com/p.html"}
            return R()

    class _S:
        def posts(self):
            return _P()
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(g, "_svc", lambda kind, service, **p: (_S(), None))
    monkeypatch.setattr(g, "blogger_update", lambda *a, **k: {"ok": True})
    r = ops._api_update_driver("123456789", "[TEST] T", "<p>x</p>")
    assert r["state"] == "updated" and r["url"].startswith("https://")
