"""#333: 영상(heavy)·코드(code)·light 2차선 라우팅과 git push 락. 네트워크·GPU·실제 claude 없음."""
import io
import json
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest

from studio import gitlock, worker
from studio.queue.runner import StoreRunner


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    monkeypatch.setattr(worker, "LOG_DIR", logs)
    monkeypatch.setattr(worker, "GITQ_DIR", logs / "gitq")
    monkeypatch.setattr(worker, "GITQ_STATE", logs / "gitq_seen.json")
    monkeypatch.setattr(worker, "GITQ_FAILED", logs / "gitq_failed.json")
    monkeypatch.setattr(worker, "BRIDGE_STATE", logs / "bridge_seen.json")
    monkeypatch.delenv("GIT_PUSH_LOCK_FILE", raising=False)


class DepthLock:
    def __init__(self):
        self.depth = 0

    def __enter__(self):
        self.depth += 1

    def __exit__(self, *exc):
        self.depth -= 1
        return False


def test_lane_of_by_name():
    assert worker.lane_of("claude_task_9_heavy.txt") == "heavy"
    assert worker.lane_of("claude_task_10_code_fix.txt") == "code"
    assert worker.lane_of("x_code_only.txt") == "code"
    for n in ("claude_task_1_light_bulk.txt", "claude_task_2_parallel.txt", "claude_task_3_extract_sub.txt"):
        assert worker.lane_of(n) == "light"


def test_lane_of_light_beats_code():
    assert worker.lane_of("claude_task_11_code_light.txt") == "light"


def test_lane_of_header_first_line_only():
    n = "claude_task_5_x.txt"
    assert worker.lane_of(n, "# lane: code\n본문".encode("utf-8")) == "code"
    assert worker.lane_of(n, "﻿# lane: code\r\n본문".encode("utf-8")) == "code"
    assert worker.lane_of(n, b"# \xec\x9e\x91\xec\x97\x85\n# lane: code\n") == "heavy"
    assert worker.lane_of(n, b"# lane: code_only") == "heavy"
    assert worker.lane_of(n, None) == "heavy"


def test_code_lock_is_not_heavy_lock():
    assert worker.CODE_LOCK is not worker.HEAVY_LOCK
    assert worker.CODE_LOCK.acquire(timeout=1)
    try:
        assert worker.HEAVY_LOCK.acquire(timeout=0.1) is True
        worker.HEAVY_LOCK.release()
    finally:
        worker.CODE_LOCK.release()


def test_task_lock_routes_code():
    with worker.task_lock("claude_task_1_code_x.txt"):
        assert worker.CODE_LOCK.locked() and not worker.HEAVY_LOCK.locked()
    with worker.task_lock("claude_task_1_light_x.txt"):
        assert not worker.CODE_LOCK.locked() and not worker.HEAVY_LOCK.locked()
    with worker.task_lock("claude_task_1_x.txt"):
        assert worker.HEAVY_LOCK.locked() and not worker.CODE_LOCK.locked()


