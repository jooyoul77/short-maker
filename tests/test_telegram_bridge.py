import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import telegram_bridge as b

OWNER = "111"


def upd(uid, text, chat=OWNER):
    return {"update_id": uid, "message": {"chat": {"id": int(chat)}, "text": text}}


def test_foreign_chat_ignored():
    sent, cm = [], []
    r = b.handle_update(upd(1, "[작업] 해줘", chat="999"), OWNER, sent.append, comment=cm.append)
    assert r == "ignored" and not sent and not cm


def test_status_no_comment():
    sent, cm = [], []
    r = b.handle_update(upd(1, "/status"), OWNER, sent.append, comment=cm.append, status=lambda: "a\nb\nc")
    assert r == "status" and sent == ["a\nb\nc"] and not cm


def test_comment_and_ack():
    sent, cm = [], []
    r = b.handle_update(upd(1, "[작업] 테스트"), OWNER, sent.append,
                        comment=lambda t: cm.append(t) or 42)
    assert r == "commented" and cm == ["[작업] 테스트"] and sent == ["등록됨 (#42)"]


def test_comment_failure_reports():
    sent = []
    def boom(_):
        raise RuntimeError("x")
    assert b.handle_update(upd(1, "hi"), OWNER, sent.append, comment=boom) == "error"
    assert "실패" in sent[0]


def test_offset_persisted_no_duplicates(tmp_path):
    p = tmp_path / "off.json"
    sent, cm = [], []
    data = [upd(10, "a"), upd(11, "b")]
    fetch = lambda tok, off: [u for u in data if u["update_id"] >= off]
    kw = dict(offset_path=p, fetch=fetch, reply=sent.append, comment=lambda t: cm.append(t) or 1)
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
