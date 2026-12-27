import pytest

from tools import naver_blog_ops as ops

SPEC = {"title": "테스트 제목", "body": "본문 한 줄입니다.", "category_no": 14, "tags": ["테스트"]}


@pytest.fixture(autouse=True)
def _no_qa(monkeypatch):
    # 원고 QA 게이트(사진·링크·태그)는 naver_blog_poster 소관 — 여기선 래퍼 동작만 검증
    monkeypatch.setattr(ops.nbp, "validate_post", lambda post: [])


def test_qa_gate_still_enforced(monkeypatch):
    monkeypatch.setattr(ops.nbp, "validate_post", lambda post: ["QA FAIL"])
    with pytest.raises(ValueError):
        ops.create(SPEC)


class FakePage:
    pass


def test_dry_run_default_no_browser(monkeypatch):
    monkeypatch.setattr(ops, "_session", lambda *a, **k: pytest.fail("브라우저 열림"))
    assert ops.create(SPEC)["dry_run"] is True
    assert ops.update("123456789", SPEC, "테스트 제목")["ok"] is True
    assert ops.delete("123456789", "테스트 제목")["action"] == "delete"


@pytest.mark.parametrize("bad", ["", " 제목", "제목 "])
def test_confirm_title_required(bad):
    with pytest.raises(ValueError):
        ops.delete("123456789", bad)
    with pytest.raises(ValueError):
        ops.update("123456789", SPEC, bad)


def test_bad_post_id():
    with pytest.raises(ValueError):
        ops.delete("12", "제목")


def test_create_blocks_url_null():
    r = ops.create(SPEC, dry_run=False, mode="live", runner=lambda p: {"ok": True, "url": None, "status": "publish_clicked"})
    assert r["ok"] is False and r["reason"] == "missing_url"


def test_create_ok_with_logno_url():
    url = "https://blog.naver.com/ohjooyoul/223456789012"
    r = ops.create(SPEC, dry_run=False, mode="live", runner=lambda p: {"ok": True, "url": url, "status": "published"})
    assert r["ok"] is True and r["url"] == url


def test_delete_title_exact_guard(monkeypatch):
    calls = []

    def fake_delete(page, blog, nos, dry=False, expect_title=""):
        calls.append(dry)
        return {"ok": True, "items": [{"status": "located", "title": "테스트 제목 뒤에 더 붙음"}]}

    monkeypatch.setattr(ops.nbp, "delete_posts", fake_delete)
    r = ops.delete("123456789", "테스트 제목", dry_run=False, page_fn=lambda f: f(FakePage()))
    assert r["ok"] is False and r["status"] == "title_mismatch"
    assert calls == [True]  # 실삭제 호출 없음


def test_delete_exact_match_deletes(monkeypatch):
    calls = []

    def fake_delete(page, blog, nos, dry=False, expect_title=""):
        calls.append(dry)
        st = "located" if dry else "deleted"
        return {"ok": True, "items": [{"status": st, "title": "테스트 제목"}]}

    monkeypatch.setattr(ops.nbp, "delete_posts", fake_delete)
    r = ops.delete("123456789", "테스트 제목", dry_run=False, page_fn=lambda f: f(FakePage()))
    assert r["ok"] is True and calls == [True, False]


def _fake_editor(monkeypatch):
    calls = {"publish": 0, "save_draft": 0}

    class El:
        def inner_text(self): return "테스트 제목"
        def click(self): pass

    class Pg:
        keyboard = type("K", (), {"press": lambda s, k: None})()
        def goto(self, *a, **k): pass
        def wait_for_timeout(self, *a): pass

    n = ops.nbp
    monkeypatch.setattr(n, "check_login", lambda p: None)
    monkeypatch.setattr(n, "editor_frame", lambda p: object())
    monkeypatch.setattr(n, "close_popups", lambda f: None)
    monkeypatch.setattr(n, "first_visible", lambda *a, **k: El())
    monkeypatch.setattr(n, "build_blocks", lambda post: [])
    monkeypatch.setattr(n, "publish", lambda *a, **k: calls.__setitem__("publish", calls["publish"] + 1) or {"url": "x"})
    monkeypatch.setattr(n, "save_draft", lambda *a, **k: calls.__setitem__("save_draft", calls["save_draft"] + 1))
    return calls, Pg()


def test_update_draft_never_publishes(monkeypatch):
    calls, pg = _fake_editor(monkeypatch)
    r = ops.update("123456789", SPEC, "테스트 제목", dry_run=False, page_fn=lambda f: f(pg))
    assert calls == {"publish": 0, "save_draft": 1}
    assert r["ok"] is True and r["status"] == "draft_saved"


def test_update_live_publishes(monkeypatch):
    calls, pg = _fake_editor(monkeypatch)
    ops.update("123456789", SPEC, "테스트 제목", dry_run=False, mode="live", page_fn=lambda f: f(pg))
    assert calls == {"publish": 1, "save_draft": 0}
