import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools", ROOT / "scripts"):
    sys.path.insert(0, str(p))
from tools import channel_current as cc  # noqa: E402
from tools import publish_precheck as pp  # noqa: E402
from tools import tg_three_word as tw  # noqa: E402
import approved_publish as ap  # noqa: E402
import telegram_bridge as tb  # noqa: E402


def _slot(tmp_path, ch="naver_blog", preview=True, live=False):
    src = tmp_path / "post.html"
    src.write_text("<title>제목A</title><p>x</p>", encoding="utf-8")
    b = tmp_path / "c"
    cc.set_draft(ch, source_file=src, base=b)
    if preview:
        cc.mark_previewed(ch, base=b)
    if live:
        cc.record_live(ch, "123456789", "https://x/1", base=b)
    return b


def test_parse():
    assert tw.parse("올려") == ("publish", None)
    assert tw.parse("올려줘!") == ("publish", None)
    assert tw.parse("시안 다시") == ("redo", None)
    assert tw.parse("수정해 줘") == ("redo", None)
    assert tw.parse("올린 거 삭제해 줘") == ("delete", None)
    assert tw.parse("블로거 지워 줘") == ("delete", "blogger")
    assert tw.parse("이거 올려서 확인해봐") is None


def test_publish_blocked_without_preview(tmp_path):
    b, out = _slot(tmp_path, preview=False), []
    r = tw.handle("올려", out.append, base=b, enqueue=lambda *a, **k: 1 / 0)
    assert r == "blocked" and out[0].startswith("🚫 전송 차단")


def test_publish_sends_buttons_only(tmp_path):
    b, out, calls = _slot(tmp_path), [], []
    enq = lambda kind, **k: ({"id": "e1", "kind": kind}, [])
    sp = lambda only, entries: calls.append((only, entries)) or ["e1"]
    assert tw.handle("올려줘", out.append, base=b, enqueue=enq, send_pending=sp) == "buttons"
    assert calls[0][0] == "e1" and "1탭" in out[0]
    assert cc.load("naver_blog", b)["state"] == "draft"  # 자동 공개 없음


def test_delete_builds_confirm_entry(tmp_path):
    b, out, seen = _slot(tmp_path, live=True), [], {}
    enq = lambda kind, **k: seen.update(kind=kind, **k) or ({"id": "d1"}, [])
    assert tw.handle("지워 줘", out.append, base=b, enqueue=enq, send_pending=lambda o, e: [o]) == "buttons"
    assert seen["kind"] == "naver_blog_delete" and seen["post_id"] == "123456789" and seen["expected_title"] == "제목A"
    assert cc.load("naver_blog", b)["state"] == "live"  # 자동 삭제 없음


def test_delete_without_live_blocked(tmp_path):
    b, out = _slot(tmp_path), []
    assert tw.handle("지워 줘", out.append, base=b) == "blocked" and "올린 글 없음" in out[0]


def test_redo_registers_task(tmp_path):
    b, out, saved = _slot(tmp_path), [], []
    assert tw.handle("시안 다시", out.append, saved.append, base=b) == "redo"
    assert "refresh_draft" in saved[0] and "금지" in saved[0]


def test_bridge_routes_three_word(monkeypatch):
    got = []
    monkeypatch.setattr(tb.tw3, "handle", lambda t, r, s=None, **k: got.append(t))
    out = []
    r = tb.handle_update({"message": {"chat": {"id": 1}, "text": "올려"}}, "1", out.append,
                         save=lambda *a: 1 / 0)
    assert r == "three_word" and got == ["올려"]


def test_default_validator_wired_blocks(tmp_path, monkeypatch):
    seen = []
    from tools import naver_blog_ops
    monkeypatch.setattr(naver_blog_ops, "_load", lambda s: (seen.append(s), (_ for _ in ()).throw(ValueError("원고 오류: 본문 짧음")))[1])
    r = pp.precheck({"id": "e", "kind": "naver_blog", "draft": "d.json", "mode": "live"}, base=tmp_path / "c")
    assert seen == ["d.json"] and not r["ok"] and "본문 짧음" in " ".join(r["problems"])


