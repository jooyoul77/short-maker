import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import approved_publish as ap  # noqa: E402


def _clip(**kw):
    e = {"id": "c1", "kind": "naver_clip_upload", "mode": "draft", "title": "[TEST] x", "spec": {"title": "[TEST] x"}}
    return {**e, **kw}


def test_safe_test_auto_runs(tmp_path):
    assert ap.is_safe_auto_test(_clip())
    assert ap.is_safe_auto_test({"kind": "blogger", "mode": "draft", "title": "[TEST] b"})
    assert ap.is_safe_auto_test({"kind": "blogger_delete", "expected_title": "[TEST] b", "target_mode": "draft"})
    rec = ap.approve_auto_test(_clip(), approvals_dir=tmp_path)
    assert rec["via"] == "auto_test"


@pytest.mark.parametrize("e", [
    _clip(mode="live"), _clip(mode=None), {"kind": "blogger", "title": "[TEST] b", "mode": "live"},
    {"kind": "econ_youtube", "title": "[TEST] y", "visibility_first": "unlisted"},
    {"kind": "econ_youtube", "title": "[TEST] y", "visibility_first": "public"},
    {"kind": "youtube_visibility", "title": "[TEST] y", "visibility": "private"},
    {"kind": "blogger_delete", "expected_title": "[TEST] b", "target_mode": "live"},
    {"kind": "blogger_delete", "expected_title": "실글", "target_mode": "draft"},
])
def test_live_never_auto_runs(e, tmp_path):
    assert not ap.is_safe_auto_test(e)
    with pytest.raises(PermissionError):
        ap.approve_auto_test({"id": "x", **e}, approvals_dir=tmp_path)


def test_real_title_never_auto_runs():
    assert not ap.is_safe_auto_test(_clip(title="실제 제목", spec={"title": "실제 제목"}))
    assert not ap.is_safe_auto_test(_clip(spec={"title": "실제 제목"}))
    assert not ap.is_safe_auto_test(_clip(title="x [TEST]"))


# ── 공개 [TEST] 글 수정·삭제 자동 승인(게시는 1탭 유지) ──
@pytest.fixture
def reg(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "TEST_TARGETS", tmp_path / "test_targets.json")
    return tmp_path


def test_registered_public_test_post_update_delete_are_auto(reg):
    ap.register_test_target("blogger", "111", "[TEST] 공개글")
    ap.register_test_target("naver_blog", "222", "[TEST] 공개글")
    ap.register_test_target("youtube", "yt1", "[TEST] 공개글")
    assert ap.is_safe_auto_test({"kind": "blogger_delete", "post_id": "111", "expected_title": "[TEST] 공개글"})
    assert ap.is_safe_auto_test({"kind": "blogger_update", "post_id": "111", "expected_title": "[TEST] 공개글"})
    assert ap.is_safe_auto_test({"kind": "naver_blog_delete", "post_id": "222", "expected_title": "[TEST] 공개글"})
    assert ap.is_safe_auto_test({"kind": "naver_blog_update", "post_id": "222", "expected_title": "[TEST] 공개글"})
    assert ap.is_safe_auto_test({"kind": "youtube_delete", "post_id": "yt1", "expected_title": "[TEST] 공개글"})


def test_unregistered_or_mismatched_stays_one_tap(reg):
    ap.register_test_target("blogger", "111", "[TEST] 공개글")
    assert not ap.is_safe_auto_test({"kind": "blogger_delete", "post_id": "999", "expected_title": "[TEST] 공개글"})   # 미등록 ID
    assert not ap.is_safe_auto_test({"kind": "blogger_delete", "post_id": "111", "expected_title": "[TEST] 다른 제목"})  # 제목 불일치
    assert not ap.is_safe_auto_test({"kind": "naver_blog_delete", "post_id": "111", "expected_title": "[TEST] 공개글"})  # 다른 채널
    assert not ap.is_safe_auto_test({"kind": "blogger_delete", "post_id": "", "expected_title": "[TEST] 공개글"})
    ap.register_test_target("blogger", "555", "실제 글")   # 등록돼도 [TEST] 접두가 아니면 거부
    assert not ap.is_safe_auto_test({"kind": "blogger_delete", "post_id": "555", "expected_title": "실제 글"})


def test_public_publish_auto_only_for_test_assets(reg):
    ta = str(ap.BASE / "test_assets" / "x" / "m.html")
    assert ap.is_safe_auto_test({"kind": "blogger", "mode": "live", "title": "[TEST] 공개글", "manuscript_html": ta})
    assert ap.is_safe_auto_test({"kind": "naver_blog", "mode": "safe", "title": "[TEST] 공개글", "draft": ta})
    # 실제 원고(경로가 test_assets 밖)는 [TEST] 제목이어도 1탭
    assert not ap.is_safe_auto_test({"kind": "blogger", "mode": "live", "title": "[TEST] 공개글", "manuscript_html": "D:/real/m.html"})
    assert not ap.is_safe_auto_test({"kind": "naver_blog", "title": "[TEST] 공개글", "draft": "D:/real/d.md"})
    # [TEST] 접두가 아니면 test_assets 안이어도 1탭, 경로가 없어도 1탭
    assert not ap.is_safe_auto_test({"kind": "blogger", "title": "실제 제목", "manuscript_html": ta})
    assert not ap.is_safe_auto_test({"kind": "blogger", "title": "[TEST] 공개글"})
    # 경로 우회(.. 로 test_assets 탈출) 차단
    assert not ap.is_safe_auto_test({"kind": "blogger", "title": "[TEST] 공개글",
                                     "manuscript_html": str(ap.BASE / "test_assets" / ".." / ".." / "x.html")})


