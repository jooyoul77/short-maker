"""테스트용 가짜 환경을 임시 폴더에 만든다. 실제 D:/G: 에는 닿지 않는다."""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import settings  # noqa: E402

# 고정 시각을 쓰면 실제 시계가 그 시각을 지나는 순간부터 하트비트가 늙어 test_healthy_screen 이 빨강이 된다
# (2026-12-14 01:05 이후 항상 실패). 테스트는 '방금 수집한 상태'를 보는 것이므로 실행 시각을 쓴다.
NOW = datetime.now()


def ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


class Env:
    def __init__(self, tmp: Path):
        self.root = tmp / "root"
        self.q = tmp / "queue"
        for d in ("output/worker", "queue/dead_letter"):
            (self.root / d).mkdir(parents=True)
        for d in ("done", "processing", "failed"):
            (self.q / d).mkdir(parents=True)
        self.db = tmp / "t.db"
        self.cfg_path = tmp / "config.json"
        base = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text(encoding="utf-8"))
        base["paths"]["root"] = str(self.root)
        base["paths"]["queue_dir"] = str(self.q)
        base["paths"]["db"] = str(self.db)
        self.cfg_path.write_text(json.dumps(base), encoding="utf-8")
        self.heartbeat(NOW - timedelta(seconds=10))
        self.progress("done", NOW - timedelta(minutes=3))
        self.queue_state(0)
        self.wlog("[%s] 워커 시작. 큐: x\n" % ts(NOW - timedelta(hours=1)))
        self.watchdog("ok: 정상")
        (self.root / "output/worker/alerts.jsonl").write_text("", encoding="utf-8")

    def cfg(self):
        return settings.load(self.cfg_path)

    def heartbeat(self, beat, fails=0, pending=0):
        (self.root / "output/worker/heartbeat.json").write_text(json.dumps({
            "schema": "queue_heartbeat_v1", "last_beat": ts(beat), "consecutive_failures": fails,
            "queue": {"pending": pending, "processing": 0}, "current": None}), encoding="utf-8")

    def progress(self, status, updated):
        (self.root / "output/worker/progress.json").write_text(json.dumps({
            "task": "t", "percent": 50, "stage": "s", "status": status, "updated_at": ts(updated)}), encoding="utf-8")

    def queue_state(self, fails, items=None):
        (self.root / "queue/state.json").write_text(json.dumps({
            "schema": "queue_state_v1", "items": items or {}, "counters": {"consecutive_failures": fails}, "archive": []}),
            encoding="utf-8")

    def wlog(self, text, mode="w"):
        with open(self.root / "output/worker/worker.log", mode, encoding="utf-8") as f:
            f.write(text)

    def watchdog(self, line, at=NOW):
        (self.root / "output/worker/watchdog.log").write_text("[%s] %s\n" % (ts(at), line), encoding="utf-8")

    def dead(self, name, err=None):
        (self.root / "queue/dead_letter" / name).write_text("{}", encoding="utf-8")
        if err is not None:
            (self.root / "queue/dead_letter" / (name + ".error.json")).write_text(err, encoding="utf-8")

    def root_task(self, name, age_min, done_as=None):
        p = self.q / name
        p.write_text("x", encoding="utf-8")
        t = (NOW - timedelta(minutes=age_min)).timestamp()
        os.utime(p, (t, t))
        if done_as:
            (self.q / "done" / done_as).write_text("x", encoding="utf-8")


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)
