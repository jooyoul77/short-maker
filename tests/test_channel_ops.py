import pytest

from tools import channel_ops as co

CH = ["naver_blog", "blogger", "naver_clip", "youtube"]
SPEC = {"title": "테스트 제목", "html": "<p>본문</p>", "body": "본문 내용입니다", "video": "a.mp4"}


def payload(action):
    if action == "create":
        return {"spec": SPEC}
    if action == "update":
        return {"post_id": "1234567", "spec": SPEC}
    return {"post_id": "1234567"}


@pytest.mark.parametrize("ch", CH)
@pytest.mark.parametrize("action", co.ACTIONS)
def test_dry_run_all(ch, action, monkeypatch):
    if (action, ch) in (("update", "naver_clip"), ("update", "youtube"), ("delete", "naver_clip")):
        r = co.dispatch(ch, action, payload(action), confirm_title="테스트 제목", dry_run=True)
        assert r["ok"] is False and r["state"] == "unsupported"
        return
    if ch == "naver_blog":  # 브라우저·원고 검증 우회(mock)
        import tools.naver_blog_ops as m
        monkeypatch.setattr(m, "_load", lambda s: {"title": s["title"]})
    r = co.dispatch(ch, action, payload(action), confirm_title="테스트 제목", dry_run=True)
    assert r["ok"] is True and r["dry_run"] is True and "elapsed_ms" in r


@pytest.mark.parametrize("ch", CH)
@pytest.mark.parametrize("action", ["update", "delete"])
def test_confirm_title_required(ch, action):
    r = co.dispatch(ch, action, payload(action), confirm_title="", dry_run=True)
    assert r["ok"] is False and r["state"] == "blocked"
    r = co.dispatch(ch, action, payload(action), confirm_title=" x ", dry_run=True)
    assert r["state"] == "blocked"


def test_url_null_blocked(monkeypatch):
    monkeypatch.setitem(co.REGISTRY, "youtube", lambda a, p, c, d, m="draft": {"ok": True, "url": None})
    r = co.dispatch("youtube", "create", {}, dry_run=False)
    assert r["ok"] is False and r["state"] == "url_null"
    monkeypatch.setitem(co.REGISTRY, "youtube", lambda a, p, c, d, m="draft": {"ok": True, "url": "https://y/1"})
    assert co.dispatch("youtube", "create", {}, dry_run=False)["ok"] is True


@pytest.mark.parametrize("ch", ["naver_clip", "youtube"])
def test_thin_real_run_safe_cmd(ch, monkeypatch):
    seen = {}
    monkeypatch.setattr(co, "_run_cli", lambda cmd, timeout=900: seen.setdefault("cmd", cmd) and {"ok": True, "state": "done"})
    r = co.dispatch(ch, "create", {"spec": SPEC}, dry_run=False)
    flat = " ".join(seen["cmd"])
    assert r["ok"] is True and "--publish" not in flat and "--make-public" not in flat
    assert ("--spec" in flat) if ch == "naver_clip" else ("--visibility private" in flat)


def test_thin_unsupported_update(monkeypatch):
    r = co.dispatch("naver_clip", "update", payload("update"), confirm_title="t", dry_run=False)
    assert r["ok"] is False and r["state"] == "unsupported"


def test_unknown_channel_and_action():
    assert co.dispatch("x", "create")["ok"] is False
    assert co.dispatch("youtube", "zap")["ok"] is False


def test_dry_run_matches_real_unsupported():
    for ch in ("naver_clip", "youtube"):
        d = co.dispatch(ch, "update", payload("update"), confirm_title="t", dry_run=True)
        r = co.dispatch(ch, "update", payload("update"), confirm_title="t", dry_run=False)
        assert d["state"] == r["state"] == "unsupported"


def test_blogger_mode_draft_vs_live(monkeypatch):
    import blog_auto.publish_blogger as pb
    seen = []
    monkeypatch.setattr(pb, "publish", lambda t, h, do_publish, driver=None, **k: seen.append(do_publish) or {"state": "ok", "url": "u"})
    spec = {"spec": {"title": "t", "html": "<p>x</p>"}}
    assert co.dispatch("blogger", "create", spec, dry_run=False)["mode"] == "draft"
    co.dispatch("blogger", "create", spec, dry_run=False, mode="live")
    assert seen == [False, True]


def test_naver_blog_mode_draft_vs_live(monkeypatch):
    import tools.naver_blog_ops as m
    monkeypatch.setattr(m, "_load", lambda s: {"title": s["title"]})
    monkeypatch.setattr(m, "_session", lambda p=None: "prof")
    modes = []
    import contextlib
    monkeypatch.setattr(m.nbp, "_sync_playwright", lambda: (lambda: contextlib.nullcontext()))
    monkeypatch.setattr(m.nbp, "run_one", lambda pw, prof, post, mode, hl: modes.append(mode) or {"ok": True, "url": "https://blog.naver.com/a/1", "status": "x"})
    spec = {"spec": {"title": "t"}}
    r = co.dispatch("naver_blog", "create", spec, dry_run=False)
    assert r["ok"] is True and modes == ["draft"]
    co.dispatch("naver_blog", "create", spec, dry_run=False, mode="live")
    assert modes == ["draft", "publish"]


@pytest.mark.parametrize("ch", ["naver_clip", "youtube"])
def test_thin_live_blocked(ch):
    r = co.dispatch(ch, "create", {"spec": SPEC}, dry_run=False, mode="live")
    assert r["ok"] is False and r["state"] == "blocked"
