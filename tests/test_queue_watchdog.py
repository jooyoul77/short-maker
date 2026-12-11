"""#190 독립 워치독. 시계·프로세스·알림·스케줄러는 모두 가짜."""
import json
from datetime import datetime, timedelta

from studio.queue import heartbeat as hbm
from studio.queue.model import fmt, parse, write_json
from studio.queue.status import WD_STATE
from studio.queue.watchdog import Watchdog

BASE = datetime(2026, 12, 11, 12, 0, 0)


class Rig:
    def __init__(self, tmp_path, beat_min=0, pid_up=True, locked=False, **summary):
        self.t, self.sent, self.cmds, self.pid_up = BASE, [], [], pid_up
        self.dir = tmp_path
        self.beat(beat_min)
        self.summary = dict({"pending": 0, "processing": 0, "failed": 0, "oldest_pending_min": 0, "dead_keys": []},
                            **summary)
        self.revive = False

        def run(args):
            self.cmds.append(args)
            if args[0] == "schtasks" and self.revive:
                self.beat(0)
                self.pid_up = True
            return 0, ""

        self.w = Watchdog(tmp_path, lambda: self.summary, lambda: self.t, lambda p: self.pid_up, lambda: locked, run,
                          lambda s: None, lambda k, x: self.sent.append((k, x)) or "ok")

    def beat(self, minutes_ago):
        write_json(self.dir / hbm.NAME, {"pid": 7, "last_beat": fmt(self.t - timedelta(minutes=minutes_ago))})

    def state(self):
        return json.loads((self.dir / WD_STATE).read_text(encoding="utf-8"))


def test_fresh_heartbeat_is_ok(tmp_path):
    r = Rig(tmp_path)
    assert r.w.once() == "ok" and r.sent == [] and r.cmds == []


def test_stale_11min_triggers_down_alert(tmp_path):
    r = Rig(tmp_path, beat_min=11)
    assert r.w.once() == "down" and r.sent[0][0] == "worker_down"
    assert ["schtasks", "/Run", "/TN", "shorts-queue-worker"] in r.cmds


def test_dead_pid_triggers_down(tmp_path):
    assert Rig(tmp_path, beat_min=3, pid_up=False).w.once() == "down"


def test_backoff_sequence_1_2_5(tmp_path):
    r = Rig(tmp_path, beat_min=11)
    waits = []
    for _ in range(3):
        r.w.once()
        nxt = parse(r.state()["next_attempt_at"])
        waits.append((nxt - r.t).total_seconds() / 60)
        r.t = nxt
    assert waits == [1, 2, 5]


def test_three_failed_restarts_suspend_and_alert(tmp_path):
    r = Rig(tmp_path, beat_min=11)
    for _ in range(3):
        r.w.once()
        r.t = parse(r.state()["next_attempt_at"])
    assert r.state()["suspended"] and "3회 실패" in r.sent[-1][1]
    n = len(r.cmds)
    r.t += timedelta(minutes=30)
    assert r.w.once() == "suspended" and len(r.cmds) == n


def test_queue_stall_31min_alerts_and_does_not_repeat_within_60min(tmp_path):
    r = Rig(tmp_path, pending=1, oldest_pending_min=31)
    assert r.w.once() == "stall"
    r.t += timedelta(minutes=30)
    r.beat(0)
    r.w.once()
    assert [k for k, _ in r.sent] == ["queue_stall"]
    r.t += timedelta(minutes=31)
    r.beat(0)
    r.w.once()
    assert len(r.sent) == 2


def test_only_three_kinds_send_telegram(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    ok = Rig(tmp_path / "a", processing=1, pending=2, oldest_pending_min=90)
    ok.w.once()
    assert ok.sent == []                                   # 정상(긴 작업 중)
    r = Rig(tmp_path / "b", beat_min=11)
    r.revive = True
    assert r.w.once() == "ok" and [k for k, _ in r.sent] == ["worker_down"]   # 재시작 성공은 추가 전송 없음
    r.t += timedelta(minutes=1)
    r.beat(0)
    r.w.once()
    assert len(r.sent) == 1                                # 복구도 전송 없음


def test_recovery_resets_backoff_and_suspend(tmp_path):
    r = Rig(tmp_path, beat_min=11)
    write_json(tmp_path / WD_STATE, {"attempts": 3, "suspended": True, "next_attempt_at": fmt(BASE)})
    r.beat(0)
    assert r.w.once() == "ok"
    assert r.state()["attempts"] == 0 and r.state()["suspended"] is False


def test_legacy_worker_without_heartbeat_is_not_killed(tmp_path):
    r = Rig(tmp_path, locked=True)
    (tmp_path / hbm.NAME).unlink()
    assert r.w.once() == "legacy" and r.cmds == [] and r.sent == []


def test_missing_heartbeat_waits_2min_before_down(tmp_path):
    r = Rig(tmp_path)
    (tmp_path / hbm.NAME).unlink()
    assert r.w.once() == "starting" and r.cmds == [] and r.sent == []
    r.t += timedelta(minutes=2)
    assert r.w.once() == "down" and r.sent[0][0] == "worker_down"
