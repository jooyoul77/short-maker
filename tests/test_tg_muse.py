import sys
from pathlib import Path

ROOT_ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_))
import tools.bridge_version  # noqa: E402,F401  (네임스페이스 패키지 tools 를 studio/tools 보다 먼저 확정)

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


def test_room_direct_shortcuts(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    sent = []
    kw = dict(users={"7"}, update_id=1, direct=lambda t, x, u: sent.append((t, x)),
              muse=lambda t, r, u: sent.append(("muse", t)), warroom=lambda t, r: sent.append(("war", t)),
              save=lambda t, u: None, pickle=lambda t: None)
    # 166 ㅍ 단축키 → 피클 직통, 일반 문장은 편집국(피클 아님), "ㅍ"만/붙여쓴 단어는 단축키 아님
    assert b.handle_topic(msg("ㅍ 상태 알려줘"), OWNER, lambda t: None, tmap=TMAP, **kw) == "pickle"
    assert b.handle_topic(msg("평소 회의"), OWNER, lambda t: None, tmap=TMAP, **kw) == "warroom"
    assert b.handle_topic(msg("ㅍㅍ 잡담"), OWNER, lambda t: None, tmap=TMAP, **kw) == "warroom"
    # 편집국(166)에서 온 직통은 [AI편집국] 출처 표시를 위해 라벨이 "warroom" 이다(tg_pickle_direct.PREFIX). ㅍㅍ 는 단축키가 아니라 편집국 라운드.
    assert sent == [("warroom", "상태 알려줘"), ("war", "평소 회의"), ("war", "ㅍㅍ 잡담")]
    # 1인 방(preview·lab·chat) 무접두어 → 직통
    for tid, name in (("4", "preview"), ("469", "lab"), ("10", "chat")):
        sent.clear()
        m = msg("그냥 말함"); m["message_thread_id"] = int(tid)
        b.handle_topic(m, OWNER, lambda t: None, tmap={tid: name}, **kw)
        assert sent == [(name, "그냥 말함")]
