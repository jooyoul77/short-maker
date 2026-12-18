#!/usr/bin/env python3
"""Pilot scene driver: sends the 4-stage macros of a recipe to the live bridge
inbox one command at a time (stage by stage or sequentially) and waits for
each result.

Usage (host python, while the live Blender window is open):
    python run_pilot_scale.py --stage 1          # only stage 1 (+ snapshot S1)
    python run_pilot_scale.py --stage 2          # only stage 2
    python run_pilot_scale.py --all              # stages 1 -> 2 -> 3 -> 4
    python run_pilot_scale.py --from-stage 2     # stages 2..4
    python run_pilot_scale.py --all --pause 0.6  # slower live pacing
    python run_pilot_scale.py --status           # bridge heartbeat summary
The bridge must be running (double-click D:\\tools\\3d-studio\\start_live_blender.cmd).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE_ROOT = os.path.join(HERE, "live_macro_bridge")


def _paths():
    b = BRIDGE_ROOT
    return {
        "root": b,
        "inbox": os.path.join(b, "inbox"),
        "outbox": os.path.join(b, "outbox"),
        "status": os.path.join(b, "status.json"),
        "session": os.path.join(b, "session.json"),
        "recipe": os.path.join(b, "macros", "recipes", "pilot_scale_v1.json"),
        "catalog": os.path.join(HERE, "assets", "catalog.json"),
        "base": os.path.join(HERE, "live", "base", "live_base_stage0.blend"),
    }


def _now_iso():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def _read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _atomic_write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = os.path.join(os.path.dirname(path), "." + os.path.basename(path) + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    last = None
    for _ in range(12):
        try:
            os.replace(tmp, path)
            return
        except OSError as e:  # Windows file lock retry
            last = e
            time.sleep(0.05)
    raise last


def _parse_iso(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except Exception:
        return None


def bridge_status(max_age=3.0):
    st = _read_json(_paths()["status"], None)
    if not isinstance(st, dict):
        return None, False, "status.json missing"
    ts = _parse_iso(st.get("updated_at"))
    if ts is None:
        return st, False, "bad updated_at"
    age = (datetime.now(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds()
    return st, age <= max_age, "age %.2fs" % age


def wait_result(outbox, rid, timeout, status_path):
    path = os.path.join(outbox, rid + ".result.json")
    t0 = time.time()
    while time.time() - t0 < timeout:
        res = _read_json(path, None)
        if isinstance(res, dict) and res.get("id") == rid and res.get("status") in ("succeeded", "failed", "cancelled"):
            return res
        if time.time() - t0 > 1.0:
            st = _read_json(status_path, None)
            if isinstance(st, dict):
                ts = _parse_iso(st.get("updated_at"))
                if ts is not None and (datetime.now(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds() > 5.0:
                    return {"status": "failed", "error": {"code": "E_BRIDGE_DEAD", "message": "bridge heartbeat stale (>5s)"}}
        time.sleep(0.05)
    return {"status": "failed", "error": {"code": "E_DRIVER_TIMEOUT", "message": "no result for %s in %.0fs" % (rid, timeout)}}


def send_command(p, cmd, timeout_default=60.0):
    inbox = p["inbox"]
    outbox = p["outbox"]
    name = "%06d_%s.json" % (int(cmd["seq"]), cmd["id"])
    tmp = os.path.join(inbox, "." + name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cmd, f, ensure_ascii=False, indent=2)
    last = None
    for _ in range(12):
        try:
            os.replace(tmp, os.path.join(inbox, name))
            last = None
            break
        except OSError as e:
            last = e
            time.sleep(0.05)
    if last is not None:
        return {"status": "failed", "error": {"code": "E_DRIVER_IO", "message": repr(last)}}
    return wait_result(outbox, cmd["id"], max(timeout_default, float(cmd.get("timeout_sec") or 0) + 5.0), p["status"])


def load_recipe(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def parse_stages(a, recipe):
    all_stages = sorted(int(k) for k in recipe["stages"].keys())
    if a.stage:
        stages = sorted(set(int(s) for s in str(a.stage).split(",") if s.strip()))
    elif a.all:
        stages = all_stages
    elif a.from_stage:
        stages = [s for s in all_stages if s >= int(a.from_stage)]
    else:
        stages = []
    if a.to_stage:
        stages = [s for s in stages if s <= int(a.to_stage)]
    return stages


def run(a):
    p = _paths()
    if a.recipe:
        p["recipe"] = os.path.abspath(a.recipe) if os.path.isabs(a.recipe) or os.path.exists(a.recipe) else os.path.join(p["root"], "macros", "recipes", a.recipe)
    recipe = load_recipe(p["recipe"])
    stages = parse_stages(a, recipe)
    if not stages:
        print("no stage selected: use --stage N, --all, or --from-stage N")
        return 2

    st, alive, why = bridge_status()
    if a.dry_run:
        seq = int((st or {}).get("last_seq") or 0)
        for stage in stages:
            for item in recipe["stages"][str(stage)]:
                seq += 1
                print("[dry S%d %04d] %s macro_id=%s params=%s" % (
                    stage, seq, item["block"], item.get("macro_id", ""),
                    json.dumps(item.get("params") or {}, ensure_ascii=False)[:140]))
            seq += 1
            print("[dry S%d %04d] system.snapshot label=S%d" % (stage, seq, stage))
        return 0
    if not alive:
        print("BRIDGE_NOT_ALIVE: %s (%s)" % (why, p["status"]))
        print("Double-click %s first, then run this driver again." % os.path.join(HERE, "start_live_blender.cmd"))
        print("If the live window is already open, wait a second for the heartbeat and retry.")
        return 2

    session_id = st.get("session_id")
    seq = int(st.get("last_seq") or 0)
    revision = int(st.get("scene_revision") or 0)
    print("LIVE session=%s seq=%s revision=%s blocks=%s" % (session_id, seq, revision, st.get("registry_blocks")))
    failures = []
    snapshots = []
    t_start = time.time()
    for stage in stages:
        items = recipe["stages"][str(stage)]
        print("=== STAGE %d: %d commands ===" % (stage, len(items)))
        for idx, item in enumerate(items, 1):
            seq += 1
            rid = uuid.uuid4().hex
            cmd = {
                "protocol_version": 1,
                "id": rid,
                "seq": seq,
                "session_id": session_id,
                "stage": stage,
                "block": item["block"],
                "macro_id": item.get("macro_id", ""),
                "params": item.get("params") or {},
                "expected_scene_revision": revision,
                "created_at": _now_iso(),
            }
            t0 = time.time()
            res = send_command(p, cmd)
            dt = int((time.time() - t0) * 1000)
            status = res.get("status")
            err = res.get("error")
            macro = item.get("macro_id", "")
            if status == "succeeded":
                revision = int(res.get("scene_revision", revision))
                print("[S%d %02d/%02d] %-24s %-16s ok  %4dms rev=%s" % (
                    stage, idx, len(items), item["block"], macro, dt, revision))
            else:
                code = (err or {}).get("code") if isinstance(err, dict) else None
                print("[S%d %02d/%02d] %-24s %-16s FAILED %s %s" % (
                    stage, idx, len(items), item["block"], macro, code, json.dumps(err, ensure_ascii=False)[:300]))
                failures.append({"stage": stage, "idx": idx, "block": item["block"], "macro_id": macro,
                                 "error": err})
                break
            if a.pause > 0:
                time.sleep(a.pause)
        if failures and failures[-1]["stage"] == stage:
            print("stage %d aborted on failure" % stage)
            break
        if not a.no_snapshot:
            seq += 1
            rid = uuid.uuid4().hex
            cmd = {
                "protocol_version": 1,
                "id": rid,
                "seq": seq,
                "session_id": session_id,
                "stage": stage,
                "block": "system.snapshot",
                "macro_id": "",
                "params": {"label": "S%d" % stage, "note": "run_pilot_scale.py driver"},
                "expected_scene_revision": revision,
                "timeout_sec": 60,
                "created_at": _now_iso(),
            }
            t0 = time.time()
            res = send_command(p, cmd, timeout_default=90.0)
            if res.get("status") == "succeeded":
                rev = int(res.get("scene_revision", revision))
                revision = rev
                snap = res.get("snapshot") or (res.get("result") or {}).get("snapshot")
                snapshots.append(snap)
                print("[S%d SNAP] %s (%s ms, objects=%s)" % (stage, snap, int((time.time() - t0) * 1000), res.get("objects_count")))
            else:
                print("[S%d SNAP] FAILED %s" % (stage, json.dumps(res.get("error"), ensure_ascii=False)[:300]))
                failures.append({"stage": stage, "block": "system.snapshot", "error": res.get("error")})
                break
        if stage == 2 and a.view_material:
            seq += 1
            rid = uuid.uuid4().hex
            res = send_command(p, {
                "protocol_version": 1, "id": rid, "seq": seq, "session_id": session_id, "stage": 2,
                "block": "system.set_view", "macro_id": "", "params": {"viewport_mode": "MATERIAL", "view": "orbit"},
                "expected_scene_revision": revision, "created_at": _now_iso(),
            })
            print("[S2 VIEW] MATERIAL -> %s" % res.get("status"))
        if stage == 4 and a.camera_view:
            seq += 1
            rid = uuid.uuid4().hex
            res = send_command(p, {
                "protocol_version": 1, "id": rid, "seq": seq, "session_id": session_id, "stage": 4,
                "block": "system.set_view", "macro_id": "", "params": {"viewport_mode": "SOLID", "view": "camera"},
                "expected_scene_revision": revision, "created_at": _now_iso(),
            })
            print("[S4 VIEW] CAMERA -> %s" % res.get("status"))

    elapsed = round(time.time() - t_start, 1)
    print("DRIVER_DONE ok=%s failures=%d snapshots=%s seconds=%s" % (not failures, len(failures), snapshots, elapsed))
    return 0 if not failures else 1


def doctor():
    p = _paths()
    st, alive, why = bridge_status()
    checks = {
        "studio": os.path.isdir(HERE),
        "bridge_root": os.path.isdir(p["root"]),
        "inbox": os.path.isdir(p["inbox"]),
        "outbox": os.path.isdir(p["outbox"]),
        "blocks_dir": os.path.isdir(os.path.join(p["root"], "macros", "blocks")),
        "blocks_count": len([f for f in os.listdir(os.path.join(p["root"], "macros", "blocks")) if f.endswith(".py")]) if os.path.isdir(os.path.join(p["root"], "macros", "blocks")) else 0,
        "recipe": os.path.isfile(p["recipe"]),
        "catalog": os.path.isfile(p["catalog"]),
        "base_blend": os.path.isfile(p["base"]),
        "profile": os.path.isdir(os.path.join(HERE, "live", "blender_profile")),
        "extension_installed": os.path.isdir(os.path.join(HERE, "live", "blender_profile", "extensions", "user_default", "live_macro_bridge")),
        "bridge_alive": alive,
        "bridge_status_detail": why,
        "session_id": (st or {}).get("session_id"),
        "pid": (st or {}).get("pid"),
        "scene_revision": (st or {}).get("scene_revision"),
    }
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0 if all([checks["bridge_root"], checks["recipe"], checks["catalog"], checks["base_blend"]]) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Pilot scale_v1 live macro driver")
    ap.add_argument("--recipe", default="")
    ap.add_argument("--stage", default="", help="stage number(s), e.g. 1 or 1,2")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--from-stage", type=int, default=0)
    ap.add_argument("--to-stage", type=int, default=0)
    ap.add_argument("--pause", type=float, default=0.0, help="extra pause in seconds after each command")
    ap.add_argument("--no-snapshot", action="store_true")
    ap.add_argument("--view-material", action="store_true", help="switch viewport to MATERIAL after stage 2")
    ap.add_argument("--camera-view", action="store_true", help="switch viewport to camera view after stage 4")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--doctor", action="store_true")
    a = ap.parse_args(argv)
    if a.doctor:
        return doctor()
    if a.status:
        st, alive, why = bridge_status()
        print(json.dumps({"alive": alive, "age": why, "status": st}, ensure_ascii=False, indent=2))
        return 0 if alive else 2
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
