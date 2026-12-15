from __future__ import annotations

import random
import datetime
from studio.publish_schedule import DEFAULT_SCHEDULE

def jitter_for(slot: str, day: str, cfg: dict) -> int:
    if "jitter" not in cfg["slots"][slot]:
        return 0
    jitter = cfg["slots"][slot]["jitter"]
    lo = jitter["min"]
    hi = jitter["max"]
    return random.Random(f"{cfg.get('seed','v1')}:{day}:{slot}").randint(lo, hi)

def planned_times(day, cfg: dict | None = None) -> list[dict]:
    if cfg is None:
        cfg = DEFAULT_SCHEDULE
    if isinstance(day, datetime.datetime):
        dt = day
    else:
        dt = datetime.datetime.strptime(str(day)[:10], "%Y-%m-%d")
    day = dt.strftime("%Y-%m-%d")
    weekday = dt.weekday()
    
    def _fix(dt: datetime.datetime) -> datetime.datetime:
        while dt.minute % 5 == 0:
            dt += datetime.timedelta(minutes=1)
            if dt.minute % 5 == 0:
                dt += datetime.timedelta(minutes=1)
                if dt.minute % 5 == 0:
                    dt += datetime.timedelta(minutes=1)
        return dt
    
    times = []
    for slot_name, slot in cfg["slots"].items():
        if not slot.get("enabled", True) or ("weekday" in slot and slot["weekday"] != weekday):
            continue
        
        base = datetime.datetime.strptime(slot["base"], "%H:%M").time()
        base_dt = datetime.datetime.combine(dt.date(), base)
        
        jitter = jitter_for(slot_name, day, cfg)
        target_dt = base_dt + datetime.timedelta(minutes=jitter)
        target_dt = _fix(target_dt)
        
        times.append({
            "slot": slot_name,
            "channel": slot.get("channel", "default"),
            "base_at": base.strftime("%H:%M"),
            "jitter_min": jitter,
            "target_at": target_dt.strftime("%Y-%m-%d %H:%M")
        })
    
    times.sort(key=lambda x: x["target_at"])
    
    for i in range(1, len(times)):
        prev = times[i-1]["target_at"]
        curr = times[i]["target_at"]
        prev_dt = datetime.datetime.strptime(prev, "%Y-%m-%d %H:%M")
        curr_dt = datetime.datetime.strptime(curr, "%Y-%m-%d %H:%M")
        
        if (curr_dt - prev_dt).total_seconds() / 60 < 5:
            times[i]["target_at"] = (curr_dt + datetime.timedelta(minutes=7)).strftime("%Y-%m-%d %H:%M")
            times[i]["target_at"] = _fix(datetime.datetime.strptime(times[i]["target_at"], "%Y-%m-%d %H:%M"))
            
    return [ {
        "slot": t["slot"],
        "channel": t["channel"],
        "base_at": t["base_at"],
        "jitter_min": t["jitter_min"],
        "target_at": t["target_at"]
    } for t in times ]