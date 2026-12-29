import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "scripts"))
import approved_publish as ap  # noqa: E402
import tg_publish_approval as t  # noqa: E402
import telegram_bridge as b  # noqa: E402

ME, CHAT = "5050", "-100"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "APPROVALS", tmp_path / "a")
    monkeypatch.setattr(ap, "RUNS", tmp_path / "r")
    entry = {"id": "naver_blog_x", "kind": "naver_blog", "title": "t", "draft": str(tmp_path / "d.md")}
    sent, calls = [], []
    monkeypatch.setattr(ap, "verify", lambda e: [])
    kw = dict(send=sent.append, answer=lambda s: None, spawn=lambda f: f(), entries=[entry],
              state_path=tmp_path / "st.json", executor=lambda e: calls.append(e["id"]) or {"stage": "published", "url": "http://u"})
    return entry, sent, calls, kw


def cb(data, uid=ME, cid="c1", chat=CHAT, bot=False):
    return {"id": cid, "data": data, "from": {"id": int(uid), "is_bot": bot}, "message": {"chat": {"id": int(chat)}}}


def test_keyboard_short_and_three_buttons(env):
    kb = t.keyboard("x" * 200)["inline_keyboard"][0]
    assert len(kb) == 3 and all(len(x["callback_data"].encode()) <= 64 for x in kb)


@pytest.mark.parametrize("kw2", [dict(uid="1"), dict(bot=True), dict(chat="-5")])
def test_non_owner_rejected_no_side_effects(env, kw2):
    e, sent, calls, kw = env
    r = t.handle_callback(cb(f"pub:ok:{t.key_of(e['id'])}", **kw2), CHAT, {ME}, **kw)
    assert r == "ignored" and not calls and not sent and not (ap.APPROVALS).exists()


def test_empty_owner_set_rejected(env):
    e, sent, calls, kw = env
    assert t.handle_callback(cb(f"pub:ok:{t.key_of(e['id'])}"), CHAT, set(), **kw) == "ignored" and not calls


def test_owner_ok_approves_and_runs_once_and_replies(env):
    e, sent, calls, kw = env
    d = f"pub:ok:{t.key_of(e['id'])}"
    assert t.handle_callback(cb(d), CHAT, {ME}, **kw) == "started"
    assert calls == [e["id"]] and "http://u" in sent[0]
    rec = ap.read_json(ap.approval_path(e["id"]))
    assert rec["via"] == "telegram" and rec["owner"] in ap.ALLOWED_OWNERS
    # 같은 callback id, 다른 callback id(같은 큐) 모두 차단
    assert t.handle_callback(cb(d), CHAT, {ME}, **kw) == "dup"
    assert t.handle_callback(cb(d, cid="c2"), CHAT, {ME}, **kw) == "dup"
    assert calls == [e["id"]]


def test_hold_does_not_run(env):
    e, sent, calls, kw = env
    assert t.handle_callback(cb(f"pub:hold:{t.key_of(e['id'])}"), CHAT, {ME}, **kw) == "hold"
    assert not calls and not ap.approval_path(e["id"]).exists()


def test_verify_denied_is_reported_not_executed(env, monkeypatch):
    e, sent, calls, kw = env
    monkeypatch.setattr(ap, "verify", lambda e: ["승인 TTL 24시간 초과"])
    t.handle_callback(cb(f"pub:ok:{t.key_of(e['id'])}"), CHAT, {ME}, **kw)
    assert not calls and "거부" in sent[0] and "TTL" in sent[0]


def test_urgent_makes_youtube_public(env):
    e, sent, calls, kw = env
    e.update(kind="econ_youtube")
    kw["executor"] = lambda x: {"stage": "unlisted_done", "url": "http://y"}
    pub = []
    kw["public"] = lambda x: pub.append(1) or {"stage": "public_done", "url": "http://y"}
    t.handle_callback(cb(f"pub:urg:{t.key_of(e['id'])}"), CHAT, {ME}, **kw)
    assert pub and "긴급" in sent[0]


