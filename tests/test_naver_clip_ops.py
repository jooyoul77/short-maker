"""네이버 클립 임시저장 수정·삭제(channel_ops 연결) — 브라우저 없이 가짜 page 로 검증."""
import pytest

from studio.uploaders import naver_clip_uploader as ncu
from tools import channel_ops as co

TITLE = "테스트 클립 제목"


class Loc:
    def __init__(self, val=""):
        self.val, self.filled = val, None

    def input_value(self):
        return self.val

    def fill(self, t):
        self.filled = t


class Page:
    def __init__(self, desc=TITLE + "\n\n본문", url="https://clipcreators.naver.com/web/draft/abc123", marked="ok"):
        self.url, self.loc, self.marked, self.clicks = url, Loc(desc), marked, []
        self.keyboard = type("K", (), {"press": lambda s, k: None})()

    def goto(self, *a, **k):
        pass

    def wait_for_timeout(self, ms):
        pass

    def evaluate(self, js, arg=None):
        return self.marked


@pytest.fixture
def fake(monkeypatch):
    s = {"calls": []}
    monkeypatch.setattr(ncu, "classify_now", lambda p: s.get("cls", "ok"))
    monkeypatch.setattr(ncu, "close_popups", lambda p: 0)
    monkeypatch.setattr(ncu, "find", lambda p, k, rep, t=4.0: p.loc if k == "description" else None)
    monkeypatch.setattr(ncu, "read_contents", lambda p, rep, tag: {"lines": ["x"]})
    monkeypatch.setattr(ncu, "safe_click", lambda loc, **k: s["calls"].append("click"))
    monkeypatch.setattr(ncu, "click_text", lambda *a, **k: s["calls"].append("menu_delete"))
    monkeypatch.setattr(ncu, "_confirm_delete_dialog", lambda p, rep, out: {**out, "deleted": True})
    monkeypatch.setattr(ncu, "set_ai_use", lambda p, w, rep: (True, {}))
    monkeypatch.setattr(ncu, "fill_description", lambda p, t, rep: (p.loc.fill(t), (True, {}))[1])
    monkeypatch.setattr(ncu, "click_draft", lambda p, rep: (s["calls"].append("draft") or True, {}))
    page_cls = Page

    class P(page_cls):
        def locator(self, sel):
            return type("L", (), {"first": object()})()
    s["P"] = P
    return s


def test_draft_id_only_draft():
    assert ncu.draft_id_of("abc123") == "abc123"
    assert ncu.draft_id_of("https://clipcreators.naver.com/web/draft/abc-123?x=1") == "abc-123"
    for bad in ("", None, "https://clipcreators.naver.com/web/contents/555", "a/b"):
        with pytest.raises(ncu.ClipError):
            ncu.draft_id_of(bad)


def test_update_saves_draft_only(fake):
    p = fake["P"]()
    r = ncu.update_draft(p, "abc123", {"title": "새 제목", "description": "새 설명", "ai_use": True}, TITLE)
    assert r["ok"] and r["status"] == "draft_saved" and "draft" in fake["calls"]
    assert p.loc.filled.startswith("새 제목")


def test_update_title_mismatch_touches_nothing(fake):
    p = fake["P"](desc="다른 제목\n본문")
    r = ncu.update_draft(p, "abc123", {"title": "x"}, TITLE)
    assert r["ok"] is False and r["status"] == "title_mismatch"
    assert p.loc.filled is None and fake["calls"] == []


def test_not_draft_url_blocked(fake):
    p = fake["P"](url="https://clipcreators.naver.com/web/contents/555")
    assert ncu.delete_draft(p, "abc123", TITLE)["status"] == "not_a_draft"
    assert fake["calls"] == []


def test_delete_ok(fake):
    r = ncu.delete_draft(fake["P"](), "abc123", TITLE)
    assert r["ok"] and r["status"] == "deleted" and fake["calls"] == ["click", "menu_delete"]


@pytest.mark.parametrize("mark", ["not-draft", "duplicate", "ambiguous", "not-found"])
def test_delete_refuses_public_or_ambiguous_rows(fake, mark):
    r = ncu.delete_draft(fake["P"](marked=mark), "abc123", TITLE)
    assert r["ok"] is False and fake["calls"] == []


def test_needs_login_stops(fake):
    fake["cls"] = "needs_login"
    assert ncu.delete_draft(fake["P"](), "abc123", TITLE)["status"] == "needs_login"


def test_dispatch_wiring(monkeypatch):
    seen = []
    monkeypatch.setattr(ncu, "run_with_page", lambda fn, **k: seen.append(fn) or {"ok": True, "status": "deleted"})
    r = co.dispatch("naver_clip", "delete", {"post_id": "abc123"}, confirm_title=TITLE, dry_run=False)
    assert r["ok"] and r["state"] == "done" and seen
    # 가드: confirm_title 없음 / 공개 클립 주소 / dry_run 은 브라우저 0회
    assert co.dispatch("naver_clip", "delete", {"post_id": "abc123"}, confirm_title="", dry_run=False)["state"] == "blocked"
    bad = co.dispatch("naver_clip", "delete", {"post_id": "https://clipcreators.naver.com/web/contents/5"},
                      confirm_title=TITLE, dry_run=False)
    assert bad["ok"] is False and len(seen) == 1
    assert co.dispatch("naver_clip", "update", {"post_id": "abc123", "spec": {}}, confirm_title=TITLE)["state"] == "dry_run"
    assert len(seen) == 1


def test_dispatch_login_state(monkeypatch):
    monkeypatch.setattr(ncu, "run_with_page", lambda fn, **k: {"ok": False, "status": "needs_login"})
    r = co.dispatch("naver_clip", "update", {"post_id": "abc123", "spec": {}}, confirm_title=TITLE, dry_run=False)
    assert r["ok"] is False and r["state"] == "needs_login"


def test_dump_drafts_readonly(fake, monkeypatch):
    monkeypatch.setattr(ncu, "dump_page", lambda p, rep, stage="page": {})
    r = ncu.dump_drafts(fake["P"](), TITLE, open_menu=True)
    assert r["ok"] and r["row_match"] == "ok"
    assert fake["calls"] == ["click"]  # 행 메뉴 버튼만 열고 '삭제' 등 항목은 누르지 않는다


def test_dump_drafts_needs_login(fake):
    fake["cls"] = "needs_login"
    assert ncu.dump_drafts(fake["P"]())["status"] == "needs_login"
