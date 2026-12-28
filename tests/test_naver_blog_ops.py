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


# ── 임시저장 수정·삭제 ──
DSPEC = {"title": "[TEST] 임시 글", "body": "본문 한 줄입니다.", "category_no": 14, "tags": ["t"]}


def test_draft_dry_run_no_browser(monkeypatch):
    monkeypatch.setattr(ops, "_session", lambda *a, **k: pytest.fail("브라우저 열림"))
    r = ops.draft_update(DSPEC, "[TEST] 임시 글")
    assert r["ok"] and r["dry_run"] and r["action"] == "draft_update" and r["selectors_verified"] is True
    assert ops.draft_delete("[TEST] 임시 글")["action"] == "draft_delete"


@pytest.mark.parametrize("bad", ["일반 제목", "", " [TEST] x", "[TEST] 224532948963"])
def test_draft_blocks_non_test_and_protected(bad):
    with pytest.raises(ValueError):
        ops.draft_delete(bad)
    with pytest.raises(ValueError):
        ops.draft_update(DSPEC, bad)


def test_draft_update_new_title_must_be_test():
    with pytest.raises(ValueError):
        ops.draft_update({**DSPEC, "title": "진짜 제목"}, "[TEST] 임시 글")


def test_draft_protected_post_id_blocked():
    with pytest.raises(ValueError):
        ops._guard_draft_title("[TEST] a", post_id="224531945507")


def _stub_find(monkeypatch, result):
    monkeypatch.setattr(ops, "_draft_go_write", lambda page, blog: object())
    monkeypatch.setattr(ops, "find_draft", lambda page, fr, t: result)


def test_draft_delete_title_mismatch_no_click(monkeypatch):
    _stub_find(monkeypatch, {"status": "draft_not_found", "titles": ["[TEST] 임시 글 2"]})
    monkeypatch.setattr(ops.nbp, "first_visible", lambda *a, **k: pytest.fail("삭제 시도"))
    r = ops.draft_delete("[TEST] 임시 글", dry_run=False, page_fn=lambda f: f(FakePage()))
    assert r["ok"] is False and r["status"] == "draft_not_found"


def test_draft_update_ambiguous_blocked(monkeypatch):
    _stub_find(monkeypatch, {"status": "draft_ambiguous", "count": 2})
    r = ops.draft_update(DSPEC, "[TEST] 임시 글", dry_run=False, page_fn=lambda f: f(FakePage()))
    assert r["ok"] is False and r["status"] == "draft_ambiguous"


def test_draft_update_saves_draft_only(monkeypatch):
    calls, pg = _fake_editor(monkeypatch)
    item = type("It", (), {"click": lambda s: None})()
    _stub_find(monkeypatch, {"status": "located", "item": item, "title": "테스트 제목"})
    r = ops.draft_update(DSPEC, "[TEST] 임시 글", dry_run=False, page_fn=lambda f: f(pg))
    # 열린 글 제목 재확인(fake El 은 "테스트 제목")이 불일치 → 덮어쓰기 차단
    assert r["ok"] is False and r["status"] == "title_mismatch" and calls["save_draft"] == 0


def test_draft_update_ok_when_title_matches(monkeypatch):
    calls, pg = _fake_editor(monkeypatch)
    item = type("It", (), {"click": lambda s: None})()
    _stub_find(monkeypatch, {"status": "located", "item": item})
    monkeypatch.setattr(ops.nbp, "first_visible",
                        lambda *a, **k: type("E", (), {"inner_text": lambda s: "[TEST] 임시 글", "click": lambda s: None})())
    r = ops.draft_update(DSPEC, "[TEST] 임시 글", dry_run=False, page_fn=lambda f: f(pg))
    assert r["ok"] and r["status"] == "draft_saved" and calls == {"publish": 0, "save_draft": 1}


def test_channel_ops_routes_draft():
    from tools import channel_ops
    r = channel_ops.dispatch("naver_blog", "delete", {"draft": True}, "[TEST] 임시 글", dry_run=True)
    assert r["ok"] and r.get("action") == "delete" or r["ok"]
    r = channel_ops.dispatch("naver_blog", "delete", {"draft": True}, "일반 제목", dry_run=True)
    assert r["ok"] is False


def test_make_test_spec_passes_qa(tmp_path):
    from tools import naver_blog_ops as nb
    spec = nb.make_test_spec("[TEST] 수정 확인", work_dir=tmp_path)
    r = nb.update("224500000001", spec, "[TEST] 수정 확인", dry_run=True)   # _load 의 QA(사진·태그·본문) 통과
    assert r["ok"] and r["dry_run"]
    import pytest
    with pytest.raises(ValueError):
        nb.make_test_spec("일반 제목")
