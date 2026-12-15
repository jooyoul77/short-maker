"""Publish all helper utilities."""
from __future__ import annotations
import argparse
import copy
import json
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from studio import alerts

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "publish_status_v1"
CHANNELS = ("youtube", "naver", "blogger", "littly")
SCHEDULE_FILE = ROOT / "config" / "publish_schedule.json"
STATUS_FILE = ROOT / "state" / "publish_status.json"
LATE_SKIP_MIN = 90
RUNS_MAX = 200
MIN_GAP_MIN = 5
LOCK_STALE_MIN = 90

DEFAULT_SCHEDULE = {
    "schema": "publish_schedule_v1",
    "enabled": True,
    "kill_switch": False,
    "seed": "v1",
    "timezone": "Asia/Seoul",
    "slots": {
        "blogger_0800": {
            "channel": "blogger",
            "base": "08:00",
            "jitter": {"min": 0, "max": 30},
        },
        "naver_1030": {
            "channel": "naver",
            "base": "10:30",
            "jitter": {"min": -15, "max": 25},
        },
        "magazine_sat": {
            "channel": "naver",
            "base": "11:00",
            "weekday": 5,
            "jitter": {"min": -15, "max": 25},
        },
        "naver_1500": {
            "channel": "naver",
            "base": "15:00",
            "jitter": {"min": -15, "max": 25},
        },
        "naver_1930": {
            "channel": "naver",
            "base": "19:30",
            "jitter": {"min": -15, "max": 25},
        },
    },
}

def load_schedule(path: Path | None = None) -> dict:
    p = path or SCHEDULE_FILE
    try:
        with p.open() as f:
            data = json.load(f)
        if isinstance(data.get("slots"), dict):
            if "enabled" not in data:
                data["enabled"] = True
            return data
    except Exception:
        pass
    return copy.deepcopy(DEFAULT_SCHEDULE)

def jitter_for(slot: str, day: str, cfg: dict) -> int:
    sc = cfg["slots"].get(slot, {})
    jitter_cfg = sc.get("jitter")
    if isinstance(jitter_cfg, dict):
        lo = int(jitter_cfg.get("min", 0))
        hi = int(jitter_cfg.get("max", 0))
        if lo > hi:
            lo, hi = hi, lo
    else:
        return 0
    seed = str(cfg.get("seed", "v1"))
    rnd = random.Random(f"{seed}:{day}:{slot}")
    return rnd.randint(lo, hi)
def _target(day: str, base: str, jitter: int) -> datetime:\n    dt = datetime.strptime(f\"{day} {base}\", \"%Y-%m-%d %H:%M\")\n    return dt + timedelta(minutes=jitter)\n\ndef _avoid_round(t: datetime) -> datetime:\n    for _ in range(3):\n        if t.minute % 5 == 0:\n            t += timedelta(minutes=1)\n        else:\n            break\n    return t\n\ndef planned_times(day: str, cfg: dict | None = None) -> list[dict]:\n    if cfg is None:\n        cfg = load_schedule()\n    slots = cfg.get(\"slots\", [])\n    results = []\n    prev = None\n    for sc in sorted(slots, key=lambda s: _target(day, s[\"base\"], jitter_for(s, day, cfg))):\n        if not sc.get(\"enabled\", True):\n            continue\n        if \"weekday\" in sc and datetime.strptime(day, \"%Y-%m-%d\").weekday() != sc[\"weekday\"]:\n            continue\n        jit = jitter_for(sc, day, cfg)\n        raw = _target(day, sc[\"base\"], jit)\n        t = _avoid_round(raw)\n        if prev is not None and (t - prev) < timedelta(minutes=MIN_GAP_MIN):\n            t = _avoid_round(prev + timedelta(minutes=7))\n        results.append({\n            \"slot\": sc.get(\"slot\"),\n            \"channel\": sc.get(\"channel\"),\n            \"base_at\": sc.get(\"base\"),\n            \"jitter_min\": jit,\n            \"target_at\": t.strftime(\"%Y-%m-%d %H:%M\")\n        })\n        prev = t\n    return results\n\n# ==== 362 APPEND ====