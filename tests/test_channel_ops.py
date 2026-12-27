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
    monkeypatch.setitem(co.REGISTRY, "youtube", lambda a, p, c, d: {"ok": True, "url": None})
    r = co.dispatch("youtube", "create", {}, dry_run=False)
    assert r["ok"] is False and r["state"] == "url_null"
    monkeypatch.setitem(co.REGISTRY, "youtube", lambda a, p, c, d: {"ok": True, "url": "https://y/1"})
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
