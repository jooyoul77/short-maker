import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import telegram_bridge as b

OWNER = "111"


def upd(uid, text, chat=OWNER):
    return {"update_id": uid, "message": {"chat": {"id": int(chat)}, "text": text}}


def test_foreign_chat_ignored():
    sent, cm = [], []
    r = b.handle_update(upd(1, "[작업] 해줘", chat="999"), OWNER, sent.append, save=cm.append)
    assert r == "ignored" and not sent and not cm


def test_status_no_comment():
    sent, cm = [], []
    r = b.handle_update(upd(1, "/status"), OWNER, sent.append, save=cm.append, status=lambda: "a\nb\nc")
    assert r == "status" and sent == ["a\nb\nc"] and not cm


def test_save_no_ack():
    sent, cm = [], []
    r = b.handle_update(upd(1, "[작업] 테스트"), OWNER, sent.append,
                        save=lambda t, u=None: cm.append(t))
    assert r == "saved" and cm == ["[작업] 테스트"] and sent == []


def test_save_failure_reports():
    sent = []
    def boom(*a):
        raise RuntimeError("x")
    assert b.handle_update(upd(1, "hi"), OWNER, sent.append, save=boom) == "error"
    assert "실패" in sent[0]


def test_offset_persisted_no_duplicates(tmp_path):
    p = tmp_path / "off.json"
    sent, cm = [], []
    data = [upd(10, "a"), upd(11, "b")]
    fetch = lambda tok, off: [u for u in data if u["update_id"] >= off]
    kw = dict(offset_path=p, fetch=fetch, reply=sent.append, save=lambda t, u=None: cm.append(t))
    assert b.poll_once("t", OWNER, **kw) == 2
    assert b.load_offset(p) == 12
    assert b.poll_once("t", OWNER, **kw) == 0  # 재시작해도 재처리 없음
    assert cm == ["a", "b"]


def test_missing_offset_file_is_zero(tmp_path):
    assert b.load_offset(tmp_path / "none.json") == 0


def test_status_text_and_order_notice(tmp_path):
    import json, tg_status as ts
    o, p = tmp_path / "orders", tmp_path / "proc"
    o.mkdir(); p.mkdir()
    (o / "claude_task_chat_8081111111.txt").write_text("# 작업 (a)\n\n[테스트 작업 가] # lane: side\n", encoding="utf-8")
    st = tmp_path / "s.json"
    st.write_text(json.dumps({"queue": {"done_today": 5, "failed": 1},
                              "claude": {"today": {"cost_usd": 1.5}}}), encoding="utf-8")
    t = ts.status_text(st, o, p)
    assert "대기 큐 (1건)" in t and "[테스트 작업 가]" in t and "완료 5건 · 실패 1건 · $1.50" in t
    seen = tmp_path / "seen.json"
    assert ts.new_order_notices(o, seen) == []          # 첫 실행 = 기준선
    (o / "claude_task_chat_8082222222.txt").write_text("# 작업 (b)\n\n[테스트 작업 나]\n", encoding="utf-8")
    assert ts.new_order_notices(o, seen) == ["📥 대기 추가: [테스트 작업 나] (대기 2건)"]
    assert ts.new_order_notices(o, seen) == []


def test_poll_once_default_reply_keeps_topic_thread(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(b.tn, "send_text", lambda t, thread_id=None, **k: sent.append((t, thread_id)) or True)
    upd = {"update_id": 5, "message": {"chat": {"id": 1}, "message_thread_id": 77, "text": "/status"}}
    b.poll_once("t", "1", offset_path=tmp_path / "off.json", fetch=lambda tok, off: [upd],
                status=lambda: "ok")
    assert sent == [("ok", 77)]


def test_no_github_anywhere(tmp_path, monkeypatch):
    import urllib.request, socket
    def deny(*a, **k):
        raise AssertionError("network call")
    monkeypatch.setattr(urllib.request, "urlopen", deny)
    monkeypatch.setattr(socket.socket, "connect", deny)
    src = (Path(b.__file__)).read_text(encoding="utf-8")
    assert "github" not in src.lower().replace("github 호출 0회", "") and "post_issue_comment" not in src
    f = b.save_order("[작업] x", 7, tmp_path)
    assert f.read_text(encoding="utf-8").endswith("[작업] x\n")
    sent, saved, direct, pk = [], [], [], []
    msg = {"chat": {"id": -1}, "from": {"id": 5}, "message_thread_id": 9, "text": "hi"}
    kw = dict(users={"5"}, save=lambda t, u=None: saved.append(t), reply=sent.append,
              pickle=pk.append, direct=lambda *a: direct.append(a), update_id=3)
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    r = b.handle_topic(msg, "-1", tmap={"9": "chat"}, **kw)
    assert r == "saved" and not saved and not sent and direct
    r = b.handle_topic(msg, "-1", tmap={"9": "ops"}, **kw)
    assert saved and not sent


def test_warroom_pickle_mention(monkeypatch):
    sent, direct, wr = [], [], []
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    msg = {"chat": {"id": -1}, "from": {"id": 5}, "message_thread_id": 166, "text": "@피클 상태 알려줘"}
    kw = dict(users={"5"}, reply=sent.append, direct=lambda *a: direct.append(a),
              warroom=lambda *a: wr.append(a), update_id=4)
    assert b.handle_topic(msg, "-1", tmap={"166": "warroom"}, **kw) == "pickle"
    assert direct == [("warroom", "상태 알려줘", 4)] and not wr
    msg["text"] = "오늘 주제 토론"
    assert b.handle_topic(msg, "-1", tmap={"166": "warroom"}, **kw) == "warroom" and wr


def test_self_restart_guard(tmp_path):
    from tools import telegram_bridge as b
    st = tmp_path / "r.json"
    assert b.should_self_restart("a", "a", st, 1000) is False
    assert b.should_self_restart("a", "b", st, 1000) is True
    assert b.should_self_restart("a", "b", st, 1030) is False  # 쿨다운
    assert b.should_self_restart("a", "b", st, 1100) is True
    assert b.should_self_restart("a", "b", st, 1300) is False  # 최대 2회
    assert b.should_self_restart("a", "c", st, 1301) is True   # 새 디스크 해시는 리셋
