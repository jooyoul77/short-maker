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
    r = b.handle_topic(upd["message"], GROUP, sent.append, save=lambda t, u=None: cm.append(t),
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
    assert r == "saved" and cm == ["[텔레그램 검수] OK"] and pk == ["OK"] and sent == []


def test_chat_and_unknown_thread_are_memo(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    assert run(m("질문", 15))[2] == []  # 채팅방은 GitHub 댓글 없이 피클 직통만
    assert run(m("질문", 999))[2] == []


def test_publish_is_memo_only_with_notice(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    r, sent, cm, pk = run(m("승인", 12))
    assert cm == ["[텔레그램 메모] 승인"] and not pk and "owner TTY" in sent[0]


def test_dry_run_default_has_no_side_effects(monkeypatch):
    monkeypatch.delenv("TG_ROUTE_LIVE", raising=False)
    monkeypatch.setattr(b.tn, "_read_env", lambda *a, **k: {})  # .env 값 격리
    r, sent, cm, pk = run(m("OK", 11))
    assert r == "dryrun" and not sent and not cm and not pk


def test_dedup_via_offset(tmp_path):
    p, cm = tmp_path / "o.json", []
    data = [m("a", 15)]
    data[0]["update_id"] = 5
    fetch = lambda tok, off: [u for u in data if u["update_id"] >= off]
    kw = dict(offset_path=p, fetch=fetch, reply=lambda t: None, save=lambda t, u=None: cm.append(t))
    import os
    os.environ["TELEGRAM_OWNER_USER_ID"] = ME
    os.environ["TG_ROUTE_LIVE"] = "1"
    os.environ["TG_TOPIC_PUBLISH"] = "15"
    try:
        assert b.poll_once("t", GROUP, **kw) == 1
        assert b.poll_once("t", GROUP, **kw) == 0
    finally:
        for k in ("TELEGRAM_OWNER_USER_ID", "TG_ROUTE_LIVE", "TG_TOPIC_PUBLISH"):
            os.environ.pop(k, None)
    assert cm == ["[텔레그램 메모] a"]


def test_feed_formats():
    assert "검증 제외" in tr.feed_preview("시안", "30초", False, "자막")
    assert "재시도 0회" in tr.feed_alert("원인", "범위", "다음")
    assert "대기 2건" in tr.feed_ops("작업", "시작", "5분", 2)
    lab = tr.feed_lab("음성 샘플", "통과 · 69.8초", ref="a.mp3").splitlines()
    assert lab[0] == "🧪 [테스트] 음성 샘플" and lab[1].startswith("결과:") and "a.mp3" in lab[-1]


def test_direct_pickle_prefix_dedup_and_publish_blocked(monkeypatch, tmp_path):
    import tg_pickle_direct as pd
    monkeypatch.setenv("TG_PICKLE_DIRECT", "1")
    got, dp = [], tmp_path / "seen.json"
    t = lambda s: got.append(s)  # noqa: E731
    assert pd.send("preview", "OK", 5, t, dp) == "sent"
    assert pd.send("preview", "OK", 5, t, dp) == "dup"
    assert pd.send("chat", "hi", 6, t, dp) == "sent"
    assert pd.send("publish", "승인해", 7, t, dp) == "skip"
    assert pd.send("warroom", "yo", 9, t, dp) == "sent"
    assert got == ["[검수미리보기] OK", "[작업보고] hi", "[AI편집국] yo"]
    monkeypatch.setenv("TG_PICKLE_DIRECT", "0")
    assert pd.send("chat", "x", 8, t, dp) == "dryrun" and len(got) == 3


def test_direct_failure_does_not_break_handler(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    def boom(*a): raise RuntimeError("x")
    sent, cm = [], []
    r = b.handle_topic(m("OK", 11)["message"], GROUP, sent.append, save=lambda t, u=None: cm.append(t),
                       users={ME}, tmap=TMAP, pickle=lambda t: None, update_id=1, direct=lambda *a: "error")
    assert r == "saved"


def test_warroom_topic_dryrun_and_live(monkeypatch):
    import tg_warroom as tw
    tmap = dict(TMAP, **{"16": "warroom"})
    msg = m("쇼츠 주제 회의", 16)["message"]
    got = []
    monkeypatch.delenv("TG_ROUTE_LIVE", raising=False)
    monkeypatch.setattr(b.tn, "_read_env", lambda *a, **k: {})  # .env 값 격리
    assert b.handle_topic(msg, GROUP, got.append, users={ME}, tmap=tmap, warroom=lambda t, r: got.append("X")) == "dryrun"
    assert got == []
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    cm = []
    assert b.handle_topic(msg, GROUP, got.append, save=lambda t, u=None: cm.append(t), users={ME}, tmap=tmap,
                          warroom=lambda t, r: r("카드:" + t)) == "warroom"
    assert got == ["카드:쇼츠 주제 회의"] and cm == []
    # 서버 → 카드 회신(같은 reply 로 thread 유지), 서버 다운 → 안내
    jobs = iter([{}, {"done": True, "card": {"decisions": ["A"], "actions": [], "unverified": []}}])
    http = lambda p, body=None, timeout=15: {"id": "j"} if body else next(jobs)
    out = tw.run_round("주제", http=http, sleep=lambda s: None)
    assert "[결정 사항]\n- A" in out
    def down(*a, **k): raise OSError
    assert "연결할 수 없습니다" in tw.run_round("주제", http=down)


def test_direct_reads_dotenv_merge(monkeypatch):
    import telegram_notify as tn
    import tg_pickle_direct as pd
    monkeypatch.delenv("TG_PICKLE_DIRECT", raising=False)
    monkeypatch.setattr(tn, "_read_env", lambda *a, **k: {"TG_PICKLE_DIRECT": "1"})
    assert pd.enabled() is True
    monkeypatch.setenv("TG_PICKLE_DIRECT", "0")  # os.environ 우선
    assert pd.enabled() is False


def test_direct_logs_submit_flag(monkeypatch, tmp_path, capsys):
    import tg_pickle_direct as pd
    monkeypatch.setenv("TG_PICKLE_DIRECT", "1")
    assert pd.send("chat", "hi", 101, lambda s: True, tmp_path / "s.json") == "sent"
    out = capsys.readouterr().out
    assert "[pickle-direct]" in out and "submit=True" in out and "len=" in out
    assert pd.send("chat", "yo", 102, lambda s: False, tmp_path / "s.json") == "sent"
    assert "submit=False" in capsys.readouterr().out


def test_ops_topic_pickle_direct_prefix():
    import sys
    sys.path.insert(0, "tools")
    import tg_pickle_direct as pd
    assert pd.line_for("ops", "점검 부탁") == "[운영로그] 점검 부탁"
    assert pd.line_for("publish", "x") is None
    assert pd.line_for("lab", "x") == "[LAB테스트] x"
