import copy
import os
from datetime import datetime

from blog_auto import config, guard

CFG = config.read_json(config.SCHEDULE_FILE)
NOW = datetime(2026, 12, 14, 10, 31)


def chk(slot="naver_1030", now=NOW, cfg=CFG, rows=(), **kw):
    return guard.check(slot, now, cfg, list(rows), **kw)


def test_pass_in_window():
    assert chk() is None


def test_kill_switch_and_enabled():
    c = copy.deepcopy(CFG); c["kill_switch"] = True
    assert chk(cfg=c) == "disabled"
    c = copy.deepcopy(CFG); c["enabled"] = False
    assert chk(cfg=c) == "disabled"
    c = copy.deepcopy(CFG); c["slots"]["blogger_0800"]["enabled"] = False
    assert chk("blogger_0800", datetime(2026, 12, 15, 8, 0), cfg=c) == "disabled"      # 슬롯 enabled=false


def test_active_from_blocks_today():
    assert chk(now=datetime(2026, 12, 13, 10, 30)) == "not_active"
    assert chk(now=datetime(2026, 12, 13, 10, 30), force=True) is None
    assert chk("magazine_sat", datetime(2026, 12, 12, 11, 0)) == "not_active"


def test_outside_window_and_force():
    t = datetime(2026, 12, 14, 12, 0)
    assert chk(now=t) == "outside_window"
    assert chk(now=t, force=True) is None


def test_idempotent_published():
    rows = [{"date": "2026-12-14", "slot": "naver_1030", "state": "published"}]
    assert chk(rows=rows) == "already_published"
    assert chk(rows=rows, force=True) == "already_published"
    assert chk(rows=rows, again=True) is None
    assert chk(rows=[{"date": "2026-12-14", "slot": "naver_1030", "state": "failed"}]) is None


def test_dry_ignores_everything():
    assert chk(now=datetime(2026, 12, 13, 3, 0), dry=True) is None


def test_lock(tmp_path):
    lock = tmp_path / "run.lock"
    assert guard.acquire_lock("a", NOW, lock, alive=lambda p: True)
    assert not guard.acquire_lock("b", NOW, lock, alive=lambda p: True)          # 살아 있는 pid
    assert guard.acquire_lock("b", NOW, lock, alive=lambda p: False)             # 죽은 pid
    guard.release_lock(lock)
    assert not lock.exists()


def test_stale_lock_ignored(tmp_path):
    lock = tmp_path / "run.lock"
    config.write_json(lock, {"pid": os.getpid(), "slot": "x", "started_at": "2026-12-14T08:00:00"})
    assert guard.acquire_lock("b", NOW, lock, alive=lambda p: True)              # 90분 넘음
