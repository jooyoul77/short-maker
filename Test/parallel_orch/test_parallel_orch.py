import json
import threading
import time

import pytest

from Test.parallel_orch import routing
from Test.parallel_orch.locks import LockTimeout, ResourceLocks, ORDER
from Test.parallel_orch.runtime_api import get_runtime, post_runtime
from Test.parallel_orch.runtime_config import ConfigError, RuntimeController, validate


@pytest.fixture
def ctrl(tmp_path):
    return RuntimeController(tmp_path / "rc.json")


def test_defaults(ctrl):
    assert ctrl.read() == {"side_max": 4, "gpu_max": 1, "phone_max": 1}


def test_range_rejected(ctrl):
    for bad in ({"side_max": 0}, {"side_max": 11}, {"side_max": -1}, {"side_max": "3"}, {"x": 1}, [1]):
        with pytest.raises(ConfigError):
            validate(bad)


def test_downscale_immediate_upscale_gradual(ctrl):
    ctrl.write({"side_max": 6})
    seq = [ctrl.effective_side_max() for _ in range(3)]
    assert seq == [6, 6, 6]
    ctrl.write({"side_max": 2})
    assert ctrl.effective_side_max() == 2  # 즉시
    ctrl.write({"side_max": 5})
    assert [ctrl.effective_side_max() for _ in range(4)] == [3, 4, 5, 5]  # 1슬롯씩


def test_file_reread_and_bad_file_keeps_last(ctrl):
    ctrl.write({"side_max": 7})
    ctrl.path.write_text("{broken", encoding="utf-8")
    assert ctrl.read()["side_max"] == 7
    ctrl.path.write_text(json.dumps({"side_max": 3}), encoding="utf-8")
    assert ctrl.read()["side_max"] == 3


def test_gpu_mutual_exclusion(tmp_path):
    locks = ResourceLocks(tmp_path / "l")
    active, peak, order = 0, 0, []
    mu = threading.Lock()

    def job(i):
        nonlocal active, peak
        with locks.hold(["gpu"], f"g{i}", timeout=10):
            with mu:
                active += 1
                peak = max(peak, active)
                order.append(("in", i))
            time.sleep(0.05)
            with mu:
                active -= 1
                order.append(("out", i))

    ts = [threading.Thread(target=job, args=(i,)) for i in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak == 1
    assert [e[0] for e in order] == ["in", "out", "in", "out"]


def test_no_deadlock_fixed_order(tmp_path):
    locks = ResourceLocks(tmp_path / "l")
    done = []

    def job(needs, i):
        with locks.hold(needs, f"t{i}", timeout=10):
            time.sleep(0.02)
        done.append(i)

    ts = [threading.Thread(target=job, args=(n, i)) for i, n in enumerate(
        (["cpu_io", "gpu", "phone"], ["phone", "gpu"], ["gpu", "cpu_io"], ["cpu_io", "phone"]) * 2)]
    [t.start() for t in ts]
    [t.join(timeout=20) for t in ts]
    assert len(done) == 8
    assert ORDER == ("gpu", "phone", "cpu_io")


def test_timeout_releases_held(tmp_path):
    locks = ResourceLocks(tmp_path / "l")
    with locks.hold(["phone"], "owner"):
        with pytest.raises(LockTimeout):
            locks.acquire(["gpu", "phone"], "x", timeout=0.2)
        # gpu 는 실패 시 놓여야 함
        with locks.hold(["gpu"], "y", timeout=0.5):
            pass


def test_orphan_reaped_but_live_ttl_not(tmp_path):
    locks = ResourceLocks(tmp_path / "l")
    p = tmp_path / "l" / "gpu.0.lock"
    p.write_text(json.dumps({"pid": 99999999, "task_id": "dead", "acquired_at": 0, "ttl": 1}))
    with locks.hold(["gpu"], "new", timeout=1):
        pass
    import os
    p.write_text(json.dumps({"pid": os.getpid(), "task_id": "live", "acquired_at": 0, "ttl": 1}))
    with pytest.raises(LockTimeout):  # TTL 초과여도 생존 pid 는 회수 금지
        locks.acquire(["gpu"], "n", timeout=0.2)


def test_cpu_io_follows_dynamic_limit(tmp_path):
    lim = {"n": 2}
    locks = ResourceLocks(tmp_path / "l", side_limit=lambda: lim["n"])
    a, b = locks.acquire(["cpu_io"]), locks.acquire(["cpu_io"])
    with pytest.raises(LockTimeout):
        locks.acquire(["cpu_io"], timeout=0.1)
    lim["n"] = 3
    c = locks.acquire(["cpu_io"], timeout=0.5)
    for h in (a, b, c):
        locks.release(h)


def test_api(ctrl):
    assert get_runtime(ctrl)[0] == 200
    s, r = post_runtime(ctrl, '{"side_max": 8}')
    assert s == 200 and r["side_max"] == 8
    for body in ("not json", '{"side_max": 0}', '{"side_max": -3}', '{"side_max": 99}', "[]"):
        assert post_runtime(ctrl, body)[0] == 400
    assert ctrl.read()["side_max"] == 8


def test_routing():
    assert routing.select_executor("pytest") == "python"
    assert routing.select_executor("code_draft") == "gemini"
    assert routing.select_executor("code_draft", failures=2) == "claude"
    assert routing.select_executor("summarize") == "ollama"
    assert routing.select_executor("spec_design") == "claude"
    assert routing.select_executor("unknown") == "python"
    assert routing.needs_for("ollama") == ("gpu",)
