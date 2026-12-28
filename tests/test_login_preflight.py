import json
from tools import login_preflight as lp

KEYS = {"naver_blog", "naver_clip", "blogger", "youtube", "coupang_partners"}


def test_services_cover_five():
    assert {s["key"] for s in lp.SERVICES} == KEYS
    assert all(s["url"].startswith("https://") for s in lp.SERVICES)


def test_classify():
    assert lp.classify("naver_blog", "https://nid.naver.com/nidlogin.login?x=1", "") == "needs_login"
    assert lp.classify("naver_blog", "https://blog.naver.com/x", "내 블로그 로그아웃") == "ok"
    assert lp.classify("youtube", "https://accounts.google.com/signin/v2", "") == "needs_login"
    assert lp.classify("youtube", "https://studio.youtube.com/channel/UC1", "채널 콘텐츠") == "ok"
    assert lp.classify("coupang_partners", "https://partners.coupang.com/", "로그인 회원가입") == "needs_login"


def test_check_all_error_is_not_ok():
    def fetch(svc):
        if svc["key"] == "blogger":
            raise RuntimeError("boom")
        return svc["url"], "로그아웃 채널"
    res = lp.check_all(fetch)
    assert res["blogger"] == "error" and res["youtube"] == "ok"


def test_alert_silent_when_all_ok_and_one_line_otherwise():
    assert lp.build_alert({k: "ok" for k in KEYS}) is None
    msg = lp.build_alert({**{k: "ok" for k in KEYS}, "youtube": "needs_login"})
    assert "\n" not in msg and "needs_login" in msg and "studio.youtube.com" in msg


def test_dry_run_no_recover_no_notify(tmp_path):
    calls = []
    fetch = lambda svc: ("https://nid.naver.com/nidlogin", "")
    rep, rc = lp.run(dry_run=True, do_recover=True, fetch=fetch,
                     runner=lambda *a, **k: calls.append(a), notify=lambda t: calls.append(t),
                     out_path=tmp_path / "o.json")
    assert rc == 2 and calls == []
    assert json.loads((tmp_path / "o.json").read_text(encoding="utf-8"))["dry_run"] is True


def test_recover_then_ok_is_silent(tmp_path):
    state = {"n": 0}
    def fetch(svc):
        if svc["key"] == "youtube" and state["n"] == 0:
            return "https://accounts.google.com/signin", ""
        return svc["url"], "로그아웃 채널 내 블로그"
    def runner(key, *a, **k):
        state["n"] += 1
        return {"ok": True}
    sent = []
    rep, rc = lp.run(dry_run=False, do_recover=True, fetch=fetch, runner=runner,
                     notify=sent.append, out_path=tmp_path / "o.json")
    assert rc == 0 and sent == [] and rep["services"]["youtube"]["recovered"] is True


def test_unrecovered_notifies_once(tmp_path):
    fetch = lambda svc: ("https://nid.naver.com/nidlogin", "")
    sent = []
    rep, rc = lp.run(dry_run=False, do_recover=True, fetch=fetch,
                     runner=lambda *a, **k: {"ok": False}, notify=sent.append, out_path=tmp_path / "o.json")
    assert rc == 2 and len(sent) == 1


def test_window_mode_and_skills_exist():
    from pathlib import Path
    assert set(lp.WINDOW_MODE_KEYS) == {"coupang_partners", "blogger"}
    root = Path(lp.__file__).resolve().parent.parent / "Test" / "gui_agent_v1" / "skills"
    for k in lp.WINDOW_MODE_KEYS:
        assert (root / f"login_{k}.json").exists()


def test_naver_login_skills_exist_and_guarded():
    import json
    from pathlib import Path
    root = Path(lp.__file__).resolve().parent.parent / "Test" / "gui_agent_v1" / "skills"
    for k in ("naver_blog", "naver_clip"):
        sk = json.loads((root / f"login_{k}.json").read_text(encoding="utf-8"))
        assert sk["name"] == f"login_{k}"
        assert "결제" in sk["guards"]["never_click"]
        assert sum(1 for s in sk["steps"] if s["op"] == "bg_click") == 1  # 로그인 버튼 1회 클릭만


def test_reason_from_body():
    assert lp.reason_from_body("자동입력 방지 문자") == "captcha"
    assert lp.reason_from_body("2단계 인증 필요") == "2fa"
    assert lp.reason_from_body("아이디 비밀번호 로그인") == "no_saved_password"


def test_ensure_login_ok_is_silent():
    sent = []
    r = lp.ensure_login("naver_blog", fetch=lambda s: ("https://blog.naver.com/x", "로그아웃 내 블로그"),
                        runner=lambda k: {"ok": True}, notify=sent.append)
    assert r["ok"] and not sent


def test_ensure_login_recovers_once():
    state = {"n": 0}

    def fetch(svc):
        state["n"] += 1
        return ("https://nid.naver.com/nidlogin", "") if state["n"] == 1 else ("https://blog.naver.com/x", "로그아웃")
    sent = []
    r = lp.ensure_login("naver_blog", fetch=fetch, runner=lambda k: {"ok": True}, notify=sent.append)
    assert r["ok"] and r["recovered"] and not sent


def test_ensure_login_fail_notifies_one_line_with_reason():
    sent = []
    r = lp.ensure_login("naver_blog", fetch=lambda s: ("https://nid.naver.com/nidlogin", "자동입력 방지 문자"),
                        runner=lambda k: {"ok": False}, notify=sent.append)
    assert not r["ok"] and r["reason"] == "captcha" and len(sent) == 1 and "\n" not in sent[0]
