import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import worker  # noqa: E402


def test_fail_always_sent(monkeypatch):
    monkeypatch.delenv("WORKER_SMART_NOTIFY", raising=False)
    assert worker._smart_pickle_ok(1, "# route: claude")


def test_header_pickle_sent(monkeypatch):
    monkeypatch.delenv("WORKER_SMART_NOTIFY", raising=False)
    assert worker._smart_pickle_ok(0, "# route: claude\n# notify: pickle\n본문")


def test_plain_success_not_sent(monkeypatch):
    monkeypatch.delenv("WORKER_SMART_NOTIFY", raising=False)
    assert not worker._smart_pickle_ok(0, "# route: claude\n# title: x")


def test_rollback_toggle(monkeypatch):
    monkeypatch.setenv("WORKER_SMART_NOTIFY", "0")
    assert worker._smart_pickle_ok(0, "# route: claude")


def test_ops_topic_done_sent(monkeypatch):
    import event_router
    calls = []
    monkeypatch.setattr(event_router, "emit_event", lambda *a, **k: calls.append((a, k)))
    assert worker._notify_ops_done("task_x", 0, 12.4)
    a, k = calls[0]
    assert k["topic"] == "ops" and k["adapters"] == ("telegram",)
    assert a[2] == ["[DONE] task_x rc=0 12s"]


def test_ops_done_never_raises(monkeypatch):
    import event_router
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(event_router, "emit_event", boom)
    assert worker._notify_ops_done("t", 0, 1) is False


def test_board_text():
    assert worker._board_text("▶ 시작", "a", 2, 3) == "▶ 시작: a | 실행 중 2 · 대기 3"
    t = worker._board_text("✅ 완료(5s)", "a", 1, 0, ["claude_task_b"])
    assert t == "✅ 완료(5s): a | 실행 중 1 [b] · 대기 0"
    assert worker._board_text("❌ 실패(rc=1, 2s)", "a", 0, 0, []).endswith("실행 중 0 [] · 대기 0")
    t = worker._board_text("▶ 시작", "x" * 40, 6, 0, list("abcdef"))
    assert "x" * 24 in t and "x" * 25 not in t and "[a, b, c, d 외 2]" in t


def test_board_label(tmp_path):
    f = tmp_path / "claude_task_1.txt"
    f.write_text("# route: claude\n# title: ⚙️ 운영 로그 작업명 표시를 아주 길게 써서 잘리는지 본다\n", encoding="utf-8")
    assert worker._board_label(f) == "운영 로그 작업명 표시를 아주 길게 써서 잘리는지"[:24]
    assert worker._board_label(tmp_path / "claude_task_zz.txt") == "zz"


def test_board_send_is_new_message_not_edit(monkeypatch):
    calls = []

    class R:
        def __init__(self, d): self.d = d
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return self.d

    def fake(req, timeout=0):
        calls.append(req.full_url.rsplit("/", 1)[1])
        return R(b'{"ok":true,"result":{"message_id":9}}')
    monkeypatch.setattr(worker.urllib.request, "urlopen", fake)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setenv("TELEGRAM_BOT_" + "TOKEN", "x")
    assert worker._board_send("x")
    assert calls == ["sendMessage"]


def test_board_never_raises(monkeypatch):
    monkeypatch.setattr(worker, "_board_send", lambda t: (_ for _ in ()).throw(RuntimeError()))
    worker._board_start(Path("."), Path("claude_task_x.txt"))
    worker._board_end(Path("."), Path("claude_task_x.txt"), False)


def test_pickle_header_detect():
    assert worker._wants_pickle_header("# notify: pickle\nx")
    assert not worker._wants_pickle_header("# route: claude")
