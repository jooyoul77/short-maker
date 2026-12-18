#!/usr/bin/env python3
"""Generic live-recipe driver: sends the 4-stage macros of ANY installed recipe
(``live_macro_bridge/macros/recipes/<recipe>.json``) to the live bridge inbox
one command at a time (stage by stage or sequentially) and waits for each
result.

Usage (host python, while the live Blender window is open):
    python run_recipe.py --list                                # installed recipes
    python run_recipe.py --recipe yeouido_gold_hook_v1 --all --pause 0.3
    python run_recipe.py --recipe gold_dollar_scale_v1 --all --pause 0.3
    python run_recipe.py --recipe bok_vs_retail_v1 --all --pause 0.3
    python run_recipe.py --recipe yeouido_gold_hook_v1 --stage 1 --pause 0.3
    python run_recipe.py --recipe yeouido_gold_hook_v1 --from-stage 2 --pause 0.3
    python run_recipe.py --recipe ./my_recipe.json --all --pause 0.3
    python run_recipe.py --recipe yeouido_gold_hook_v1 --all --dry-run
    python run_recipe.py --status | --doctor

The recipe argument accepts a recipe id (``yeouido_gold_hook_v1``), a file
name (``yeouido_gold_hook_v1.json``) or a path to a recipe JSON. A missing
``.json`` suffix is added automatically for ids.

The bridge must be running (double-click D:\\tools\\3d-studio\\start_live_blender.cmd).
For a clean scene, open the live window fresh (stage0) or run
``python live_macro.py reset`` before sending a different recipe.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import run_pilot_scale as drv  # noqa: E402


def recipes_dir():
    return os.path.join(drv.BRIDGE_ROOT, "macros", "recipes")


def list_recipes():
    out = []
    for p in sorted(glob.glob(os.path.join(recipes_dir(), "*.json"))):
        info = {"file": os.path.basename(p), "recipe_id": None, "title": "", "frames": None,
                "resolution": None, "film_transparent": None, "commands": 0, "stages": {}}
        try:
            with open(p, "r", encoding="utf-8") as f:
                r = json.load(f)
            c = r.get("contract") or {}
            info["recipe_id"] = r.get("recipe_id")
            info["title"] = r.get("title") or ""
            info["frames"] = c.get("frames")
            info["resolution"] = [c.get("width"), c.get("height")]
            info["film_transparent"] = c.get("film_transparent")
            for k, v in (r.get("stages") or {}).items():
                if isinstance(v, list):
                    info["stages"][str(k)] = len(v)
                    info["commands"] += len(v)
        except Exception as e:  # noqa: BLE001
            info["error"] = repr(e)
        out.append(info)
    return out


def resolve_recipe(arg):
    """Return absolute recipe path for an id, file name or path (or None)."""
    spec = str(arg or "").strip()
    if not spec:
        return None
    cands = []
    if os.path.isabs(spec) or os.sep in spec or "/" in spec:
        cands.append(os.path.abspath(spec))
    low = spec if spec.lower().endswith(".json") else spec + ".json"
    cands.append(os.path.join(recipes_dir(), low))
    cands.append(os.path.join(recipes_dir(), os.path.basename(low)))
    cands.append(os.path.abspath(spec))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def print_list():
    items = list_recipes()
    if not items:
        print("no recipes in %s" % recipes_dir())
        return 1
    for it in items:
        print("%-24s frames=%-4s res=%sx%s transparent=%-5s cmds=%-3s stages=%s  %s" % (
            it.get("recipe_id") or it.get("file"), it.get("frames"),
            (it.get("resolution") or [None, None])[0], (it.get("resolution") or [None, None])[1],
            it.get("film_transparent"), it.get("commands"),
            json.dumps(it.get("stages"), ensure_ascii=True), it.get("title", "")))
    return 0


def doctor(a):
    p = drv._paths()
    st, alive, why = drv.bridge_status()
    recs = list_recipes()
    checks = {
        "studio": HERE,
        "bridge_root": os.path.isdir(p["root"]),
        "bridge_alive": alive,
        "bridge_status_detail": why,
        "session_id": (st or {}).get("session_id"),
        "scene_revision": (st or {}).get("scene_revision"),
        "last_seq": (st or {}).get("last_seq"),
        "recipes_dir": recipes_dir(),
        "recipes_count": len(recs),
        "recipes": [r.get("recipe_id") or r.get("file") for r in recs],
        "base_blend": os.path.isfile(p["base"]),
        "catalog": os.path.isfile(p["catalog"]),
    }
    if getattr(a, "recipe", ""):
        rp = resolve_recipe(a.recipe)
        checks["recipe_arg"] = a.recipe
        checks["recipe_resolved"] = rp
        if rp:
            try:
                with open(rp, "r", encoding="utf-8") as f:
                    r = json.load(f)
                checks["recipe_stage_counts"] = {k: len(v) for k, v in (r.get("stages") or {}).items() if isinstance(v, list)}
            except Exception as e:  # noqa: BLE001
                checks["recipe_error"] = repr(e)
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    ok = checks["bridge_root"] and checks["recipes_count"] > 0 and checks["base_blend"] and \
        (not getattr(a, "recipe", "") or bool(checks.get("recipe_resolved")))
    return 0 if ok else 1


def _send_block(p, session_id, seq, stage, block, params, macro_id, revision, timeout_default=60.0, timeout_sec=None):
    cmd = {
        "protocol_version": 1,
        "id": uuid.uuid4().hex,
        "seq": seq,
        "session_id": session_id,
        "stage": stage,
        "block": block,
        "macro_id": macro_id or "",
        "params": params or {},
        "expected_scene_revision": revision,
        "created_at": drv._now_iso(),
    }
    if timeout_sec:
        cmd["timeout_sec"] = timeout_sec
    return drv.send_command(p, cmd, timeout_default=timeout_default)


def run(a):
    p = drv._paths()
    rp = resolve_recipe(a.recipe)
    if not rp:
        avail = [r.get("recipe_id") or r.get("file") for r in list_recipes()]
        print("RECIPE_NOT_FOUND: %r (recipes dir: %s)" % (a.recipe, recipes_dir()))
        print("available: %s" % ", ".join(avail))
        return 2
    with open(rp, "r", encoding="utf-8") as f:
        recipe = json.load(f)
    recipe_id = recipe.get("recipe_id") or os.path.splitext(os.path.basename(rp))[0]
    stages = drv.parse_stages(a, recipe)
    if not stages:
        print("no stage selected: use --stage N, --all, or --from-stage N")
        return 2
    c = recipe.get("contract") or {}
    print("RECIPE %s (%s) %sx%s fps=%s frames=%s transparent=%s" % (
        recipe_id, os.path.basename(rp), c.get("width"), c.get("height"), c.get("fps"),
        c.get("frames"), c.get("film_transparent")))

    st, alive, why = drv.bridge_status()
    if a.dry_run:
        seq = int((st or {}).get("last_seq") or 0)
        n = 0
        for stage in stages:
            items = recipe["stages"][str(stage)]
            print("=== DRY STAGE %d: %d commands ===" % (stage, len(items)))
            for item in items:
                seq += 1
                n += 1
                print("[dry S%d %04d] %s macro_id=%s params=%s" % (
                    stage, seq, item["block"], item.get("macro_id", ""),
                    json.dumps(item.get("params") or {}, ensure_ascii=False)[:140]))
            if not a.no_snapshot:
                seq += 1
                n += 1
                print("[dry S%d %04d] system.snapshot label=S%d" % (stage, seq, stage))
        print("DRY_RUN_OK recipe=%s stages=%s commands=%d pause=%.2f" % (recipe_id, stages, n, a.pause))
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
            t0 = time.time()
            res = _send_block(p, session_id, seq, stage, item["block"], item.get("params") or {},
                              item.get("macro_id", ""), revision)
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
                    stage, idx, len(items), item["block"], macro, code,
                    json.dumps(err, ensure_ascii=False)[:300]))
                failures.append({"stage": stage, "idx": idx, "block": item["block"], "macro_id": macro, "error": err})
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
                "protocol_version": 1, "id": rid, "seq": seq, "session_id": session_id, "stage": stage,
                "block": "system.snapshot", "macro_id": "",
                "params": {"label": "S%d" % stage, "note": "run_recipe.py %s" % recipe_id},
                "expected_scene_revision": revision, "timeout_sec": 60, "created_at": drv._now_iso(),
            }
            t0 = time.time()
            res = drv.send_command(p, cmd, timeout_default=90.0)
            if res.get("status") == "succeeded":
                revision = int(res.get("scene_revision", revision))
                snap = res.get("snapshot") or (res.get("result") or {}).get("snapshot")
                snapshots.append(snap)
                print("[S%d SNAP] %s (%s ms, objects=%s)" % (stage, snap, int((time.time() - t0) * 1000), res.get("objects_count")))
            else:
                print("[S%d SNAP] FAILED %s" % (stage, json.dumps(res.get("error"), ensure_ascii=False)[:300]))
                failures.append({"stage": stage, "block": "system.snapshot", "error": res.get("error")})
                break
        if stage == 2 and a.view_material:
            seq += 1
            res = _send_block(p, session_id, seq, 2, "system.set_view",
                              {"viewport_mode": "MATERIAL", "view": "orbit"}, "", revision, timeout_default=15.0)
            print("[S2 VIEW] MATERIAL -> %s" % res.get("status"))
        if stage == 4 and a.camera_view:
            seq += 1
            res = _send_block(p, session_id, seq, 4, "system.set_view",
                              {"viewport_mode": "SOLID", "view": "camera"}, "", revision, timeout_default=15.0)
            print("[S4 VIEW] CAMERA -> %s" % res.get("status"))

    elapsed = round(time.time() - t_start, 1)
    print("DRIVER_DONE recipe=%s ok=%s failures=%d snapshots=%d seconds=%s" % (
        recipe_id, not failures, len(failures), len(snapshots), elapsed))
    return 0 if not failures else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="Generic live macro recipe driver (any recipe under macros/recipes/)")
    ap.add_argument("--recipe", default="", help="recipe id (yeouido_gold_hook_v1), file name or path to .json")
    ap.add_argument("--list", action="store_true", help="list installed recipes and exit")
    ap.add_argument("--stage", default="", help="stage number(s), e.g. 1 or 1,2")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--from-stage", type=int, default=0)
    ap.add_argument("--to-stage", type=int, default=0)
    ap.add_argument("--pause", type=float, default=0.3, help="extra pause in seconds after each command (default 0.3)")
    ap.add_argument("--no-snapshot", action="store_true")
    ap.add_argument("--view-material", action="store_true", help="switch viewport to MATERIAL after stage 2")
    ap.add_argument("--camera-view", action="store_true", help="switch viewport to camera view after stage 4")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--doctor", action="store_true")
    a = ap.parse_args(argv)
    if a.list:
        return print_list()
    if a.doctor:
        return doctor(a)
    if a.status:
        st, alive, why = drv.bridge_status()
        print(json.dumps({"alive": alive, "age": why, "status": st}, ensure_ascii=False, indent=2))
        return 0 if alive else 2
    if not a.recipe:
        ap.print_help()
        print("")
        print("installed recipes:")
        print_list()
        return 2
    return run(a)


if __name__ == "__main__":
    sys.exit(main())