def test_approve_tg_requires_owner(tmp_path):
    with pytest.raises(PermissionError):
        ap.approve_tg({"id": "x"}, "9", {"1"}, approvals_dir=tmp_path)
    with pytest.raises(PermissionError):
        ap.approve_tg({"id": "x"}, "1", set(), approvals_dir=tmp_path)


def test_send_pending_once(env, tmp_path):
    e, sent, calls, kw = env
    out = []
    assert t.send_pending(send=lambda x: out.append(x["id"]) or True, state_path=tmp_path / "s2.json", entries=[e], precheck=lambda x: {"ok": True}) == [e["id"]]
    assert t.send_pending(send=lambda x: out.append(x["id"]) or True, state_path=tmp_path / "s2.json", entries=[e], precheck=lambda x: {"ok": True}) == []


def test_bridge_routes_callback(monkeypatch):
    got = []
    monkeypatch.setattr(b.tpa, "handle_callback", lambda c, oc, u: got.append((c["id"], oc)) or "ignored")
    assert b.handle_update({"update_id": 1, "callback_query": {"id": "z"}}, CHAT, lambda t: None) == "ignored"
    assert got == [("z", CHAT)]


def test_result_text_shows_error_location_and_timing():
    from tools import tg_publish_approval as tg
    t = tg.result_text("x1", {"stage": "failed", "rc": 1, "error_tail": "...TargetClosedError at launch", "wait_s": 12, "run_s": 3})
    assert "오류 위치" in t and "TargetClosedError" in t and "대기 12초" in t and "실행 3초" in t
    ok = tg.result_text("x2", {"stage": "published", "url": "u", "wait_s": 0, "run_s": 40})
    assert "실행 40초" in ok


def test_ack_preview_drops_headers_and_keeps_long_body():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import telegram_bridge as tb
    t = "# route: claude\n# lane: side\n# title: x\n\n" + "가" * 500
    out = tb.ack_preview(t)
    assert "route" not in out and out.startswith("가") and "+100자" in out
    assert tb.ack_preview("짧은 요청입니다") == "짧은 요청입니다"


def test_start_typing_sends_until_result_file(monkeypatch, tmp_path):
    import sys, time
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import telegram_bridge as tb
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.setattr(tb, "ROOT", tmp_path)
    (tmp_path / "queue" / "done").mkdir(parents=True)
    calls = []
    f = tmp_path / "claude_task_x.txt"
    assert tb.start_typing("-100", "707", f, api=lambda m, b: calls.append((m, b))) is True
    time.sleep(0.3)
    (tmp_path / "queue" / "done" / "claude_task_x.txt.result.json").write_text("{}")
    assert calls and calls[0][0] == "sendChatAction" and calls[0][1]["message_thread_id"] == 707
    assert tb.start_typing("-100", "707", "문자열") is False


def test_auto_run_executes_registered_test_without_button(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "TEST_TARGETS", tmp_path / "tt.json")
    monkeypatch.setattr(ap, "APPROVALS", tmp_path / "appr")
    monkeypatch.setattr(ap, "verify", lambda e, **k: [])
    monkeypatch.setattr(ap, "approve_auto_test", lambda e, **k: {})
    ap.register_test_target("blogger", "111", "[TEST] 글")
    e = {"id": "blogger_delete_111_x", "kind": "blogger_delete", "post_id": "111", "expected_title": "[TEST] 글"}
    sent, ran = [], []
    ok = t.auto_run(e, send=sent.append, spawn=lambda f: f(), state_path=tmp_path / "s.json",
                    executor=lambda x: ran.append(x["id"]) or {"stage": "deleted"})
    assert ok and ran == [e["id"]] and any("자동 승인" in s for s in sent)
    # 같은 항목 재호출은 다시 실행하지 않음
    assert not t.auto_run(e, send=sent.append, spawn=lambda f: f(), state_path=tmp_path / "s.json", executor=lambda x: ran.append("dup"))
    assert ran == [e["id"]]
    # 미등록 항목은 자동 실행 안 함(버튼 경로)
    e2 = {**e, "id": "blogger_delete_999_x", "post_id": "999"}
    assert not t.auto_run(e2, send=sent.append, spawn=lambda f: f(), state_path=tmp_path / "s.json", executor=lambda x: ran.append("no"))
    assert ran == [e["id"]]
