"""#190 단일 큐 상태머신. 실제 git·네트워크·프로세스 없음."""
import json
import os
import threading
from datetime import datetime, timedelta

import pytest

from studio.queue import heartbeat as hbm
from studio.queue.model import fmt
from studio.queue.store import GitQueueStore


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 11, 12, 0, 0)

    def __call__(self):
        return self.t

    def add(self, **kw):
        self.t += timedelta(**kw)


class Env:
    def __init__(self, tmp_path, git=False):
        self.clock, self.alive, self.logs = Clock(), True, []
        self.root, self.local = tmp_path / "repo", tmp_path / "local"
        (self.root / "queue" / "orders").mkdir(parents=True)
        self.local.mkdir()
        self.store = GitQueueStore(self.root, git=git, clock=self.clock, alive=lambda p: self.alive,
                                   local_dir=self.local, log=self.logs.append)

    def put(self, name, text="do it"):
        p = self.root / "queue" / "orders" / name
        p.write_text(text, encoding="utf-8", newline="\n")
        return p

    def state(self):
        return json.loads(self.store.state_path.read_text(encoding="utf-8"))

    def one(self, name="claude_task_1_x.txt", text="do it"):
        self.store.load()                       # 빈 큐로 시드
        self.put(name, text)
        return self.store.poll()[0]["key"]

    def path(self, folder, name="claude_task_1_x.txt"):
        return self.root / "queue" / folder / name


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def test_new_payload_becomes_pending(env):
    key = env.one()
    it = env.state()["items"][key]
    assert it["state"] == "pending" and it["kind"] == "task" and key.startswith("qk_") and len(key) == 19


def test_seeded_legacy_is_archived_not_run(env):
    env.put("claude_task_185_a.txt", "old")
    env.put("README.md", "readme")
    assert env.store.poll() == []
    st = env.state()
    assert [i["state"] for i in st["items"].values()] == ["archived"]
    assert st["archive"] == ["claude_task_185_a.txt"] and st["schema"] == "queue_state_v1"
    env.put("claude_task_191_b.txt", "new")
    assert [i["name"] for i in env.store.poll()] == ["claude_task_191_b.txt"]


def test_claim_moves_to_processing_with_10min_lease(env):
    key = env.one()
    got = env.store.claim(key, "w1", 11)
    assert got["data"] == b"do it" and env.path("processing").exists() and not env.path("orders").exists()
    ls = env.state()["items"][key]["lease"]
    assert ls["owner"] == "w1" and ls["expires_at"] == fmt(env.clock.t + timedelta(minutes=10))


