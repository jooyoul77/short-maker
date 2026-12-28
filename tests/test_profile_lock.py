import os, threading, time
from tools.profile_lock import profile_lock


def test_serializes(tmp_path):
    p = tmp_path / "l.lock"; order = []
    def w(n):
        with profile_lock(p, poll=0.01):
            order.append(("in", n)); time.sleep(0.1); order.append(("out", n))
    ts = [threading.Thread(target=w, args=(i,)) for i in range(4)]
    [t.start() for t in ts]; [t.join() for t in ts]
    for i in range(0, 8, 2):
        assert order[i][0] == "in" and order[i + 1] == ("out", order[i][1])
    assert not p.exists()


def test_stale_dead_pid_and_release_on_error(tmp_path):
    p = tmp_path / "l.lock"
    p.write_text('{"pid": 99999999, "at": %f}' % time.time())
    try:
        with profile_lock(p, timeout=2, poll=0.01):
            raise RuntimeError("x")
    except RuntimeError:
        pass
    assert not p.exists()


def test_timeout(tmp_path):
    p = tmp_path / "l.lock"
    p.write_text('{"pid": %d, "at": %f}' % (os.getpid(), time.time()))
    try:
        with profile_lock(p, timeout=0.1, poll=0.02):
            assert False
    except TimeoutError:
        pass
    assert p.exists()
