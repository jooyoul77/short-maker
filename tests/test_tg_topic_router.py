import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import telegram_bridge as b
import tg_topic_router as tr

GROUP, ME = "-1005837595428", "42"
TMAP = {"11": "preview", "12": "publish", "13": "ops", "14": "alerts", "15": "chat"}


def m(text, thread=None, chat=GROUP, uid=ME, bot=False):
    msg = {"chat": {"id": int(chat)}, "from": {"id": int(uid), "is_bot": bot}, "text": text}
    if thread is not None:
        msg["message_thread_id"] = thread
    return {"update_id": 1, "message": msg}


def run(upd, **kw):
    sent, cm, pk = [], [], []
    r = b.handle_topic(upd["message"], GROUP, sent.append, comment=lambda t: cm.append(t) or 7,
                       users={ME}, tmap=TMAP, pickle=pk.append)
    return r, sent, cm, pk


def test_whitelist(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    for u in (m("x", 11, uid="99"), m("x", 11, chat="-100999"), m("x", 11, bot=True)):
        r, sent, cm, pk = run(u)
        assert r == "ignored" and not sent and not cm and not pk


def test_group_without_owner_id_fails_closed():
    assert not tr.is_allowed(m("x")["message"], GROUP, set())


def test_preview_routes_to_review_comment_and_pickle(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    r, sent, cm, pk = run(m("OK", 11))
    assert r == "commented" and cm == ["[텔레그램 검수] OK"] and pk == ["OK"] and sent == ["등록됨 (#7)"]


def test_chat_and_unknown_thread_are_memo(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    assert run(m("질문", 15))[2] == ["[텔레그램 메모] 질문"]
    assert run(m("질문", 999))[2] == ["[텔레그램 메모] 질문"]


def test_publish_is_memo_only_with_notice(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    r, sent, cm, pk = run(m("승인", 12))
    assert cm == ["[텔레그램 메모] 승인"] and not pk and "owner TTY" in sent[0]


def test_dry_run_default_has_no_side_effects(monkeypatch):
    monkeypatch.delenv("TG_ROUTE_LIVE", raising=False)
    r, sent, cm, pk = run(m("OK", 11))
    assert r == "dryrun" and not sent and not cm and not pk


def test_dedup_via_offset(tmp_path):
    p, cm = tmp_path / "o.json", []
    data = [m("a", 15)]
    data[0]["update_id"] = 5
    fetch = lambda tok, off: [u for u in data if u["update_id"] >= off]
    kw = dict(offset_path=p, fetch=fetch, reply=lambda t: None, comment=lambda t: cm.append(t) or 1)
    import os
    os.environ["TELEGRAM_OWNER_USER_ID"] = ME
    os.environ["TG_ROUTE_LIVE"] = "1"
    os.environ["TG_TOPIC_CHAT"] = "15"
    try:
        assert b.poll_once("t", GROUP, **kw) == 1
        assert b.poll_once("t", GROUP, **kw) == 0
    finally:
        for k in ("TELEGRAM_OWNER_USER_ID", "TG_ROUTE_LIVE", "TG_TOPIC_CHAT"):
            os.environ.pop(k, None)
    assert cm == ["[텔레그램 메모] a"]


def test_feed_formats():
    assert "검증 제외" in tr.feed_preview("시안", "30초", False, "자막")
    assert "재시도 0회" in tr.feed_alert("원인", "범위", "다음")
    assert "대기 2건" in tr.feed_ops("작업", "시작", "5분", 2)