def test_push_lock_serializes(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_PUSH_LOCK_FILE", str(tmp_path / "a.lock"))
    state = {"cur": 0, "max": 0}

    def run():
        with gitlock.push_lock(tmp_path, 10):
            state["cur"] += 1
            state["max"] = max(state["max"], state["cur"])
            time.sleep(0.15)
            state["cur"] -= 1

    ts = [threading.Thread(target=run) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert state["max"] == 1 and gitlock.held_count() == 0


def test_push_lock_timeout(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_PUSH_LOCK_FILE", str(tmp_path / "b.lock"))
    entered, release = threading.Event(), threading.Event()

    def holder():
        with gitlock.push_lock(tmp_path, 5):
            entered.set()
            release.wait(5)

    t = threading.Thread(target=holder)
    t.start()
    assert entered.wait(5)
    try:
        with pytest.raises(TimeoutError):
            with gitlock.push_lock(tmp_path, 0.3):
                pass
    finally:
        release.set()
        t.join()


class FakeStore:
    def __init__(self, items):
        self.items = {it["key"]: it for it in items}
        self.claimed, self.completed = [], []

    def poll(self, busy=False):
        return [it for it in self.items.values() if it["key"] not in self.claimed]

    def path_of(self, key, it):
        return None

    def claim(self, key, wid, pid):
        self.claimed.append(key)
        return dict(self.items[key], data=b"x")

    def complete(self, key, info):
        self.completed.append(key)

    def import_drive(self, *a): pass
    def release(self, *a): pass
    def fail(self, *a): return "failed"
    def recover(self, *a): pass
    def renew(self, *a): pass
    def summary(self):
        return {"pending": 0, "failed": 0, "processing": 0, "consecutive_failures": 0}


class FakeHb:
    worker_id, pid = "w", 1
    queue = {}
    consecutive_failures = 0
    def beat(self): pass
    def start(self, *a): pass
    def finish(self): pass
    def success(self): pass


def make_runner(monkeypatch, tmp_path, items, task):
    monkeypatch.setattr(worker, "process_task", task)
    monkeypatch.setattr(worker, "claude_logged_in", lambda fh: True)
    monkeypatch.setattr("studio.queue.runner.build_status", lambda *a, **k: None)
    (tmp_path / "q" / "orders").mkdir(parents=True, exist_ok=True)
    r = StoreRunner(worker, FakeStore(items), FakeHb(), tmp_path / "q", io.StringIO(), True, local_dir=tmp_path / "logs")
    r.beater = SimpleNamespace(tick=lambda: None)
    monkeypatch.setattr(r, "work_dir", lambda: tmp_path / "q")
    return r


def item(key, name):
    return {"key": key, "name": name, "kind": "task", "state": "pending", "created_at": key}


def test_runner_heavy_and_code_parallel(tmp_path, monkeypatch):
    seen, gate = {}, threading.Event()
    both = threading.Event()

    def task(q, f, fh, light=False, result=None, lane="heavy"):
        seen[f.name] = lane
        result["executed"] = True
        if len(seen) == 2:
            both.set()
        gate.wait(5)
        return True

    r = make_runner(monkeypatch, tmp_path, [item("a", "claude_task_1_x.txt"), item("b", "claude_task_2_code_y.txt")], task)
    r.step()
    assert both.wait(5)
    assert r.heavy and r.code and set(seen.values()) == {"heavy", "code"}
    gate.set()
    r.pool.shutdown(wait=True)
    assert not r.heavy and not r.code


def test_runner_second_code_waits(tmp_path, monkeypatch):
    r = make_runner(monkeypatch, tmp_path, [item("a", "claude_task_1_code_a.txt"), item("b", "claude_task_2_code_b.txt")],
                    lambda *a, **k: True)
    r.code.add("running")
    r.step(once=False)
    assert r.store.claimed == []
    r.pool.shutdown(wait=True)


def test_runner_code_uses_code_lock(tmp_path, monkeypatch):
    clock, heavy, rec = DepthLock(), DepthLock(), {}
    monkeypatch.setattr(worker, "CODE_LOCK", clock)
    monkeypatch.setattr(worker, "HEAVY_LOCK", heavy)

    def task(q, f, fh, light=False, result=None, lane="heavy"):
        rec.update(lane=lane, light=light, code=clock.depth, heavy=heavy.depth)
        result["executed"] = True
        return True

    r = make_runner(monkeypatch, tmp_path, [item("a", "claude_task_1_code_a.txt")], task)
    r.step(once=True)
    assert rec == {"lane": "code", "light": False, "code": 1, "heavy": 0}


def test_legacy_gitq_route(tmp_path, monkeypatch):
    rec = {}
    clock, heavy = DepthLock(), DepthLock()
    monkeypatch.setattr(worker, "CODE_LOCK", clock)
    monkeypatch.setattr(worker, "HEAVY_LOCK", heavy)

    def task(q, f, fh, light=False, result=None, lane="heavy"):
        rec[f.name] = (lane, light, clock.depth, heavy.depth)
        result["executed"] = True
        return True

    monkeypatch.setattr(worker, "process_task", task)
    worker.run_git_queue([("claude_task_1_code_a.txt", b"x"), ("claude_task_2_heavy.txt", b"y"),
                          ("claude_task_3_light_b.txt", b"z")], tmp_path / "q", io.StringIO(), bridge=True,
                         seen=set(), state_save=lambda s: None)
    assert rec["claude_task_1_code_a.txt"] == ("code", False, 1, 0)
    assert rec["claude_task_2_heavy.txt"] == ("heavy", False, 0, 1)
    assert rec["claude_task_3_light_b.txt"] == ("heavy", True, 0, 0)  # light 는 lane 인자 없이 light=True 로 전달


def _git(repo, *a):
    return subprocess.run(["git", *a], cwd=str(repo), capture_output=True, text=True, check=True).stdout.strip()


@pytest.mark.skipif(shutil.which("git") is None, reason="git 없음")
def test_code_lane_prepare_and_finalize(tmp_path, monkeypatch):
    repo = tmp_path / "main"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "config", "user.name", "t")
    (repo / "a.txt").write_text("1", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    wt = tmp_path / "wt"
    monkeypatch.setattr(worker, "ROOT", repo)
    monkeypatch.setattr(worker, "CODE_LANE_DIR", wt)
    monkeypatch.setattr(worker, "CODE_LANE_ENABLED", True)
    p1 = worker.code_lane_prepare()
    first = json.loads((worker.LOG_DIR / "code_lane.json").read_text(encoding="utf-8"))
    p2 = worker.code_lane_prepare()
    second = json.loads((worker.LOG_DIR / "code_lane.json").read_text(encoding="utf-8"))
    assert p1 == p2 == wt and first["created"] is True and second["created"] is False
    assert second["head"] == _git(repo, "rev-parse", "HEAD")

    calls = []

    def fake(args, repo_, timeout=90):
        calls.append((args[0], gitlock.held_count()))
        if args[:2] == ["diff", "--cached"]:
            return 1, ""
        if args[0] == "rev-list":
            return 0, "1\n"
        return 0, "abc\n"

    monkeypatch.setenv("GIT_PUSH_LOCK_FILE", str(tmp_path / "p.lock"))
    monkeypatch.setattr(worker, "_git_cap", fake)
    res = worker.code_lane_finalize(wt, "t")
    names = [c[0] for c in calls]
    assert res["push_ok"] is True
    assert names[:2] == ["add", "diff"] and names.index("commit") < names.index("fetch") < names.index("rebase") < names.index("push")
    assert [h for n, h in calls if n in ("fetch", "rebase", "push")] and all(h >= 1 for n, h in calls if n in ("fetch", "rebase", "push"))


def test_finalize_push_fail_keeps_task_ok(tmp_path, monkeypatch):
    def fake(args, repo_, timeout=90):
        if args[0] == "push":
            return 1, "rejected"
        if args[:2] == ["diff", "--cached"]:
            return 0, ""
        return 0, "0\n"

    monkeypatch.setenv("GIT_PUSH_LOCK_FILE", str(tmp_path / "p.lock"))
    monkeypatch.setattr(worker, "_git_cap", fake)
    res = worker.code_lane_finalize(tmp_path, "t")
    assert res["push_ok"] is False
    assert json.loads((worker.LOG_DIR / "code_lane.json").read_text(encoding="utf-8"))["push_ok"] is False

    # process_task: claude rc 0 + push 실패여도 True
    monkeypatch.setattr(worker, "claude_logged_in", lambda fh: True)
    monkeypatch.setattr(worker, "claude_cmd", lambda *a, **k: ["claude"])
    monkeypatch.setattr(worker, "claude_env", lambda: {})
    monkeypatch.setattr(worker, "code_lane_prepare", lambda fh=None: tmp_path)
    monkeypatch.setattr(worker, "snapshot", lambda *a, **k: True)
    monkeypatch.setattr(worker, "run_bounded", lambda *a, **k: SimpleNamespace(returncode=0, stdout="", stderr=""))
    tf = tmp_path / "claude_task_1_code_x.txt"
    tf.write_text("do it", encoding="utf-8")
    st: dict = {}
    assert worker.process_task(tmp_path, tf, io.StringIO(), result=st, lane="code") is True
    assert st["executed"] is True


def test_lane_of_explicit_side_and_gpu_header():
    n = "claude_task_chat_1.txt"
    assert worker.lane_of(n, "# lane: side\n본문 d:/shorts-maker 수정".encode("utf-8")) == "side"
    assert worker.lane_of(n, "# lane: gpu\n본문".encode("utf-8")) == "heavy"
    assert worker.lane_of(n, "# lane: code\n본문".encode("utf-8")) == "code"
    assert worker.lane_of(n, "본문만 있음".encode("utf-8")) == "heavy"      # 신호 없음 → main 기본
    assert worker.lane_of(n, "# 제목\n# lane: side\n".encode("utf-8")) == "heavy"  # 첫 줄 아님
    assert worker.lane_of(n, b"# lane: sidekick") == "heavy"


def test_lane_of_explicit_side_disabled_by_router_off(monkeypatch):
    monkeypatch.setattr(worker, "SIDE_LANE_ENABLED", False)
    assert worker.lane_of("claude_task_chat_2.txt", b"# lane: side\nx") == "heavy"


def test_lane_header_at_end_of_title_line_routes_side():
    """채팅 지시서: 제목줄 끝 `# lane: side` 도 side (Q1·Q2·Q3 직렬화 회귀) — scripts/ 경로가 있어도 side."""
    from studio import worker
    body = ("# 작업 (GitHub 채팅방 댓글 #1에서 접수)\n\n[병렬 테스트 Q1] # lane: side\n"
            "`python scripts/github_chat_worker.py --say \"x\"`\n").encode("utf-8")
    for n in ("claude_task_chat_1.txt", "claude_task_chat_2.txt", "claude_task_chat_3.txt"):
        assert worker.lane_of(n, body) == "side"
    assert worker.lane_of("claude_task_chat_9.txt", b"# lane: code\nx") == "code"
    assert worker.lane_of("claude_task_chat_9.txt", "plain\nscripts/x.py\n".encode()) == "heavy"


def test_three_side_tasks_hold_slots_concurrently():
    import threading, time
    from studio import worker
    lock = worker._BoundedSide(4)
    peak, cur, mu = [0], [0], threading.Lock()

    def job():
        with lock:
            with mu:
                cur[0] += 1; peak[0] = max(peak[0], cur[0])
            time.sleep(0.3)
            with mu:
                cur[0] -= 1
    ts = [threading.Thread(target=job) for _ in range(3)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert peak[0] == 3


def test_lane_header_after_bridge_route_title_lines():
    """mini_bridge_api /enqueue 형식: '# route:' 다음 '# title: ... # lane: side'."""
    d = "# route: claude\n# title: [진단+수정] 렌더 점검 # lane: side\n\n본문 studio/worker.py 렌더\n".encode("utf-8")
    assert worker.lane_of("bridge_20261226_203952_cbd2e08d.txt", d) == "side"
    d2 = b"# route: claude\n# title: x # lane: code\n\nbody\n"
    assert worker.lane_of("bridge_x.txt", d2) == "code"
    assert worker.lane_of("bridge_x.txt", b"# route: claude\n# title: x\n\nbody\n") == "heavy"
