from __future__ import annotations

import json
import datetime
from pathlib import Path
from studio.publish_times import planned_times
from studio.publish_schedule import LATE_SKIP_MIN

def _rows(root) -> list[dict]:
    """root/'blog_auto'/"state"/"ledger.jsonl" 를 줄 단위 json 으로 읽는다. 없음/깨진 줄은 무시(예외 금지)."""
    if root is None:
        root = Path(".")
    path = root / "blog_auto" / "state" / "ledger.jsonl"
    if not path.exists():
        return []
    try:
        with path.open() as f:
            return [json.loads(line) for line in f if line.strip()]
    except Exception:
        return []

def due_slots(now, *, cfg=None, rows=None, retry_failed=False, root=None) -> list[dict]:
    """now 는 naive datetime. cfg None 이면 planned_times 기본값을 쓰고 kill_switch/enabled 는 cfg(없으면 DEFAULT 와 같은 True/False) 로 본다 — cfg 가 없으면 `from studio.publish_schedule import load_schedule` 로 읽는다."""
    if cfg is None:
        from studio.publish_schedule import load_schedule
        cfg = load_schedule()
    if cfg.get("kill_switch", False) or not cfg.get("enabled", True):
        return []
    if rows is None:
        rows = _rows(root)
    day = now.strftime("%Y-%m-%d")
    planned = planned_times(day, cfg)
    result = []
    for p in planned:
        try:
            target = datetime.datetime.strptime(p["target_at"], "%Y-%m-%d %H:%M")
        except Exception:
            continue
        if target <= now <= target + datetime.timedelta(minutes=LATE_SKIP_MIN):
            if not any(r["date"] == day and r["slot"] == p["slot"] and r["state"] == "published" for r in rows):
                result.append({"slot": p["slot"], "channel": p.get("channel", ""), "target_at": p["target_at"], "reason": "due"})
    if retry_failed:
        yesterday = now - datetime.timedelta(days=1)
        failed_rows = [r for r in rows if r["date"] in (yesterday.strftime("%Y-%m-%d"), day) and r["state"] == "failed"]
        published_slots = set((r["date"], r["slot"])
                              for r in rows if r["state"] == "published")
        for r in failed_rows:
            date, slot = r["date"], r["slot"]
            if (date, slot) in published_slots:
                continue
            result.append({"slot": slot, "channel": "", "target_at": "", "reason": "retry"})
    return result

def skip_reasons(now, *, cfg, rows) -> list[dict]:
    """오늘 planned 슬롯 중: target<=now 이고 오늘 published 행 있음 -> {"slot","channel","reason":"already_published"}; published 아닌데 now > target+LATE_SKIP_MIN분 -> {"slot","channel","reason":"late_skip"}. 그 외(아직 시각 전·due)는 넣지 않는다."""
    day = now.strftime("%Y-%m-%d")
    planned = planned_times(day, cfg)
    result = []
    for p in planned:
        try:
            target = datetime.datetime.strptime(p["target_at"], "%Y-%m-%d %H:%M")
        except Exception:
            continue
        if target <= now:
            if any(r["date"] == day and r["slot"] == p["slot"] and r["state"] == "published" for r in rows):
                result.append({"slot": p["slot"], "channel": p.get("channel", ""), "reason": "already_published"})
            elif now > target + datetime.timedelta(minutes=LATE_SKIP_MIN):
                result.append({"slot": p["slot"], "channel": p.get("channel", ""), "reason": "late_skip"})
    return result