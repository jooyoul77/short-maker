import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import telegram_bridge as b

GROUP, ME = "-1005837595428", "42"
TMAP = {"11": "preview", "99": "claude_direct"}


def _msg(text, thread, uid=ME):
    return {"chat": {"id": int(GROUP)}, "from": {"id": int(uid), "is_bot": False}, "text": text,
            "message_thread_id": thread}


def test_direct_room_goes_to_queue_not_pickle(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    sent, saved, pk, dr = [], [], [], []
    r = b.handle_topic(_msg("로그 정리해줘", 99), GROUP, sent.append, save=lambda *a: saved.append(a),
                       users={ME}, tmap=TMAP, pickle=pk.append, update_id=5,
                       direct=lambda *a: dr.append(a), direct_save=lambda *a: saved.append(a))
    assert r == "claude_direct" and not pk and not dr
    assert saved == [("로그 정리해줘", 5, "99")]
    assert sent == ["📥 접수: 로그 정리해줘"]


def test_direct_room_rejects_stranger(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    saved = []
    r = b.handle_topic(_msg("x", 99, uid="7"), GROUP, lambda t: None, users={ME}, tmap=TMAP,
                       direct_save=lambda *a: saved.append(a))
    assert r == "ignored" and not saved


def test_save_direct_task_headers(tmp_path):
    f = b.save_direct_task("할 일", 3, "99", orders=tmp_path)
    t = f.read_text(encoding="utf-8")
    assert f.name.startswith("claude_task_") and "# lane: side" in t and "# reply_topic: 99" in t


def test_worker_reply_topic(monkeypatch):
    import worker
    import telegram_notify as tn
    got = []
    monkeypatch.setattr(tn, "send_text", lambda t, thread_id=None, **k: got.append((t, thread_id)) or True)
    assert worker._reply_to_topic("# route: claude\n# reply_topic: 99\n", True, {"out_text": "끝" * 2000})
    assert got[0][1] == 99 and len(got[0][0]) <= 1000
    assert not worker._reply_to_topic("# route: claude\n", True, {"out_text": "x"})
