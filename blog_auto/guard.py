"""락·멱등·킬스위치·active_from·시간창. 통과하면 None, 막히면 status 문자열."""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

from . import config, ledger, slots

LOCK = config.STATE_DIR / "run.lock"
STALE_MIN = 90


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        if os.name == "nt":
            import ctypes
            h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            ctypes.windll.kernel32.CloseHandle(h)
            return True
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def acquire_lock(slot: str, now: datetime, path=None, alive=pid_alive) -> bool:
    path = path or LOCK
    cur = config.read_json(path)
    if cur:
        try:
            age = now - datetime.fromisoformat(cur.get("started_at"))
        except (TypeError, ValueError):
            age = timedelta(days=1)
        if alive(int(cur.get("pid", 0))) and age < timedelta(minutes=STALE_MIN):
            return False
    config.write_json(path, {"pid": os.getpid(), "slot": slot, "started_at": now.isoformat(timespec="seconds")})
    return True


def release_lock(path=None) -> None:
    try:
        (path or LOCK).unlink()
    except OSError:
        pass


def check(slot: str, now: datetime, cfg: dict, rows: list[dict], *, force=False, again=False, dry=False, date_str=None,
          allowed_slots: list[str] | None = None, hold: list[str] | None = None) -> str | None:
    """-> None(통과) | disabled | mode_hold | not_active | outside_window | already_published"""
    date_str = date_str or now.strftime("%Y-%m-%d")
    if dry:                        # 드라이런·preflight 는 아무것도 발행하지 않으므로 시간 제약 없음
        return None
    if not cfg.get("enabled", False) or cfg.get("kill_switch", False):
        return "disabled"
    sc = cfg.get("slots", {}).get(slot)
    if not sc or sc.get("enabled") is False:
        return "disabled"
    if ledger.is_published(date_str, slot, rows) and not again:
        return "already_published"
    if not force:
        if slot in (hold or []) or (allowed_slots is not None and slot not in allowed_slots):
            return "mode_hold"
        af = slots.active_from(slot, cfg)
        if af and now < af:
            return "not_active"
        if not slots.in_window(slot, now, cfg):
            return "outside_window"
    return None
