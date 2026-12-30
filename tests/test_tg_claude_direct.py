import sys
from pathlib import Path

ROOT_ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_))
import tools.bridge_version  # noqa: E402,F401  (네임스페이스 패키지 tools 를 studio/tools 보다 먼저 확정)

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
                       direct=lambda *a: dr.append(a), direct_save=lambda *a, **k: saved.append(a + (k,)))
    assert r == "claude_direct" and not pk and not dr
    assert saved == [("로그 정리해줘", 5, "99", {"session": True})]  # 1174 와 연속 세션 공유
    assert sent == []  # 접수 회신 제거(실시간 대화)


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
    assert got[0][1] == 99 and len(got[0][0]) <= 3500        # 예전 1000자 한도 → 3500자(_split_reply)
    assert not worker._reply_to_topic("# route: claude\n", True, {"out_text": "x"})
    got.clear()                                                # 긴 회신은 잘리지 않고 여러 개로 나뉜다
    assert worker._reply_to_topic("# route: claude\n# reply_topic: 99\n", True, {"out_text": ("끝" * 100 + "\n") * 80})
    assert len(got) >= 2 and all(len(t) <= 3600 for t, _ in got) and all(th == 99 for _, th in got)


def test_history_roundtrip_and_reset(tmp_path):
    import claude_direct_history as h
    p = tmp_path / "h.json"
    for i in range(5):
        h.append(f"q{i}", f"a{i}", p)
    blk = h.prompt_block(p)
    assert "q2" in blk and "q4" in blk and "q1" not in blk and blk.startswith("[이전 대화 최근 3턴]")
    assert h.is_reset("초기화") and h.is_reset("/reset") and not h.is_reset("초기화해줘")
    h.clear(p)
    assert h.prompt_block(p) == ""


def test_worker_records_history(monkeypatch, tmp_path):
    import worker
    import telegram_notify as tn
    import claude_direct_history as h
    p = tmp_path / "h.json"
    monkeypatch.setattr(h, "HISTORY", p)
    monkeypatch.setattr(h.append, "__defaults__", (p,))
    monkeypatch.setattr(tn, "send_text", lambda *a, **k: True)
    worker._reply_to_topic("# reply_topic: 99\n# direct_q: 안녕\n", True, {"out_text": "응"})
    assert h.load(p) == [{"q": "안녕", "a": "응"}]
