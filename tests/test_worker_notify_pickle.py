import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import worker  # noqa: E402


def test_notify_on(monkeypatch):
    monkeypatch.setenv("WORKER_NOTIFY_PICKLE", "1")
    monkeypatch.delenv("WORKER_PICKLE_CHILD", raising=False)
    calls = []
    assert worker._notify_pickle("claude_task_x_abcdef123456", 0, 12.4, runner=lambda *a, **k: calls.append((a, k)))
    assert "[DONE] abcdef123456 rc=0 12s" in calls[0][0][0]
    assert calls[0][1]["env"]["WORKER_PICKLE_CHILD"] == "1"


def test_notify_off_and_recursion(monkeypatch):
    calls = []
    monkeypatch.setenv("WORKER_NOTIFY_PICKLE", "0")
    assert not worker._notify_pickle("t", 0, 1, runner=lambda *a, **k: calls.append(1))
    monkeypatch.setenv("WORKER_NOTIFY_PICKLE", "1")
    monkeypatch.setenv("WORKER_PICKLE_CHILD", "1")
    assert not worker._notify_pickle("t", 0, 1, runner=lambda *a, **k: calls.append(1))
    assert not calls


def test_notify_never_raises(monkeypatch):
    monkeypatch.setenv("WORKER_NOTIFY_PICKLE", "1")
    monkeypatch.delenv("WORKER_PICKLE_CHILD", raising=False)
    def boom(*a, **k):
        raise OSError("x")
    assert worker._notify_pickle("t", 1, 1, runner=boom) is False
