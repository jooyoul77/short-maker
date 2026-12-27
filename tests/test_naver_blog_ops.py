import pytest

from tools import naver_blog_ops as ops

SPEC = {"title": "테스트 제목", "body": "본문 한 줄입니다."}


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
