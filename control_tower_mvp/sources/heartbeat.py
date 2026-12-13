"""4-1 하트비트(heartbeat.json) / 4-2 진행 상태(progress.json). 읽기 전용."""
from __future__ import annotations

from util import age_sec, parse_ts, read_json

EXPECTED_SCHEMA = "queue_heartbeat_v1"


def read(path, now) -> dict:
    d = read_json(path)
    if not isinstance(d, dict) or d.get("schema") != EXPECTED_SCHEMA:
        raise ValueError(f"형식 불일치(schema={d.get('schema') if isinstance(d, dict) else type(d).__name__!r}, 기대값 {EXPECTED_SCHEMA})")
    beat = parse_ts(d.get("last_beat"))
    q = d.get("queue") if isinstance(d.get("queue"), dict) else {}
    fails = d.get("consecutive_failures")
    return {
        "ok": True,
        "last_beat": d.get("last_beat"),
        "age_sec": age_sec(now, beat),
        "last_success": d.get("last_success"),
        "current": d.get("current"),
        "pending": q.get("pending"),
        "processing": q.get("processing"),
        "consecutive_failures": fails if isinstance(fails, int) else None,
        "started_at": d.get("started_at"),
        "pid": d.get("pid"),
    }


def read_progress(path, now) -> dict:
    d = read_json(path)
    if not isinstance(d, dict) or "status" not in d:
        raise ValueError("형식 불일치(progress.json 에 status 가 없음)")
    upd = parse_ts(d.get("updated_at"))
    return {
        "ok": True,
        "task": d.get("task"),
        "percent": d.get("percent"),
        "stage": d.get("stage"),
        "status": d.get("status"),
        "started_at": d.get("started_at"),
        "updated_at": d.get("updated_at"),
        "age_sec": age_sec(now, upd),
    }
