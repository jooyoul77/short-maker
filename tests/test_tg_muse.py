import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import tg_muse as m
import telegram_bridge as b

OWNER = "-100"
TMAP = {"166": "warroom"}


def msg(text, bot=False):
    return {"chat": {"id": -100}, "from": {"id": 7, "is_bot": bot}, "text": text, "message_thread_id": 166}


def test_is_muse_and_strip():
    assert m.is_muse("@뮤즈 안녕") and m.is_muse("뮤즈야 질문") and not m.is_muse("편집국 회의")
    assert m.strip_mention("@뮤즈 오늘 주제?") == "오늘 주제?"


def test_answer_ok_and_fallback():
    assert m.answer("@뮤즈 질문", ask=lambda q: "답") == "[뮤즈] 답"
    def boom(q):
        raise RuntimeError("adb")
    assert m.answer("@뮤즈 질문", ask=boom).startswith("[뮤즈 연결 대기]")
    assert m.answer("@뮤즈", ask=lambda q: "x").startswith("[뮤즈 연결 대기]")


def test_update_id_dedup():
    out = []
    m._seen.clear()
    m.start("@뮤즈 a", out.append, 5, ask=lambda q: "r", background=False)
    m.start("@뮤즈 a", out.append, 5, ask=lambda q: "r", background=False)
    assert out == ["[뮤즈] r"]


def test_bridge_routes_muse_vs_warroom(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    got = []
    kw = dict(users={"7"}, tmap=TMAP, update_id=1,
              muse=lambda t, r, u: got.append(("muse", t)), warroom=lambda t, r: got.append(("war", t)))
    assert b.handle_topic(msg("@뮤즈 안녕"), OWNER, lambda t: None, **kw) == "muse"
    assert b.handle_topic(msg("신제품 회의"), OWNER, lambda t: None, **kw) == "warroom"
    assert b.handle_topic(msg("@뮤즈 봇", bot=True), OWNER, lambda t: None, **kw) == "ignored"
    assert [g[0] for g in got] == ["muse", "war"]
