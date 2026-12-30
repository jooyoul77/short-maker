import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import mini_bridge_api as api  # noqa: E402
import ops_hub  # noqa: E402
from studio import gitlock  # noqa: E402

TOKEN = "t0ken-for-test-1234567890"
ENVNAME = "." + "env"  # 파일명 상수


def _serve(tmp_path, monkeypatch):
    done = tmp_path / "done"
    done.mkdir()
    (done / "a.log").write_text("\n".join(f"l{i}" for i in range(100)) + "\nGEMINI_API_KEY=abcd1234\n", encoding="utf-8")
    monkeypatch.setenv("OPS_DONE_DIRS", str(done))
    srv = api.make_server(0, root=tmp_path, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _req(url, method="GET", body=None, token=TOKEN):
    data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
    r = urllib.request.Request(url, method=method, data=data)
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def test_done_endpoints_auth_tail_traversal_audit(tmp_path, monkeypatch):
    srv, base = _serve(tmp_path, monkeypatch)
    try:
        assert _req(base + "/done", token=None)[0] == 401
        assert _req(base + "/ops/hold-pending", "POST", token="bad")[0] == 401
        c, o = _req(base + "/done")
        assert c == 200 and o["count"] == 1 and o["files"][0]["name"] == "a.log"
        c, o = _req(base + "/done/a.log?tail=3")
        assert c == 200 and len(o["lines"]) == 3 and "abcd1234" not in json.dumps(o)
        assert _req(base + "/done/..%2Fsecret")[0] == 400
        assert _req(base + "/done/..%5Csecret")[0] == 400
        assert _req(base + "/done/nope.log")[0] == 404
    finally:
        srv.shutdown()
    log = (tmp_path / "logs" / "ops_hub.log").read_text(encoding="utf-8")
    assert "GET /done" in log and "abcd1234" not in log


def test_hold_pending_moves_not_deletes(tmp_path):
    d = tmp_path / "queue" / "orders"
    d.mkdir(parents=True)
    (d / "x.json").write_text("{}", encoding="utf-8")
    r = ops_hub.hold_pending(tmp_path)
    assert r["ok"] and r["moved"] == ["x.json"]
    assert not (d / "x.json").exists() and (tmp_path / "queue" / "_hold_manual" / "x.json").read_text() == "{}"


def test_kill_only_chat_worker_and_orphan_git(tmp_path):
    procs = [
        {"pid": 10, "ppid": 1, "name": "python.exe", "cmd": "python scripts/github_chat_worker.py"},
        {"pid": 11, "ppid": 999, "name": "git.exe", "cmd": "git pull"},   # 고아
        {"pid": 12, "ppid": 20, "name": "git.exe", "cmd": "git status"},  # 부모 생존 → 보존
        {"pid": 20, "ppid": 1, "name": "python.exe", "cmd": "python studio/worker.py"},
    ]
    killed = []
    r = ops_hub.kill_git_sync(tmp_path, lister=lambda: procs, killer=killed.append)
    assert sorted(killed) == [10, 11] and r["count"] == 2


def test_clear_index_lock_only_without_git(tmp_path):
    (tmp_path / ".git").mkdir()
    lock = tmp_path / ".git" / "index.lock"
    lock.write_text("")
    busy = [{"pid": 1, "ppid": 0, "name": "git.exe", "cmd": ""}]
    r = ops_hub.clear_index_lock(tmp_path, lister=lambda: busy)
    assert not r["removed"] and lock.exists() and "git.exe" in r["first_line"]
    assert ops_hub.clear_index_lock(tmp_path, lister=lambda: [])["removed"] and not lock.exists()


def test_set_env_flag_allowlist_utf8(tmp_path):
    (tmp_path / "studio").mkdir()
    f = tmp_path / "studio" / ENVNAME
    f.write_text("# 한글 주석\nWORKER_GIT_SYNC=1\nX=1\n", encoding="utf-8")
    assert ops_hub.set_env_flag(tmp_path, "WORKER_GIT_SYNC", "0")[0] == 200
    assert ops_hub.set_env_flag(tmp_path, "TG_TOPIC_WARROOM", "123")[0] == 200
    raw = f.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8")
    assert "# 한글 주석" in t and "WORKER_GIT_SYNC=0" in t and "TG_TOPIC_WARROOM=123" in t and "X=1" in t
    assert ops_hub.set_env_flag(tmp_path, "BRIDGE_API_TOKEN", "1")[0] == 400
    assert ops_hub.set_env_flag(tmp_path, "WORKER_GIT_SYNC", "2")[0] == 400
    assert ops_hub.set_env_flag(tmp_path, "TG_TOPIC_WARROOM", "12a")[0] == 400


def test_restart_actions_injected(tmp_path):
    calls = []
    r = ops_hub.restart_bridge(tmp_path, sched=lambda *a: (calls.append(a) or (0, "")))
    assert r["ok"] and calls[0][0] == "/End" and calls[1][0] == "/Run"
    spawned = []
    assert ops_hub.restart_mini_bridge(tmp_path, spawn=spawned.append)["ok"] and "shorts-mini-bridge" in spawned[0]


def test_stale_index_lock_and_retry(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    lock = tmp_path / ".git" / "index.lock"
    lock.write_text("")
    assert gitlock.clear_stale_index_lock(tmp_path, running=lambda: False) == "young"
    old = time.time() - 120
    os.utime(lock, (old, old))
    assert gitlock.clear_stale_index_lock(tmp_path, running=lambda: True) == "git_running" and lock.exists()
    assert gitlock.clear_stale_index_lock(tmp_path, running=lambda: False) == "removed" and not lock.exists()

    lock.write_text("")
    os.utime(lock, (old, old))
    monkeypatch.setattr(gitlock, "git_running", lambda: False)

    class R:
        def __init__(self, rc, err):
            self.returncode, self.stdout, self.stderr = rc, b"", err

    seq = [R(128, b"fatal: Unable to create '.git/index.lock': File exists"), R(0, b"")]
    n = []
    rc, _ = gitlock.run_git_retry(["status"], tmp_path, runner=lambda a: (n.append(a) or seq.pop(0)))
    assert rc == 0 and len(n) == 2 and not lock.exists()


def test_worker_git_sync_default_off(monkeypatch):
    from studio import worker
    monkeypatch.delenv("WORKER_GIT_SYNC", raising=False)
    assert worker.git_sync_enabled() is False
    monkeypatch.setenv("WORKER_GIT_SYNC", "1")
    assert worker.git_sync_enabled() is True