def test_default_screenshot_none_without_display():
    assert ap.default_screenshot() is None  # pytest 중엔 캡처 안 함 → null fallback


def test_youtube_publish_enqueues_econ_buttons_only(tmp_path):
    b, out, seen = _slot(tmp_path, ch="youtube"), [], {}
    enq = lambda kind, **k: seen.update(kind=kind, **k) or ({"id": "y1"}, [])
    assert tw.handle("유튜브 올려", out.append, base=b, enqueue=enq, send_pending=lambda o, e: [o]) == "buttons"
    assert seen["kind"] == "econ_youtube" and seen["meta"].endswith("_meta.txt")
    assert cc.load("youtube", b)["state"] == "draft"


def test_naver_clip_publish_blocks_on_enqueue_error(tmp_path):
    b, out = _slot(tmp_path, ch="naver_clip"), []
    assert tw.handle("클립 올려", out.append, base=b, enqueue=lambda *a, **k: (None, ["큐 없음"])) == "blocked"
    assert out[0].startswith("🚫 전송 차단")


def test_naver_clip_publish_sends_upload_button(tmp_path):
    b, out, seen = _slot(tmp_path, ch="naver_clip"), [], {}
    enq = lambda k, **kw: seen.update(kind=k, **kw) or ({"id": "u1", "kind": k}, [])
    assert tw.handle("올려", out.append, base=b, enqueue=enq, send_pending=lambda o, e: [o]) == "buttons"
    assert seen["kind"] == "naver_clip_upload" and seen["title"] == "제목A" and seen["video"].endswith("post.html")
    assert cc.load("naver_clip", b)["state"] == "draft"  # 자동 공개 없음


def test_clip_upload_entry_and_exec_draft_only(tmp_path):
    v = tmp_path / "c.mp4"
    v.write_bytes(b"x")
    e, errs = ap.enqueue("naver_clip_upload", video=str(v), title="클립A", queue_dir=tmp_path / "q")
    assert not errs and e["mode"] == "draft" and ap.plan_lines(e)[0].startswith("[계획] 네이버 클립 임시저장")
    assert ap.enqueue("naver_clip_upload", video=str(v), title="", queue_dir=tmp_path / "q")[0] is None
    seen = {}
    d = lambda ch, act, pl, ct, dry_run, mode: seen.update(a=(ch, act, mode, dry_run)) or {"ok": True, "state": "done"}
    r = ap.exec_clip_upload(e, dispatch=d, runs_dir=tmp_path / "r")
    assert r["stage"] == "draft_saved" and seen["a"] == ("naver_clip", "create", "draft", False)
    r = ap.exec_clip_upload({**e, "mode": "live"}, dispatch=d, runs_dir=tmp_path / "r2", screenshot=lambda *a, **k: None)
    assert r["stage"] == "failed"


def test_clip_youtube_delete_kinds(tmp_path):
    for ch, kind in (("naver_clip", "naver_clip_delete"), ("youtube", "youtube_takedown")):
        b, out, seen = _slot(tmp_path, ch=ch, live=True), [], {}
        enq = lambda k, **kw: seen.update(kind=k) or ({"id": "d"}, [])
        assert tw.handle(f"{ch == 'youtube' and '유튜브' or '클립'} 지워 줘", out.append, base=b, enqueue=enq,
                         send_pending=lambda o, e: [o]) == "buttons" and seen["kind"] == kind


def test_clear_current_after_delete_only_on_success(tmp_path):
    b = _slot(tmp_path, live=True)
    e = {"kind": "naver_blog_delete", "post_id": "123456789"}
    assert ap.clear_current_after_delete(e, {"stage": "failed", "rc": 1}, base=b) is False
    assert cc.load("naver_blog", b)["state"] == "live"
    assert ap.clear_current_after_delete(e, {"stage": "deleted", "rc": 0}, base=b) is True
    assert cc.load("naver_blog", b)["post_id"] is None
    assert tw.handle("지워 줘", lambda m: None, base=b) == "blocked"
