"""status.json 조립 (#190): heartbeat + 큐 요약 + 워치독 상태 + 최근 알림."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from . import heartbeat as hbm
from .model import LOCAL_DIR, fmt, read_json, write_json

NAME = "status.json"
WD_STATE = "queue_watchdog_state.json"     # 기존 scripts/worker_watchdog.py 의 watchdog_state.json 과 겹치지 않게


def recent_alerts(local: Path, n: int = 20) -> list[dict]:
    try:
        lines = (local / "alerts.jsonl").read_text(encoding="utf-8").splitlines()[-n:]
        return [json.loads(x) for x in lines]
    except (OSError, ValueError):
        return []


def latest_alert(last: dict, kind: str) -> str | None:
    """`kind` 와 `kind@원인` 키 중 가장 최근 시각."""
    return max((v for k, v in last.items() if k.split("@", 1)[0] == kind and v), default=None)


def build_status(summary: dict, local_dir: Path | None = None, now: datetime | None = None,
                 mirror: Path | None = None) -> dict:
    local = Path(local_dir or LOCAL_DIR)
    now = now or datetime.now()
    hb = hbm.read_heartbeat(local / hbm.NAME) or {}
    wd = read_json(local / WD_STATE, {}) or {}
    last = read_json(local / "alert_last.json", {}) or {}
    data = {"schema": "queue_status_v1", "updated_at": fmt(now),
            "worker": {k: hb.get(k) for k in ("worker_id", "pid", "started_at", "last_beat", "last_success", "current")},
            "queue": {k: summary.get(k) for k in ("pending", "processing", "failed", "done_today", "dead_letter",
                                                  "oldest_pending_min", "git_error")},
            "watchdog": {"level": wd.get("level"), "restarts": wd.get("restarts", 0),
                         "next_attempt_at": wd.get("next_attempt_at"), "suspended": bool(wd.get("suspended")),
                         "last_alert": {k: latest_alert(last, k) for k in ("worker_down", "queue_stall", "dead_letter")}},
            "claude": read_json(local / "claude_usage.json", {}) or {},
            "alerts": recent_alerts(local)}
    write_json(local / NAME, data)
    if mirror and Path(mirror).is_dir():
        write_json(Path(mirror) / NAME, data)
    return data