def test_concurrent_claim_single_winner(env):
    key = env.one()
    other = GitQueueStore(env.root, git=False, clock=env.clock, local_dir=env.local, log=env.logs.append)
    other.lock = env.store.lock
    wins = []
    ts = [threading.Thread(target=lambda s=s, i=i: wins.append(s.claim(key, f"w{i}", i)))
          for i, s in enumerate([env.store, other] * 4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len([w for w in wins if w]) == 1


def test_complete_moves_to_done_and_writes_result(env):
    key = env.one()
    env.store.claim(key, "w1", 11)
    assert env.store.complete(key, {"rc": 0, "seconds": 3, "log": "x", "outputs": []})
    assert env.path("done").exists()
    res = json.loads(env.path("done", "claude_task_1_x.txt.result.json").read_text(encoding="utf-8"))
    assert res["rc"] == 0 and res["finished_at"]
    st = env.state()
    assert st["items"][key]["state"] == "done" and st["counters"]["consecutive_failures"] == 0


def test_fail_retries_then_dead_letter_after_three_attempts(env):
    key = env.one()
    for i, delay in ((1, 60), (2, 180)):
        env.store.claim(key, "w1", 11)
        assert env.store.fail(key, "boom") == "failed"
        it = env.state()["items"][key]
        assert it["attempts"] == i and it["next_retry_at"] == fmt(env.clock.t + timedelta(seconds=delay))
        assert env.path("orders").exists() and env.store.poll() == []
        env.clock.add(seconds=delay)
        assert [x["key"] for x in env.store.poll()] == [key]
    env.store.claim(key, "w1", 11)
    assert env.store.fail(key, "boom", "\n".join(str(n) for n in range(200))) == "dead_letter"
    err = json.loads(env.path("dead_letter", "claude_task_1_x.txt.error.json").read_text(encoding="utf-8"))
    assert err["attempts"] == 3 and len(err["log_tail"].splitlines()) == 120
    assert env.state()["counters"]["consecutive_failures"] == 1 and env.store.poll() == []


def test_lease_expired_recovers_only_when_owner_dead(env):
    key = env.one()
    env.store.claim(key, "w1", 11)
    hbm.write_heartbeat({"worker_id": "w1", "pid": 11, "last_beat": fmt(env.clock.t)}, env.local / hbm.NAME)
    env.clock.add(minutes=11)
    assert env.store.recover() == [] and env.state()["items"][key]["state"] == "processing"
    env.alive = False
    assert env.store.recover() == [key]
    it = env.state()["items"][key]
    assert it["state"] == "pending" and it["lease_recoveries"] == 1 and it["attempts"] == 0


def test_idempotency_blocks_same_payload_different_name(env):
    key = env.one()
    env.store.claim(key, "w1", 11)
    env.store.complete(key, {"rc": 0})
    env.put("claude_task_1_copy.txt", "do it\r\n".replace("\r\n", ""))
    assert env.store.poll() == [] and len(env.state()["items"]) == 1
    assert any(f"duplicate {key}" in m for m in env.logs)


def drive(tmp_path, env):
    q = tmp_path / "drive"
    (q / "orders").mkdir(parents=True)
    (q / "orders" / "a.json").write_text('{"kit": "a"}', encoding="utf-8")
    (q / "claude_task_192_x.txt").write_text("task", encoding="utf-8")
    ts = (env.clock.t + timedelta(minutes=1)).timestamp()
    for f in (q / "orders" / "a.json", q / "claude_task_192_x.txt"):
        os.utime(f, (ts, ts))
    return q


def test_import_drive_orders_twice_imports_once(env, tmp_path):
    env.store.load()
    q = drive(tmp_path, env)
    assert sorted(env.store.import_drive(q)) == ["a.json", "claude_task_192_x.txt"]
    assert env.store.import_drive(q) == [] and (q / "orders" / "a.json").exists()
    assert {i["source"] for i in env.state()["items"].values()} == {"drive-import"}


def test_import_skips_files_older_than_cutover(env, tmp_path):
    env.store.load()
    q = drive(tmp_path, env)
    old = (env.clock.t - timedelta(days=3)).timestamp()
    os.utime(q / "claude_task_192_x.txt", (old, old))
    assert env.store.import_drive(q) == ["a.json"]
    rec = json.loads((env.local / "legacy_import.json").read_text(encoding="utf-8"))
    assert rec[str(q / "claude_task_192_x.txt")]["imported"] is False


def test_git_push_failure_keeps_local_state_and_logs(tmp_path):
    calls = []

    def git(args):
        calls.append(args)
        if args[0] == "rev-parse":
            return 0, "main\n"
        if args[0] == "push":
            return 1, "rejected"
        return (1 if args[:3] == ["diff", "--cached", "--quiet"] else 0), ""

    env = Env(tmp_path, git=git)
    key = env.one()
    assert env.store.claim(key, "w1", 11)
    assert env.state()["items"][key]["state"] == "processing" and env.store.git_error
    assert any("push 실패" in m for m in env.logs)
    assert not any("--force" in a or "-f" in a for a in calls)


def test_reconcile_folder_wins_over_state_file(env):
    key = env.one()
    done = env.path("done")
    done.parent.mkdir(exist_ok=True)
    env.path("orders").rename(done)
    assert env.store.poll() == []
    assert env.state()["items"][key]["state"] == "done" and any("보정" in m for m in env.logs)


def test_worker_runner_runs_existing_paths_and_records_result(env, tmp_path, monkeypatch):
    """poll -> claim -> 기존 process()/process_task() -> complete/fail/release."""
    from studio import worker
    from studio.queue.runner import StoreRunner

    monkeypatch.setattr(worker, "GITQ_DIR", tmp_path / "mirror")
    monkeypatch.setattr(worker, "claude_logged_in", lambda fh: True)
    outcome = {"executed": True, "ok": True}
    seen = []

    def task(q, f, fh, light=False, result=None):
        seen.append((q, f.read_bytes()))
        result.update(executed=outcome["executed"], reason="x")
        return outcome["ok"]

    monkeypatch.setattr(worker, "process_task", task)
    q = tmp_path / "drive"
    (q / "orders").mkdir(parents=True)
    hb = hbm.Heartbeat(env.local / hbm.NAME, clock=env.clock, pid=9)
    run = StoreRunner(worker, env.store, hb, q, None, True, local_dir=env.local)
    key = env.one()
    run.step(once=True)
    assert seen == [(q, b"do it")] and env.state()["items"][key]["state"] == "done"
    assert hbm.read_heartbeat(hb.path)["last_success"]

    env.put("claude_task_2_login.txt", "later")
    outcome.update(executed=False, ok=False)
    run.step(once=True)
    it = [i for i in env.state()["items"].values() if i["name"] == "claude_task_2_login.txt"][0]
    assert it["state"] == "pending" and it["attempts"] == 0 and env.path("orders", it["name"]).exists()

    env.clock.add(minutes=11)
    outcome.update(executed=True, ok=False)
    run.step(once=True)
    it = [i for i in env.state()["items"].values() if i["name"] == "claude_task_2_login.txt"][0]
    assert it["state"] == "failed" and it["attempts"] == 1 and not run.keys


def test_dead_letter_commit_has_alert_tag_once_295(tmp_path):
    msgs = []

    def git(args):
        if args[0] == "rev-parse":
            return 0, "main\n"
        if args[0] == "commit":
            msgs.append(args[args.index("-m") + 1])
        return (1 if args[:3] == ["diff", "--cached", "--quiet"] else 0), ""

    env = Env(tmp_path, git=git)
    key = env.one()
    for _ in range(3):
        env.store.claim(key, "w1", 11)
        env.store.fail(key, "boom")
        env.clock.add(seconds=300)
        env.store.poll()
    dead = [m for m in msgs if "dead_letter" in m and "[queue] dead_letter" in m]
    assert len(dead) == 1 and dead[0].startswith("[ALERT:dead_letter] [queue] dead_letter")
    assert sum(m.count("[ALERT:") for m in msgs) == 1
    assert json.loads((env.root / "queue/alerts/latest.json").read_text(encoding="utf-8"))["kind"] == "dead_letter"


def test_orphan_in_processing_is_logged_once_not_touched(env):
    """processing 폴더에 상태 파일(state.json)에 없는 파일 = 워커가 세지 않는 고아. 건드리지 않고 로그로만 알린다."""
    env.store.load()
    orphan = env.path("processing", "claude_task_9_orphan.txt")
    orphan.parent.mkdir(parents=True, exist_ok=True)
    orphan.write_text("고아", encoding="utf-8")
    env.store.poll()
    env.store.poll()
    msgs = [m for m in env.logs if "고아" in m and "claude_task_9_orphan.txt" in m]
    assert len(msgs) == 1                      # 폴마다 반복해서 시끄럽게 하지 않는다
    assert orphan.exists()                     # 파일은 그대로
