import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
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
