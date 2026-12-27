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
