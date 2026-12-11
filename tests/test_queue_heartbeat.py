"""#190 heartbeat."""
import json
import os
from datetime import datetime, timedelta

from studio.queue import heartbeat as hbm
from studio.queue.model import fmt


def test_heartbeat_updates_last_beat_every_tick_but_last_success_only_on_success(tmp_path):
    t = [datetime(2026, 12, 11, 12, 0, 0)]
    hb = hbm.Heartbeat(tmp_path / hbm.NAME, clock=lambda: t[0], pid=5)
    hb.beat()
    for _ in range(2):
        t[0] += timedelta(seconds=30)
        hb.beat()
        d = hbm.read_heartbeat(hb.path)
        assert d["last_beat"] == fmt(t[0]) and d["last_success"] is None
    hb.success()
    done = fmt(t[0])
    t[0] += timedelta(seconds=30)
    hb.beat()
    d = hbm.read_heartbeat(hb.path)
    assert d["last_success"] == done and d["last_beat"] == fmt(t[0]) and d["schema"] == "queue_heartbeat_v1"


def test_heartbeat_atomic_write_no_partial_json(tmp_path, monkeypatch):
    p = tmp_path / hbm.NAME
    assert hbm.write_heartbeat({"n": 1}, p)

    def boom(*a):
        raise OSError("disk")

    monkeypatch.setattr(os, "replace", boom)
    assert hbm.write_heartbeat({"n": 2}, p) is False
    assert json.loads(p.read_text(encoding="utf-8")) == {"n": 1}
    assert list(tmp_path.glob("*.part")) == []
