"""Generic headless smoke test for any live-macro recipe (run inside Blender --background).

    blender -b --factory-startup <live_base_stage0.blend> --python recipe_smoke.py \
            --python-exit-code 3 -- --studio <studio_dir> --recipe <recipe_id|path> --out <result.json> \
            [--no-snapshots]

Unlike test_recipe.py (which verifies the pilot_scale_v1 scene by object name),
this harness is recipe-agnostic: it feeds every command of the recipe through
the real file queue (inbox -> processing -> done/failed -> outbox) stage by
stage, snapshots each stage (*_SUCCESS.blend), and then checks the scene
against the recipe's own ``contract`` (resolution / fps / frame range /
film_transparent), camera, colour management, scene content and that every
loaded external image file resolves. Writes a JSON result and prints
``RECIPE_SMOKE_RESULT {...}`` as the last line; exits non-zero on failure.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback

STAGES = (1, 2, 3, 4)


def _args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    a = {"studio": None, "recipe": None, "out": None, "no_snapshots": False}
    i = 0
    while i < len(argv):
        k = argv[i]
        if k in ("--studio", "--recipe", "--out") and i + 1 < len(argv):
            a[k[2:]] = argv[i + 1]
            i += 2
        elif k == "--no-snapshots":
            a["no_snapshots"] = True
            i += 1
        else:
            i += 1
    return a


def _resolve_recipe(cfg, spec):
    """Resolve a recipe id ('foo', 'foo.json') or a path to the recipe JSON."""
    cands = []
    if spec:
        if os.path.isabs(spec) or os.sep in spec or "/" in spec:
            cands.append(os.path.abspath(spec))
        name = spec if spec.endswith(".json") else spec + ".json"
        cands.append(str(cfg.recipes_dir / name))
        cands.append(str(cfg.recipes_dir / os.path.basename(name)))
        cands.append(os.path.abspath(spec))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def main():
    a = _args()
    if not a.get("studio") or not a.get("recipe"):
        raise SystemExit("recipe_smoke: --studio and --recipe are required")
    studio = os.path.abspath(a["studio"])
    out_path = os.path.abspath(a["out"]) if a.get("out") else os.path.join(studio, "out", "recipe_smoke.json")
    os.environ["LIVE_MACRO_STUDIO"] = studio
    os.environ["LIVE_MACRO_ROOT"] = os.path.join(studio, "live_macro_bridge")
    if studio not in sys.path:
        sys.path.insert(0, studio)

    import bpy
    from live_macro_bridge.config import Config
    from live_macro_bridge.bridge import Bridge
    from live_macro_bridge.util import new_id, stamp_compact

    t_start = time.time()
    cfg = Config(studio=studio)
    cfg.ensure_runtime_dirs()
    recipe_path = _resolve_recipe(cfg, a["recipe"])
    if not recipe_path:
        raise SystemExit("recipe_smoke: recipe not found: %r (recipes dir: %s)" % (a["recipe"], cfg.recipes_dir))
    recipe = json.loads(open(recipe_path, "r", encoding="utf-8").read())
    recipe_id = str(recipe.get("recipe_id") or os.path.splitext(os.path.basename(recipe_path))[0])
    safe_id = re.sub(r"[^A-Za-z0-9_]+", "_", recipe_id)[:24]

    checks = []
    failures = []

    def check(name, ok, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            failures.append({"name": name, "detail": detail})

    bridge = Bridge(cfg, headless=True)
    session_id = "s_smoke_%s_%s" % (safe_id, stamp_compact())
    bridge.init_session(new=True, session_id=session_id, recipe_id=recipe_id)
    bridge.recover_interrupted()
    bridge.write_status(force=True)

    stage_results = {}
    snapshot_paths = {}
    all_warnings = []
    commands_total = 0
    commands_ok = 0

    def send(block, params, stage, macro_id=""):
        seq = int(bridge.session["last_seq"]) + 1
        rid = new_id()
        cmd = {
            "protocol_version": 1,
            "id": rid,
            "seq": seq,
            "session_id": session_id,
            "stage": stage,
            "block": block,
            "macro_id": macro_id or "",
            "params": params or {},
            "expected_scene_revision": int(bridge.session["scene_revision"]),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        bridge.enqueue(cmd, seq=seq)
        res = bridge.process_next()
        if res is None or res.get("id") != rid:
            raise RuntimeError("queue processing error for %s" % block)
        return res

    def run_stage_items(stage, items):
        results = []
        for idx, item in enumerate(items):
            res = send(item["block"], item.get("params") or {}, stage, item.get("macro_id", ""))
            warnings = list(res.get("warnings") or [])
            if warnings:
                all_warnings.extend({"stage": stage, "idx": idx, "block": item["block"], "warning": w} for w in warnings)
            results.append({
                "idx": idx, "block": item["block"], "macro_id": item.get("macro_id", ""),
                "status": res.get("status"), "error": res.get("error"),
                "duration_ms": res.get("duration_ms"), "warnings": warnings,
            })
            if res.get("status") != "succeeded":
                check("stage%d_cmd_%02d_%s" % (stage, idx, item["block"]), False, res.get("error"))
                break
        return results

    def snapshot(stage):
        res = send("system.snapshot", {"label": "S%d" % stage, "note": "recipe_smoke %s" % recipe_id}, stage)
        snap = res.get("snapshot") or (res.get("result") or {}).get("snapshot")
        if res.get("status") == "succeeded" and snap and os.path.exists(snap) and os.path.getsize(snap) > 0:
            snapshot_paths[stage] = snap
        return res

    summary = {}
    try:
        stages_map = recipe.get("stages") or {}
        missing_stages = [str(s) for s in STAGES if not isinstance(stages_map.get(str(s)), list)]
        check("recipe_has_stages_1_4", not missing_stages, {"missing": missing_stages, "keys": list(stages_map.keys())})
        for stage in STAGES:
            items = stages_map.get(str(stage)) or []
            if not isinstance(items, list) or not items:
                stage_results[str(stage)] = {"total": 0, "ok": 0, "failed": 1, "duration_ms": 0, "items": []}
                check("stage%d_all_succeeded" % stage, False, {"error": "empty or missing stage list"})
                break
            commands_total += len(items)
            t_stage = time.time()
            res_list = run_stage_items(stage, items)
            ok_n = sum(1 for r in res_list if r["status"] == "succeeded")
            commands_ok += ok_n
            stage_ok = ok_n == len(items)
            stage_results[str(stage)] = {
                "total": len(items), "ok": ok_n, "failed": len(items) - ok_n,
                "duration_ms": int((time.time() - t_stage) * 1000), "items": res_list,
            }
            check("stage%d_all_succeeded" % stage, stage_ok,
                  {"total": len(items), "ok": ok_n, "failed": [r for r in res_list if r["status"] != "succeeded"][:4]})
            if not stage_ok:
                break
            if not a.get("no_snapshots"):
                r_snap = snapshot(stage)
                ok_snap = r_snap.get("status") == "succeeded" and stage in snapshot_paths
                check("stage%d_snapshot" % stage, ok_snap, r_snap.get("error") if not ok_snap else os.path.basename(snapshot_paths.get(stage, "")))
                if not ok_snap:
                    break

        scene = bpy.context.scene
        r = scene.render
        contract = recipe.get("contract") or {}

        # scene content
        objects_count = len(scene.objects)
        materials_count = len(bpy.data.materials)
        images_count = len(bpy.data.images)
        check("scene_has_objects", objects_count > 0, {"objects_count": objects_count})
        check("scene_has_materials", materials_count > 0, {"materials_count": materials_count})

        # contract checks
        res_pair = [int(r.resolution_x), int(r.resolution_y)]
        if contract.get("width") and contract.get("height"):
            check("contract_resolution", res_pair == [int(contract["width"]), int(contract["height"])],
                  {"expected": [int(contract["width"]), int(contract["height"])], "got": res_pair})
        if contract.get("fps"):
            check("contract_fps", int(r.fps) == int(contract["fps"]), {"expected": int(contract["fps"]), "got": int(r.fps)})
        if contract.get("frames"):
            fr = [int(scene.frame_start), int(scene.frame_end)]
            check("contract_frame_range", fr == [1, int(contract["frames"])],
                  {"expected": [1, int(contract["frames"])], "got": fr})
        if "film_transparent" in contract:
            check("contract_film_transparent", bool(r.film_transparent) == bool(contract["film_transparent"]),
                  {"expected": bool(contract["film_transparent"]), "got": bool(r.film_transparent)})

        cam = scene.camera
        cam_detail = None
        if cam is not None and cam.type == "CAMERA":
            cam_detail = {"camera": cam.name, "lens_mm": round(float(cam.data.lens), 2),
                          "dof": bool(cam.data.dof.use_dof)}
        check("camera_present", cam_detail is not None, cam_detail)

        vs = scene.view_settings
        check("view_transform_agx", vs.view_transform == "AgX",
              {"view_transform": vs.view_transform, "look": vs.look})
        check("eevee_engine", r.engine == "BLENDER_EEVEE" or "EEVEE" in str(r.engine), {"engine": r.engine})

        # external images resolve on disk
        missing_images = []
        ext_images = 0
        for img in bpy.data.images:
            try:
                if img.source != "FILE" or not img.filepath:
                    continue
                ext_images += 1
                if not os.path.exists(bpy.path.abspath(img.filepath)):
                    missing_images.append(img.filepath)
            except Exception:
                continue
        check("external_images_resolve", not missing_images,
              {"external_images": ext_images, "missing": missing_images[:8]})

        # snapshots reopenable
        reopen = {}
        for st, p in snapshot_paths.items():
            try:
                with bpy.data.libraries.load(p, link=False) as (df, dt):
                    reopen[st] = {"bytes": os.path.getsize(p), "objects_listed": len(list(df.objects))}
            except Exception as e:  # noqa: BLE001
                reopen[st] = {"error": repr(e)}
        if snapshot_paths:
            check("stage_snapshots_readable",
                  len(snapshot_paths) == (1 if a.get("no_snapshots") else 4) and all(v.get("objects_listed", 0) > 0 for v in reopen.values()),
                  reopen)

        # restore frame 1 for the snapshot handed to render_background.py
        scene.frame_set(1)

        used_assets = sorted(set(bridge.session.get("assets_used") or []))
        summary = {
            "session_id": session_id,
            "recipe_id": recipe_id,
            "recipe_path": recipe_path,
            "objects_count": objects_count,
            "materials_count": materials_count,
            "images_count": images_count,
            "external_images": ext_images,
            "missing_images": missing_images[:8],
            "snapshots": {str(k): v for k, v in snapshot_paths.items()},
            "final_snapshot": snapshot_paths.get(4),
            "session_revision": int(bridge.session.get("scene_revision") or 0),
            "last_seq": int(bridge.session.get("last_seq") or 0),
            "commands_total": commands_total,
            "commands_ok": commands_ok,
            "stage_results": {k: {kk: vv for kk, vv in v.items() if kk != "items"} for k, v in stage_results.items()},
            "contract": contract,
            "camera": cam_detail,
            "view_transform": vs.view_transform,
            "look": vs.look,
            "resolution": res_pair,
            "fps": int(r.fps),
            "frame_range": [int(scene.frame_start), int(scene.frame_end)],
            "film_transparent": bool(r.film_transparent),
            "engine": r.engine,
            "assets_used": used_assets,
            "warnings_count": len(all_warnings),
            "warnings_sample": all_warnings[:8],
        }
    except Exception as e:  # noqa: BLE001
        failures.append({"name": "harness_exception", "detail": traceback.format_exc()[-3000:]})
        summary = {"session_id": session_id, "recipe_id": recipe_id, "error": repr(e)}

    elapsed = round(time.time() - t_start, 2)
    result = {"ok": len(failures) == 0, "recipe_id": recipe_id, "checks": checks, "failures": failures,
              "passed": sum(1 for c in checks if c["ok"]), "failed": len(failures),
              "commands_total": commands_total, "commands_ok": commands_ok,
              "seconds": elapsed, "summary": summary}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("RECIPE_SMOKE_RESULT " + json.dumps({
        "ok": result["ok"], "recipe_id": recipe_id, "passed": result["passed"], "failed": result["failed"],
        "commands": "%s/%s" % (commands_ok, commands_total), "seconds": elapsed,
        "final_snapshot": summary.get("final_snapshot") if isinstance(summary, dict) else None,
        "objects": summary.get("objects_count") if isinstance(summary, dict) else None,
        "out": out_path}, ensure_ascii=True), flush=True)
    if not result["ok"]:
        raise RuntimeError("recipe_smoke failed: %s" % ", ".join(f["name"] for f in failures[:6]))


if __name__ == "__main__":
    main()
