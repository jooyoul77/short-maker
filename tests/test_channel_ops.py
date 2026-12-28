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


def test_unknown_channel_and_action():
    assert co.dispatch("x", "create")["ok"] is False
    assert co.dispatch("youtube", "zap")["ok"] is False


def test_youtube_update_cmd_safe(monkeypatch):
    seen = {}
    monkeypatch.setattr(co, "_run_cli", lambda cmd, timeout=900: seen.setdefault("cmd", cmd) and {"ok": True, "state": "done"})
    p = {"post_id": "abcdefghijk", "spec": {"title": "새 제목", "description": "새 설명", "channel": "숫자로 읽는 세상"}}
    r = co.dispatch("youtube", "update", p, confirm_title="옛 제목", dry_run=False)
    cmd = seen["cmd"]
    flat = " ".join(cmd)
    assert r["ok"] is True
    assert cmd[cmd.index("--confirm-title") + 1] == "옛 제목"
    assert "--update-meta" in cmd and "--new-title" in cmd
    for bad in ("--make-public", "--take-down", "--visibility", "--force"):
        assert bad not in flat


def test_youtube_update_guards(monkeypatch):
    monkeypatch.setattr(co, "_run_cli", lambda *a, **k: pytest.fail("실행되면 안 됨"))
    p = {"post_id": "abcdefghijk", "spec": {"title": "새"}}
    assert co.dispatch("youtube", "update", p, confirm_title="", dry_run=False)["state"] == "blocked"
    assert co.dispatch("youtube", "update", p, confirm_title=" x", dry_run=False)["state"] == "blocked"
    assert co.dispatch("youtube", "update", {"spec": {"title": "새"}}, confirm_title="t", dry_run=False)["ok"] is False
    assert co.dispatch("youtube", "update", {"post_id": "abcdefghijk", "spec": {}}, confirm_title="t", dry_run=False)["ok"] is False
    assert co.dispatch("youtube", "update", p, confirm_title="t", dry_run=False, mode="live")["state"] == "blocked"


def test_youtube_update_guard_title_mismatch():
    import youtube_uploader as yu
    assert yu.update_guard("옛 제목", "옛 제목", "새", None) is None
    assert yu.update_guard("다른 영상", "옛 제목", "새", None)
    assert yu.update_guard("옛 제목", "", "새", None)
    assert yu.update_guard("옛 제목", "옛 제목", None, None)
    assert yu.update_guard("옛 제목", "옛 제목", "  ", None)


VP = {"post_id": "abcdefghijk", "spec": {"visibility": "unlisted", "channel": "숫자로 읽는 세상"}}


@pytest.mark.parametrize("vis", ["private", "unlisted", "public"])
def test_set_visibility_allowed_values_cmd(vis, monkeypatch):
    seen = {}
    monkeypatch.setattr(co, "_run_cli", lambda cmd, timeout=900: seen.setdefault("cmd", cmd) and {"ok": True, "state": "done"})
    p = {**VP, "spec": {**VP["spec"], "visibility": vis}}
    r = co.dispatch("youtube", "visibility", p, confirm_title="옛 제목", dry_run=False)
    cmd = seen["cmd"]
    assert r["ok"] is True and cmd[cmd.index("--to") + 1] == vis
    assert cmd[cmd.index("--confirm-title") + 1] == "옛 제목" and "--set-visibility" in cmd


def test_set_visibility_rejects_bad_value_and_blank_title(monkeypatch):
    monkeypatch.setattr(co, "_run_cli", lambda *a, **k: pytest.fail("실행되면 안 됨"))
    bad = {**VP, "spec": {"visibility": "everyone"}}
    assert co.dispatch("youtube", "visibility", bad, confirm_title="t", dry_run=False)["ok"] is False
    assert co.dispatch("youtube", "visibility", {"post_id": "x", "spec": {}}, confirm_title="t", dry_run=False)["ok"] is False
    assert co.dispatch("youtube", "visibility", VP, confirm_title="", dry_run=False)["state"] == "blocked"
    assert co.dispatch("youtube", "visibility", VP, confirm_title=" x", dry_run=False)["state"] == "blocked"
    assert co.dispatch("youtube", "visibility", VP, confirm_title="t", dry_run=False, mode="live")["state"] == "blocked"
    assert co.dispatch("blogger", "visibility", VP, confirm_title="t", dry_run=False)["state"] == "unsupported"
    assert co.dispatch("youtube", "visibility", VP, confirm_title="t", dry_run=True)["state"] == "dry_run"


