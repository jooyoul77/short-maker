from __future__ import annotations

import json
import copy
import datetime
from pathlib import Path
from studio.core.paths import ROOT

SCHEMA = "publish_status_v1"
CHANNELS = ("youtube","naver","blogger","littly")
LATE_SKIP_MIN = 90
RUNS_MAX = 200
SCHEDULE_FILE = ROOT / "config" / "publish_schedule.json"
STATUS_FILE = ROOT / "state" / "publish_status.json"

DEFAULT_SCHEDULE = {
    "schema": "publish_schedule_v1",
    "enabled": True,
    "kill_switch": False,
    "seed": "v1",
    "timezone": "Asia/Seoul",
    "slots": {
        "blogger_0800": {"channel": "blogger", "base": "08:00", "jitter": {"min": 0, "max": 30}},
        "naver_1030": {"channel": "naver", "base": "10:30", "jitter": {"min": -15, "max": 25}},
        "magazine_sat": {"channel": "naver", "base": "11:00", "weekday": 5, "jitter": {"min": -15, "max": 25}},
        "naver_1500": {"channel": "naver", "base": "15:00", "jitter": {"min": -15, "max": 25}},
        "naver_1930": {"channel": "naver", "base": "19:30", "jitter": {"min": -15, "max": 25}}
    }
}

def load_schedule(path=None) -> dict:
    if path is None:
        path = SCHEDULE_FILE
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and data.get("schema") == "publish_schedule_v1":
                return data
    except (FileNotFoundError, json.JSONDecodeError, TypeError):
        pass
    return copy.deepcopy(DEFAULT_SCHEDULE)