"""approved_publish 공식 API 연결 + 삭제 target_mode 자동 채움(네트워크 불필요)."""
from pathlib import Path

from scripts import approved_publish as ap
from tools import channel_current as cc


class _Api:
    def __init__(self, res):
        self.res, self.calls = res, []

    def blogger_insert(self, blog_id, title, html, is_draft=True, **kw):
        self.calls.append((blog_id, title, is_draft))
        if isinstance(self.res, Exception):
            raise self.res
        return self.res


def test_blogger_api_draft_ok():
    api = _Api({"ok": True, "status": "draft", "url": "u"})
    r = ap._blogger_api_publish("[TEST] t", "<p>x</p>", True, api=api, blog_id="1")
    assert r["state"] == "draft_saved" and api.calls == [("1", "[TEST] t", True)]


def test_blogger_api_needs_oauth_falls_back():
    assert ap._blogger_api_publish("t", "h", True, api=_Api({"ok": False, "status": "needs_oauth"}), blog_id="1") is None
    assert ap._blogger_api_publish("t", "h", True, api=_Api(RuntimeError("x")), blog_id="1") is None


def test_blogger_api_blocked_never_falls_back():
    r = ap._blogger_api_publish("t", "h", False, api=_Api({"ok": False, "status": "blocked", "reason": "중복"}), blog_id="1")
    assert r["state"] == "failed"


def test_youtube_api_only_livingpick_and_skipped_in_pytest():
    assert ap._youtube_api_upload({"kind": "econ_youtube"}, api=object()) is None
    assert ap._youtube_api_upload({"kind": "livingpick_youtube"}) is None  # pytest 중 실API 차단


def test_delete_target_fill_roundtrip(tmp_path):
    src = tmp_path / "a.md"
    src.write_text("x", encoding="utf-8")
    cc.set_draft("naver_clip", source_file=src, base=tmp_path)
    cc.record_live("naver_clip", "3145242", "http://u", tmp_path, target_mode="draft")
    t = cc.delete_target("naver_clip", tmp_path)
    e, errs = ap.enqueue("naver_clip_delete", post_id=t["post_id"], expected_title="[TEST] x",
                         target_mode=t["target_mode"], target_visibility=t["target_visibility"], queue_dir=tmp_path / "q")
    assert not errs and e["target_mode"] == "draft" and ap.is_safe_auto_test(e)


def test_delete_without_marker_or_live_stays_one_tap(tmp_path):
    for tm in (None, "live"):
        e, _ = ap.enqueue("blogger_delete", post_id="abc", expected_title="[TEST] x", target_mode=tm, queue_dir=tmp_path)
        assert not ap.is_safe_auto_test(e)
