# -*- coding: utf-8 -*-
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import worker_watchdog as ww  # noqa: E402

NOW = datetime(2026, 12, 14, 12, 0, 0)


def mk(tmp_path, name, age_min, status="done"):
    q = tmp_path / "q"
    (q / "rendered").mkdir(parents=True)
    (q / "done").mkdir()
    w = tmp_path / "w"
    w.mkdir()
    (w / "worker.pid").write_text("1")
    (q / "rendered" / "progress.json").write_text(json.dumps(
        {"task": "t", "status": status, "updated_at": (NOW - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")}))
    f = q / name
    f.write_text("x")
    t = (NOW - timedelta(minutes=age_min)).timestamp()
    os.utime(f, (t, t))
    return q, w


def ev(q, w, **kw):
    return ww.evaluate(q, w, NOW, alive=lambda p: True, **kw)[0]


def test_done_log_ignored(tmp_path):
    q, w = mk(tmp_path, "claude_task_999_x.txt", 90)
    (q / "done" / "20261211-100100_claude_task_999_x_result.log").write_text("r")
    assert ev(q, w, qstate=None) == "ok"


def test_conflict_copy_ignored(tmp_path):
    q, w = mk(tmp_path, "claude_task_299_x (1).txt", 90)
    assert ev(q, w, done={"claude_task_299_x.txt"}, qstate=None) == "ok"


def test_queue_empty_is_ok(tmp_path):
    q, w = mk(tmp_path, "claude_task_320_y.txt", 90)
    assert ev(q, w, done=set(), qstate={"pending": 0, "processing": 0, "failed": 0}) == "ok"


def test_real_pending_stalls(tmp_path):
    q, w = mk(tmp_path, "claude_task_321_z.txt", 60)
    assert ev(q, w, done=set(), qstate={"pending": 1, "processing": 0, "failed": 0}) == "stall"


def test_old_env_stalls(tmp_path):
    q, w = mk(tmp_path, "claude_task_321_z.txt", 90)
    assert ev(q, w, done=set(), qstate=None) == "stall"


def test_base_name():
    assert ww.base_name("a (1).txt") == "a.txt"
    assert ww.base_name("a(2).txt") == "a.txt"
    assert ww.base_name("a - 복사본.txt") == "a.txt"
    assert ww.base_name("a.txt") == "a.txt"


def test_auto_restart_held_when_heartbeat_fresh(tmp_path, monkeypatch):
    q, w = mk(tmp_path, "claude_task_1_a.txt", 90)
    real_now = datetime.now()
    (w / "heartbeat.json").write_text(json.dumps(
        {"last_beat": (real_now - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S"), "pid": 1}))
    (w / "watchdog_state.json").write_text(json.dumps({"streak": 1, "last_alert": {}}))
    monkeypatch.setattr(ww, "WORKER_DIR", w)
    monkeypatch.setattr(ww, "evaluate", lambda *a, **k: ("stall", "x"))
    monkeypatch.setattr(ww, "notify", lambda *a, **k: None)
    monkeypatch.setattr(ww, "pid_alive", lambda p: True)
    calls = []
    monkeypatch.setattr(ww.subprocess, "Popen", lambda *a, **k: calls.append(a))
    args = type("A", (), dict(queue=str(q), pending_min=10, max_run_hours=6, realert_min=60, auto_restart=True))()
    ww.run(args)
    assert calls == []
