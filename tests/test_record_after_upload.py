import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import approved_publish as ap  # noqa: E402
from tools import channel_current as cc  # noqa: E402


def _slot(tmp_path, ch):
    src = tmp_path / "p.html"
    src.write_text("x", encoding="utf-8")
    cc.set_draft(ch, source_file=src, base=tmp_path)


def test_blogger_draft_records_target_mode(tmp_path, monkeypatch):
    _slot(tmp_path, "blogger")
    monkeypatch.setattr(ap, "_blogger_post_id_by_title", lambda t, search=None: "1234567890")   # 슬러그가 아닌 숫자 글 ID
    e = {"kind": "blogger", "mode": "draft", "id": "a", "title": "[TEST] post"}
    out = {"stage": "draft_saved", "url": "https://x.blogspot.com/2026/12/test-post.html"}
    assert ap.record_after_upload(e, out, tmp_path)
    d = cc.load("blogger", tmp_path)
    assert d["state"] == "live" and d["target_mode"] == "draft" and d["post_id"] == "1234567890"


def test_youtube_private_records_visibility(tmp_path):
    _slot(tmp_path, "youtube")
    e = {"kind": "livingpick_youtube", "id": "b"}
    out = {"stage": "private_done", "url": "https://www.youtube.com/watch?v=abc_123"}
    assert ap.record_after_upload(e, out, tmp_path)
    d = cc.load("youtube", tmp_path)
    assert d["post_id"] == "abc_123" and d["target_visibility"] == "private"


def test_failed_or_no_url_or_no_slot_skipped(tmp_path):
    _slot(tmp_path, "naver_blog")
    assert not ap.record_after_upload({"kind": "naver_blog"}, {"stage": "failed", "url": "u"}, tmp_path)
    assert not ap.record_after_upload({"kind": "naver_blog"}, {"stage": "draft_saved"}, tmp_path)
    assert not ap.record_after_upload({"kind": "blogger", "mode": "draft"},
                                      {"stage": "draft_saved", "url": "https://a.com/x.html"}, tmp_path)


def test_auto_safe_update_requires_test_draft():
    from scripts import approved_publish as ap
    base = {"kind": "naver_clip_update", "expected_title": "[TEST] x", "target_mode": "draft"}
    assert ap.is_safe_auto_test(base)
    assert not ap.is_safe_auto_test({**base, "expected_title": "실제 글"})
    assert not ap.is_safe_auto_test({**base, "target_mode": None})


def test_blogger_post_id_by_title_exact_single_only():
    from scripts import approved_publish as ap
    items = [{"id": "1", "title": "[TEST] A"}, {"id": "2", "title": "[TEST] A 다른"}]
    assert ap._blogger_post_id_by_title("[TEST] A", search=lambda q: items) == "1"
    assert ap._blogger_post_id_by_title("[TEST] A", search=lambda q: items + [{"id": "3", "title": "[TEST] A"}]) == ""
    assert ap._blogger_post_id_by_title("없는 제목", search=lambda q: items) == ""


def test_clip_draft_url_from_report(tmp_path):
    import json
    from scripts import approved_publish as ap
    r = tmp_path / "r.json"
    r.write_text(json.dumps({"status": "draft_saved", "steps": [{"name": "draft", "ok": True, "url": "https://clipcreators.naver.com/web/draft/3149495"}]}), encoding="utf-8")
    assert ap._clip_draft_url_from_report({}, r).endswith("/web/draft/3149495")
    r.write_text(json.dumps({"status": "fail", "steps": []}), encoding="utf-8")
    assert ap._clip_draft_url_from_report({}, r) == ""
    assert ap._post_id_of("https://clipcreators.naver.com/web/draft/3149495") == "3149495"