def test_set_visibility_title_mismatch_guard(monkeypatch):
    import youtube_uploader as yu
    assert yu.visibility_guard("옛 제목", "옛 제목", "public") is None
    assert yu.visibility_guard(None, "옛 제목", "private") is None
    assert yu.visibility_guard("다른 영상", "옛 제목", "public")
    assert yu.visibility_guard("옛 제목", "", "public")
    assert yu.visibility_guard("옛 제목", " 옛 제목", "public")
    assert yu.visibility_guard("옛 제목", "옛 제목", "everyone")
    # API: 잘못된 입력은 브라우저를 열기 전에 거부
    monkeypatch.setattr(yu, "run_set_visibility", lambda a: pytest.fail("브라우저 열면 안 됨"))
    assert yu.set_visibility("abcdefghijk", "everyone", "t")["ok"] is False
    assert yu.set_visibility("abcdefghijk", "public", "")["ok"] is False


# ---- youtube 영구 삭제(purge = --delete-video) ----
DP = {"post_id": "abcdefghijk", "spec": {"channel": "숫자로 읽는 세상"}}


def test_delete_guard_blocks_public_and_title_mismatch():
    import youtube_uploader as yu
    assert yu.delete_guard("옛 제목", "옛 제목", "비공개") is None
    assert yu.delete_guard(None, "옛 제목", None) is None  # 브라우저 열기 전 사전 점검
    for state in ("공개", "일부 공개", "(확인 불가)"):
        assert yu.delete_guard("옛 제목", "옛 제목", state), state  # 비공개 아니면 전부 차단
    assert yu.delete_guard("다른 영상", "옛 제목", "비공개")  # 제목 불일치
    assert yu.delete_guard("옛 제목", "", "비공개")
    assert yu.delete_guard("옛 제목", " 옛 제목", "비공개")


def test_delete_video_api_rejects_before_browser(monkeypatch):
    import youtube_uploader as yu
    monkeypatch.setattr(yu, "run_delete_video", lambda a: pytest.fail("브라우저 열면 안 됨"))
    assert yu.delete_video("abcdefghijk", "")["ok"] is False
    assert yu.delete_video("abcdefghijk", " x")["ok"] is False


def test_purge_cmd_safe_and_no_shell(monkeypatch):
    seen = {}
    monkeypatch.setattr(co, "_run_cli", lambda cmd, timeout=900: seen.setdefault("cmd", cmd) and {"ok": True, "state": "done"})
    title = '제목"; rm -rf / & echo'  # 특수문자는 argv 한 칸으로만 전달(shell 해석 없음)
    r = co.dispatch("youtube", "purge", DP, confirm_title=title, dry_run=False)
    cmd = seen["cmd"]
    assert r["ok"] is True and cmd[cmd.index("--delete-video") + 1] == "abcdefghijk"
    assert cmd[cmd.index("--confirm-title") + 1] == title and cmd.count(title) == 1
    assert "--take-down" not in cmd and "--visibility" not in cmd and "--publish" not in cmd


def test_purge_blocked_cases(monkeypatch):
    monkeypatch.setattr(co, "_run_cli", lambda *a, **k: pytest.fail("실행되면 안 됨"))
    assert co.dispatch("youtube", "purge", DP, confirm_title="", dry_run=False)["state"] == "blocked"
    assert co.dispatch("youtube", "purge", DP, confirm_title=" x", dry_run=False)["state"] == "blocked"
    assert co.dispatch("youtube", "purge", DP, confirm_title="t", dry_run=False, mode="live")["state"] == "blocked"
    assert co.dispatch("youtube", "purge", {"spec": {}}, confirm_title="t", dry_run=False)["ok"] is False
    for ch in ("blogger", "naver_blog", "naver_clip"):
        assert co.dispatch(ch, "purge", DP, confirm_title="t", dry_run=False)["state"] == "unsupported"
    assert co.dispatch("youtube", "purge", DP, confirm_title="t", dry_run=True)["state"] == "dry_run"
    assert "purge" not in co.ACTIONS  # 일반 액션 목록에 섞지 않는다(youtube 전용)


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


def test_naver_blog_update_forwards_live_mode(monkeypatch):
    """live 수정은 naver_blog_ops.update 에 mode=live 가 전달돼야 한다(draft 로 떨어지면 발행글 수정 항상 실패)."""
    from tools import naver_blog_ops as nbo
    seen = {}
    monkeypatch.setattr(nbo, "update", lambda pid, spec, ct, dry_run=True, **kw: seen.update(kw) or
                        {"ok": True, "url": "https://x", "status": "updated"})
    out = co.dispatch("naver_blog", "update", {"post_id": "224534180585", "spec": {"title": "t", "body": "b"}},
                      "t", dry_run=False, mode="live")
    assert out["ok"] and seen.get("mode") == "live"
    seen.clear()
    co.dispatch("naver_blog", "update", {"post_id": "224534180585", "spec": {}}, "t", dry_run=False)
    assert "mode" not in seen
