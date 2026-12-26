import threading, time
from studio import worker, gitlock


def test_snapshot_serialized_and_claude_outside(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_PUSH_LOCK_FILE", str(tmp_path / "git_push.lock"))
    active = {"n": 0, "max": 0}
    g = threading.Lock()

    def fake(task_name, fh, root):
        with g:
            active["n"] += 1; active["max"] = max(active["max"], active["n"])
        time.sleep(0.05)
        with g:
            active["n"] -= 1
        return True

    monkeypatch.setattr(worker, "_snapshot_locked", fake)
    monkeypatch.setattr(worker, "log", lambda *a, **k: None)
    inside = []

    def run():
        assert worker.snapshot("t", None)
        inside.append(gitlock.held_count())   # 스냅샷 종료 후엔 락 해제

    ts = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert active["max"] == 1
    assert gitlock.held_count() == 0