def test_record_after_upload_registers_only_test_titles(reg, monkeypatch):
    monkeypatch.setattr("tools.channel_current.record_live", lambda *a, **k: None)
    ok = ap.record_after_upload({"kind": "naver_blog", "title": "[TEST] 글", "mode": "live"},
                                {"stage": "published", "url": "https://blog.naver.com/x/224534000001"})
    assert ok and ap.is_registered_test_target("naver_blog", "224534000001", "[TEST] 글")
    ap.record_after_upload({"kind": "naver_blog", "title": "실제 글", "mode": "live"},
                           {"stage": "published", "url": "https://blog.naver.com/x/224534000002"})
    assert not ap.is_registered_test_target("naver_blog", "224534000002", "실제 글")


def test_blogger_slug_url_resolves_numeric_post_id_by_title(reg, monkeypatch):
    monkeypatch.setattr("tools.channel_current.record_live", lambda *a, **k: None)
    monkeypatch.setattr(ap, "_blogger_post_id_by_title", lambda t, search=None: "4564502747516447240")
    monkeypatch.setattr(ap, "_blogger_blog_id", lambda: "2180946524880148733")
    e = {"kind": "blogger", "title": "[TEST] 글", "mode": "live"}
    assert ap.record_after_upload(e, {"stage": "published", "url": "https://x.blogspot.com/2026/12/test-3-e2e_01972610385.html"})
    assert ap.is_registered_test_target("blogger", "4564502747516447240", "[TEST] 글")
    assert not ap.is_registered_test_target("blogger", "test-3-e2e_01972610385", "[TEST] 글")   # 슬러그는 ID 로 등록 안 함
    # 제목 조회 실패(0개·중복)면 잘못된 ID 를 기록하지 않는다
    monkeypatch.setattr(ap, "_blogger_post_id_by_title", lambda t, search=None: "")
    assert not ap.record_after_upload(e, {"stage": "published", "url": "https://x.blogspot.com/2026/12/test-3-e2e_01972610385.html"})


def test_youtube_update_enqueue_and_auto_for_registered(reg, tmp_path):
    ap.register_test_target("youtube", "yt1", "[TEST] 영상")
    e, p = ap.enqueue("youtube_update", post_id="yt1", expected_title="[TEST] 영상",
                      spec={"channel": "숫자로 읽는 세상", "description": "수정"}, queue_dir=tmp_path)
    assert e and not p and e["kind"] == "youtube_update"
    assert ap.is_safe_auto_test(e)
    e2, _ = ap.enqueue("youtube_update", post_id="other", expected_title="[TEST] 영상",
                       spec={"description": "x"}, queue_dir=tmp_path)
    assert not ap.is_safe_auto_test(e2)   # 미등록 ID 는 1탭


def test_clip_public_auto_only_for_test_assets_video():
    ta = ap.BASE / "test_assets" / "d.mp4"
    live = _clip(mode="live", title="[TEST] x", video=str(ta))
    assert ap.is_safe_auto_test(live)
    assert not ap.is_safe_auto_test({**live, "video": str(ap.BASE / "elsewhere" / "d.mp4")})
    assert not ap.is_safe_auto_test({**live, "video": str(ap.BASE / "test_assets" / ".." / "x.mp4")})
    assert not ap.is_safe_auto_test({**live, "title": "실제 제목"})


def test_clip_live_enqueue_requires_test_title_and_first_line(tmp_path):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    e, pr = ap.enqueue("naver_clip_upload", video=str(v), title="[TEST] a", mode="live",
                           spec={"description": "실제 설명"}, queue_dir=tmp_path / "q")
    assert e is None and pr
    e, pr = ap.enqueue("naver_clip_upload", video=str(v), title="실제", mode="live",
                           spec={"description": "[TEST] 설명"}, queue_dir=tmp_path / "q")
    assert e is None and pr
    e, pr = ap.enqueue("naver_clip_upload", video=str(v), title="[TEST] a", mode="live",
                           spec={"description": "[TEST] 설명\n둘째 줄"}, queue_dir=tmp_path / "q")
    assert e["mode"] == "live" and e["title"] == "[TEST] 설명" and not pr


def test_channel_ops_clip_live_guard():
    from tools import channel_ops as co
    assert co._clip_live_ok("create", {"title": "[TEST] a", "description": "[TEST] b"}, "[TEST] b") is None
    assert co._clip_live_ok("create", {"title": "a", "description": "[TEST] b"}, "") is not None
    assert co._clip_live_ok("delete", {}, "실제 클립") is not None
    assert co._clip_live_ok("update", {"description": "실제"}, "[TEST] b") is not None
    assert co._clip_live_ok("delete", {}, "[TEST] b") is None
    r = co.dispatch("naver_clip", "delete", {"post_id": "x"}, "실제 클립", dry_run=False, mode="live")
    assert r["state"] == "blocked"
