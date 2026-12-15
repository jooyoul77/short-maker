from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from studio.publish_due import due_slots, skip_reasons, _rows
from studio.publish_status import record_status
from studio.publish_schedule import load_schedule

try:
    from blog_auto.run import run_slot as _run_slot
    from blog_auto.guard import check as _check
except ImportError:
    _run_slot = None
    _check = None

def default_runner(cmd, *, cwd=None, timeout=None):
    return subprocess.run(cmd, cwd=cwd, timeout=timeout, capture_output=True, text=True, encoding="utf-8", errors="replace")

def run(channel="all", *, dry_run=True, retry_failed=False, force=False, now=None, root=None, runner=None, slot_runner=None, guard_check=None, alert=None, status_path=None) -> dict:
    """Returns {"ok", "dry_run", "ran": [...], "skipped": [{"slot", "reason"}], "failed": [...], "needs_login": [...], "planned": [...]}"""
    
    if root is None:
        from studio.core.paths import ROOT
        root = ROOT
    
    root = Path(root)
    now = now or datetime.now()
    
    runner = runner or default_runner
    slot_runner = slot_runner or _run_slot
    guard_check = guard_check or _check
    alert = alert or (lambda *args, **kwargs: None)
    
    if status_path is None:
        status_path = root / "state" / "publish_status.json"
    
    ran, failed, needs_login = [], [], []
    
    try:
        cfg = load_schedule(root / "config" / "publish_schedule.json")
    except FileNotFoundError:
        cfg = {}
    
    day = now.strftime("%Y-%m-%d")
    
    try:
        from studio.publish_times import planned_times
        planned = planned_times(day, cfg)
    except ImportError:
        planned = []
    
    if channel == "all":
        planned = planned
    else:
        planned = [p for p in planned if p["channel"] == channel]
    
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "planned": planned,
            "ran": [],
            "skipped": [],
            "failed": [],
            "needs_login": []
        }
    
    if cfg.get("kill_switch") or not cfg.get("enabled", True):
        return {
            "ok": False,
            "dry_run": False,
            "planned": planned,
            "ran": [],
            "skipped": [{"slot": "*", "reason": "disabled"}],
            "failed": [],
            "needs_login": []
        }
    
    state_dir = root / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    
    lock_file = state_dir / "publish_all.lock"
    
    try:
        if lock_file.exists():
            with lock_file.open() as f:
                content = f.read()
            if content:
                return {
                    "ok": False,
                    "dry_run": False,
                    "planned": planned,
                    "ran": [],
                    "skipped": [{"slot": "*", "reason": "locked"}],
                    "failed": [],
                    "needs_login": []
                }
        
        with lock_file.open("w") as f:
            f.write(f"{os.getpid()} {datetime.now()}")
    
    except Exception:
        pass
    
    try:
        rows = _rows(root)
        skipped = skip_reasons(now, cfg=cfg, rows=rows)
        
        planned_slots = {p["slot"] for p in planned}
        
        if channel != "all":
            skipped = [s for s in skipped if s["slot"] in planned_slots]
        
        targets = due_slots(now, cfg=cfg, rows=rows, retry_failed=retry_failed, root=root)
        
        if channel != "all":
            targets = [t for t in targets if t.get("slot") in planned_slots]
        
        for t in targets:
            slot = t.get("slot", "")
            ch = t.get("channel", "") or next((p["channel"] for p in planned if p["slot"] == slot), "")
            if ch not in ["naver", "blogger"]:
                skipped.append({"slot": slot, "reason": "blog_auto 없음"})
                continue
            
            if slot_runner is None or guard_check is None:
                skipped.append({"slot": slot, "reason": "blog_auto 없음"})
                continue
            
            try:
                blog_config_path = root / "blog_auto" / "config" / "blog_auto_schedule.json"
                blog_config = json.load(blog_config_path.open()) if blog_config_path.exists() else {}
            except Exception:
                blog_config = {}
            
            g = guard_check(slot, now, blog_config, rows)
            
            if g == "outside_window":
                force_ = True
            elif g is None:
                force_ = force
            else:
                skipped.append({"slot": slot, "reason": g})
                continue
            
            try:
                res = slot_runner(slot, now, publish=True, force=force_)
            except Exception as e:
                res = {"ok": False, "state": str(e)}
            
            state = str(res.get("state", ""))
            
            if "needs_login" in state:
                needs_login.append({"slot": slot, "reason": state})
            elif state in ("failed", "error") or not res.get("ok"):
                failed.append({"slot": slot, "reason": state})
            else:
                ran.append({"slot": slot, "reason": state})
            
            record_status({
                "at": now.isoformat(timespec="seconds"),
                "channel": ch,
                "action": "run",
                "ok": res.get("ok", False),
                "state": state,
                "subject": slot,
                "detail": res.get("detail", ""),
                "report": res.get("report", "")
            }, path=status_path)
            
            if state in ("failed", "error") or not res.get("ok"):
                try:
                    alert("publish_failed", slot, state, source="publish_all")
                except Exception:
                    pass
            
            if "needs_login" in state:
                try:
                    alert("needs_login", slot, state, source="publish_all")
                except Exception:
                    pass
        
        if channel == "littly":
            if retry_failed:
                try:
                    status_path = status_path or (root / "state" / "publish_status.json")
                    with status_path.open() as f:
                        runs = json.load(f).get("runs", [])
                    
                    last_littly = next((x for x in reversed(runs) if x.get("subject") == "littly"), None)
                    
                    if last_littly and last_littly.get("state") == "needs_login":
                        skipped.append({"slot": "littly", "reason": "needs_login"})
                        return {"ok": True, "dry_run": False, "planned": planned, "ran": ran, "skipped": skipped, "failed": failed, "needs_login": needs_login}
                except Exception:
                    pass
            
            try:
                r = runner([sys.executable, "scripts/littly_sync.py", "--list"], cwd=str(root), timeout=300)
                
                if r.returncode == 2:
                    needs_login.append({"slot": "littly", "reason": "needs_login"})
                elif r.returncode == 0:
                    ran.append({"slot": "littly", "reason": "ran"})
                else:
                    failed.append({"slot": "littly", "reason": r.stderr[:200]})
            except Exception as e:
                failed.append({"slot": "littly", "reason": str(e)})
            
            if channel == "littly":
                record_status({
                    "at": now.isoformat(timespec="seconds"),
                    "channel": "littly",
                    "action": "run",
                    "ok": r.returncode == 0,
                    "state": "ran" if r.returncode == 0 else ("needs_login" if r.returncode == 2 else "failed"),
                    "subject": "littly",
                    "detail": r.stdout,
                    "report": r.stderr
                }, path=status_path)
            
            if r.returncode not in (0, 2):
                try:
                    alert("publish_failed", "littly", r.stderr[:200], source="publish_all")
                except Exception:
                    pass
            
            if r.returncode == 2:
                try:
                    alert("needs_login", "littly", "needs_login", source="publish_all")
                except Exception:
                    pass
    
    finally:
        try:
            lock_file.unlink()
        except Exception:
            pass
    
    ok = not failed and not needs_login
    
    return {
        "ok": ok,
        "dry_run": False,
        "planned": planned,
        "ran": ran,
        "skipped": skipped,
        "failed": failed,
        "needs_login": needs_login
    }