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
    assert worker._notify_ops_done("task_x", 0, 12.4, "네이버 클립")
    a, k = calls[0]
    assert k["topic"] == "ops" and k["adapters"] == ("telegram",)
    assert a[2] == ["✅ 완료(12s): 네이버 클립"]


def test_ops_done_never_raises(monkeypatch):
    import event_router
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(event_router, "emit_event", boom)
    assert worker._notify_ops_done("t", 0, 1) is False


def test_board_text():
    assert worker._board_text("▶ 시작", "a", 2, 0) == "▶ 시작: a | 실행 2 · 대기 0"
    assert worker._board_text("✅ 완료(33s)", "a", 1, 0, ["claude_task_b"]) == "✅ 완료(33s): a | 실행 1 · 대기 0"
    t = worker._board_text("▶ 시작", "x" * 40, 6, 0)
    assert "x" * 24 in t and "x" * 25 not in t and "claude_task" not in t


def test_board_label(tmp_path):
    f = tmp_path / "claude_task_1.txt"
    f.write_text("# route: claude\n# title: ⚙️ 운영 로그 작업명 표시를 아주 길게 써서 잘리는지 본다\n", encoding="utf-8")
    assert worker._board_label(f) == "운영 로그 작업명 표시를 아주 길게 써서 잘리는지"[:24]
    g = tmp_path / "bridge_20261228_000000_ab12cd34.txt"
    g.write_text("# route: claude\n# nonce: x\n구글 블로거 버튼 테스트\n", encoding="utf-8")
    assert worker._board_label(g) == "구글 블로거 버튼 테스트"
    assert worker._board_label(tmp_path / "claude_task_zz.txt") == "작업"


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


def test_human_exception_allowed_even_on_rc0(monkeypatch):
    monkeypatch.delenv("WORKER_SMART_NOTIFY", raising=False)
    assert worker._smart_pickle_ok(0, "# route: claude", {"reason": "needs_login"})
    assert worker._smart_pickle_ok(0, "# route: claude", {"out_text": "2FA 필요"})
    assert worker._smart_pickle_ok(0, "# route: claude", {"reason": "Trust 권한 거부"})


def test_first_pass_auto_diag_silent(monkeypatch):
    monkeypatch.delenv("WORKER_SMART_NOTIFY", raising=False)
    assert not worker._smart_pickle_ok(1, "# route: claude", {"auto_diag_pending": True})
    assert worker._smart_pickle_ok(1, "# route: claude", {"auto_diag_pending": False})


def test_routine_success_silent_with_result(monkeypatch):
    monkeypatch.delenv("WORKER_SMART_NOTIFY", raising=False)
    assert not worker._smart_pickle_ok(0, "# route: claude", {"reason": "ok", "out_text": "코드 수정·테스트·커밋 완료"})


def test_router_pickle_skips_first_pass_diag():
    import event_router
    ev = {"type": "error", "topic": "alerts", "auto_diag_pending": True, "event_id": "e", "task_id": "t",
          "summary_3lines": ["x"], "ts": "0"}
    assert event_router.pickle_webhook_adapter(ev, "x").get("skipped")
