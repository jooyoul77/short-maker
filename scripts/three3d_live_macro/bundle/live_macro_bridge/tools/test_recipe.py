"""Headless pilot recipe smoke test (run inside Blender --background):

    blender -b --factory-startup <live_base_stage0.blend> --python test_recipe.py \
            --python-exit-code 3 -- --studio <studio_dir> --out <result.json>

Feeds every command of macros/recipes/pilot_scale_v1.json through the real
file queue (inbox -> processing -> done/failed -> outbox), stage by stage,
snapshots each stage (*_SUCCESS.blend) and verifies objects, parenting,
materials/PBR images, AgX/HDRI/lights/fog/DOF/EEVEE, camera/keyframes/orbit,
re-run idempotency and camera framing. Uses the real bridge runtime root.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import traceback

STAGES = (1, 2, 3, 4)


def _args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    a = {"studio": None, "out": None, "recipe": "pilot_scale_v1"}
    i = 0
    while i < len(argv):
        if argv[i] in ("--studio", "--out", "--recipe") and i + 1 < len(argv):
            a[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            i += 1
    return a


def main():
    a = _args()
    studio = os.path.abspath(a["studio"])
    out_path = os.path.abspath(a["out"]) if a.get("out") else os.path.join(studio, "out", "live_macro_recipe_smoke.json")
    os.environ["LIVE_MACRO_STUDIO"] = studio
    os.environ["LIVE_MACRO_ROOT"] = os.path.join(studio, "live_macro_bridge")
    if studio not in sys.path:
        sys.path.insert(0, studio)

    import bpy
    from bpy_extras.object_utils import world_to_camera_view
    from live_macro_bridge.config import Config
    from live_macro_bridge.bridge import Bridge
    from live_macro_bridge.util import new_id, stamp_compact

    t_start = time.time()
    cfg = Config(studio=studio)
    cfg.ensure_runtime_dirs()
    recipe_path = cfg.recipes_dir / (a["recipe"] + ".json")
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))

    checks = []
    failures = []

    def check(name, ok, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            failures.append({"name": name, "detail": detail})

    bridge = Bridge(cfg, headless=True)
    session_id = "s_smoke_" + stamp_compact()
    bridge.init_session(new=True, session_id=session_id, recipe_id=recipe["recipe_id"])
    bridge.recover_interrupted()
    bridge.write_status(force=True)

    stage_results = {}
    snapshot_paths = {}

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
            "macro_id": macro_id,
            "params": params,
            "expected_scene_revision": int(bridge.session["scene_revision"]),
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        bridge.enqueue(cmd, seq=seq)
        res = bridge.process_next()
        if res is None or res.get("id") != rid:
            raise RuntimeError("queue processing error for %s" % block)
        return res

    def run_stage_items(stage, items, tag=""):
        results = []
        for idx, item in enumerate(items):
            res = send(item["block"], item.get("params") or {}, stage, item.get("macro_id", ""))
            results.append({"idx": idx, "block": item["block"], "macro_id": item.get("macro_id", ""),
                            "status": res.get("status"), "error": res.get("error"),
                            "duration_ms": res.get("duration_ms")})
            if res.get("status") != "succeeded":
                check("cmd_%s_stage%d_%02d_%s" % (tag, stage, idx, item["block"]), False, res.get("error"))
                break
        return results

    def snapshot(stage):
        res = send("system.snapshot", {"label": "S%d" % stage, "note": "recipe smoke"}, stage)
        snap = (res.get("result") or {}).get("snapshot")
        if res.get("status") == "succeeded" and snap and os.path.exists(snap) and os.path.getsize(snap) > 0:
            snapshot_paths[stage] = snap
        return res

    def fcurves_of(idb, data_path, index=None):
        ad = getattr(idb, "animation_data", None)
        act = getattr(ad, "action", None) if ad else None
        if act is None:
            return []
        out = []
        if hasattr(act, "layers"):
            slot = getattr(ad, "action_slot", None)
            for layer in act.layers:
                for strip in layer.strips:
                    cb = None
                    try:
                        cb = strip.channelbag(slot) if slot is not None else None
                    except Exception:
                        cb = None
                    if cb is None:
                        try:
                            cb = strip.channelbags[0] if len(strip.channelbags) else None
                        except Exception:
                            cb = None
                    if cb is not None:
                        out.extend(list(cb.fcurves))
        else:
            out.extend(list(act.fcurves))
        return [fc for fc in out if fc.data_path == data_path and (index is None or fc.array_index == index)]

    try:
        # -------- Stage 1
        stage_results["1"] = run_stage_items(1, recipe["stages"]["1"])
        check("stage1_all_succeeded", all(x["status"] == "succeeded" for x in stage_results["1"]) and len(stage_results["1"]) == len(recipe["stages"]["1"]),
              {"n": len(stage_results["1"]), "failed": [x for x in stage_results["1"] if x["status"] != "succeeded"]})
        scene = bpy.context.scene
        expected_names = ["floor", "plinth", "base_disc", "scale_pivot", "scale_pillar", "scale_beam",
                          "pan_left", "pan_right", "gold_bar_1", "gold_bar_2", "gold_bar_3", "coin_src",
                          "yen_coin_01", "yen_coin_02", "yen_coin_03", "yen_coin_04", "label_us", "label_jp"]
        name_set = set(o.name for o in scene.objects)
        miss = [n for n in expected_names if n not in name_set]
        check("stage1_objects_count", len(scene.objects) == 18 and not miss,
              {"objects_count": len(scene.objects), "missing": miss, "names": sorted(name_set)})
        bodies = sorted(o.data.body for o in scene.objects if o.type == "FONT")
        check("stage1_text_bodies", bodies == ["1.50%", "4.25%"], bodies)

        def par(name):
            o = bpy.data.objects.get(name)
            return o.parent.name if (o is not None and o.parent is not None) else None

        parent_ok = (par("scale_beam") == "scale_pivot" and par("pan_left") == "scale_beam"
                     and par("pan_right") == "scale_beam" and par("gold_bar_1") == "scale_beam"
                     and par("gold_bar_3") == "scale_beam" and par("coin_src") == "scale_beam"
                     and par("yen_coin_02") == "scale_beam" and par("label_us") == "scale_beam"
                     and par("label_jp") == "scale_beam")
        check("stage1_parent_chain", parent_ok,
              {n: par(n) for n in ("scale_beam", "pan_left", "gold_bar_1", "coin_src", "yen_coin_02", "label_us", "label_jp")})
        bb = bpy.data.objects["gold_bar_1"]
        check("stage1_bevel_modifier", any(m.type == "BEVEL" for m in bb.modifiers), [m.type for m in bb.modifiers])

        r_snap = snapshot(1)
        check("stage1_snapshot", r_snap.get("status") == "succeeded" and 1 in snapshot_paths, r_snap.get("error"))

        # -------- Stage 1 re-run (idempotent upsert)
        rerun = run_stage_items(1, recipe["stages"]["1"], tag="rerun")
        name_set2 = set(o.name for o in scene.objects)
        dots = [n for n in name_set2 if ".0" in n and n.rsplit(".", 1)[-1].isdigit()]
        check("stage1_rerun_idempotent", all(x["status"] == "succeeded" for x in rerun) and len(scene.objects) == 18 and not dots,
              {"n": len(rerun), "objects_count": len(scene.objects), "dot_names": dots,
               "failed": [x for x in rerun if x["status"] != "succeeded"][:3]})

        # -------- Stage 2
        stage_results["2"] = run_stage_items(2, recipe["stages"]["2"])
        check("stage2_all_succeeded", all(x["status"] == "succeeded" for x in stage_results["2"]) and len(stage_results["2"]) == len(recipe["stages"]["2"]),
              {"failed": [x for x in stage_results["2"] if x["status"] != "succeeded"]})

        def mat_name(obj_name):
            o = bpy.data.objects.get(obj_name)
            if o is None or not getattr(o.data, "materials", None):
                return None
            m = o.data.materials[0]
            return m.name if m else None

        mats_expected = {
            "gold_bar_1": "MAT_acg_Metal034_2K-JPG",
            "gold_bar_3": "MAT_acg_Metal034_2K-JPG",
            "coin_src": "MAT_acg_Metal009_2K-JPG",
            "yen_coin_01": "MAT_acg_Metal009_2K-JPG",
            "yen_coin_04": "MAT_acg_Metal009_2K-JPG",
            "floor": "MAT_ph_slate_floor_2K",
            "base_disc": "MAT_ph_slate_floor_2K_base_mat",
            "plinth": "MAT_acg_Clay005_2K-JPG",
            "pan_left": "MAT_pan_mat",
            "scale_beam": "MAT_stand_mat",
            "label_us": "MAT_label_us_mat",
            "label_jp": "MAT_label_jp_mat",
        }
        got_mats = {k: mat_name(k) for k in mats_expected}
        mats_expected["plinth"] = "MAT_acg_Clay005_2K-JPG"
        check("stage2_material_assignment", got_mats == mats_expected, got_mats)

        def pbr_info(mname):
            m = bpy.data.materials.get(mname)
            if m is None or m.node_tree is None:
                return {"exists": False}
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            imgs = [n.image for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage" and n.image is not None]
            missing_files = [i.filepath for i in imgs if not os.path.exists(bpy.path.abspath(i.filepath))]
            linked = {}
            if bsdf is not None:
                for key in ("Base Color", "Roughness", "Metallic", "Normal"):
                    linked[key] = bool(bsdf.inputs[key].is_linked)
            return {"exists": True, "images": len(imgs), "image_names": [i.name for i in imgs],
                    "missing_files": missing_files, "linked": linked,
                    "filepaths": [i.filepath for i in imgs]}

        pbr_checks = {n: pbr_info(n) for n in ("MAT_acg_Metal034_2K-JPG", "MAT_acg_Metal009_2K-JPG",
                                               "MAT_acg_Clay005_2K-JPG", "MAT_ph_slate_floor_2K")}
        pbr_ok = True
        for n, info in pbr_checks.items():
            if not info.get("exists") or info.get("images", 0) < 3 or info.get("missing_files"):
                pbr_ok = False
            else:
                lk = info.get("linked") or {}
                if not (lk.get("Base Color") and lk.get("Roughness") and lk.get("Normal")):
                    pbr_ok = False
        check("stage2_pbr_nodes_and_images", pbr_ok, pbr_checks)
        gold_info = pbr_checks.get("MAT_acg_Metal034_2K-JPG") or {}
        check("stage2_gold_has_metalness_map", (gold_info.get("linked") or {}).get("Metallic") is True,
              gold_info.get("linked"))
        used = set(bridge.session.get("assets_used") or [])
        need_assets = {"acg_Metal034_2K-JPG", "acg_Metal009_2K-JPG", "acg_Clay005_2K-JPG", "ph_slate_floor_2K"}
        check("stage2_assets_used_recorded", need_assets.issubset(used), sorted(used))

        r_snap = snapshot(2)
        check("stage2_snapshot", r_snap.get("status") == "succeeded" and 2 in snapshot_paths, r_snap.get("error"))

        # -------- Stage 3
        stage_results["3"] = run_stage_items(3, recipe["stages"]["3"])
        used = set(bridge.session.get("assets_used") or [])
        check("stage3_all_succeeded", all(x["status"] == "succeeded" for x in stage_results["3"]) and len(stage_results["3"]) == len(recipe["stages"]["3"]),
              {"failed": [x for x in stage_results["3"] if x["status"] != "succeeded"]})
        vs = scene.view_settings
        check("stage3_agx", vs.view_transform == "AgX" and vs.look == "AgX - Medium High Contrast",
              {"view_transform": vs.view_transform, "look": vs.look})
        world = scene.world
        w_ok = False
        w_detail = {}
        if world is not None and world.node_tree is not None:
            envs = [n for n in world.node_tree.nodes if n.bl_idname == "ShaderNodeTexEnvironment"]
            imgs = [n.image for n in envs if n.image is not None]
            w_detail = {"world": world.name, "env_nodes": len(envs),
                        "images": [i.name for i in imgs],
                        "image_exists": [os.path.exists(bpy.path.abspath(i.filepath)) for i in imgs],
                        "hdri_in_assets_used": "ph_studio_small_09_4K" in used}
            w_ok = len(envs) == 1 and len(imgs) == 1 and all(w_detail["image_exists"]) and w_detail["hdri_in_assets_used"]
        check("stage3_world_hdri", w_ok, w_detail)

        lights = {}
        for n in ("tp_key", "tp_fill", "tp_rim"):
            o = bpy.data.objects.get(n)
            if o is not None and o.type == "LIGHT":
                lights[n] = {"energy_w": round(float(o.data.energy), 2),
                             "temperature": round(float(o.data.temperature), 1) if o.data.use_temperature else None,
                             "type": o.data.type}
        lights_ok = (set(lights) == {"tp_key", "tp_fill", "tp_rim"}
                     and abs(lights["tp_key"]["energy_w"] - 500.0) < 1e-3
                     and abs(lights["tp_fill"]["energy_w"] - 125.0) < 1e-3
                     and abs(lights["tp_rim"]["energy_w"] - 650.0) < 1e-3
                     and lights["tp_key"]["temperature"] == 4500.0
                     and lights["tp_fill"]["temperature"] == 7500.0
                     and lights["tp_rim"]["temperature"] == 8000.0)
        check("stage3_three_point_lights", lights_ok, lights)

        fog = bpy.data.objects.get("VOL_fog")
        fog_ok = False
        fog_detail = {}
        if fog is not None and getattr(fog.data, "materials", None) and fog.data.materials[0] is not None:
            m = fog.data.materials[0]
            pv = next((n for n in m.node_tree.nodes if n.bl_idname == "ShaderNodeVolumePrincipled"), None) if m.node_tree else None
            if pv is not None:
                fog_detail = {"material": m.name, "density": round(float(pv.inputs["Density"].default_value), 4),
                              "anisotropy": round(float(pv.inputs["Anisotropy"].default_value), 3)}
                fog_ok = abs(fog_detail["density"] - 0.02) < 1e-4 and abs(fog_detail["anisotropy"] - 0.4) < 1e-3
        check("stage3_volume_fog", fog_ok, fog_detail)
        pending_dof = scene.get("lm_pending_dof")
        check("stage3_dof_pending_before_camera", bool(pending_dof), str(pending_dof))
        ee = scene.eevee
        ee_info = {"taa_render_samples": int(ee.taa_render_samples), "use_raytracing": bool(ee.use_raytracing),
                   "volumetric_samples": int(ee.volumetric_samples), "volumetric_tile_size": str(ee.volumetric_tile_size),
                   "bokeh_max_size": float(ee.bokeh_max_size)}
        check("stage3_eevee_settings", ee_info["taa_render_samples"] == 32 and ee_info["use_raytracing"] is True
              and ee_info["volumetric_samples"] == 32 and ee_info["volumetric_tile_size"] == "8", ee_info)

        r_snap = snapshot(3)
        check("stage3_snapshot", r_snap.get("status") == "succeeded" and 3 in snapshot_paths, r_snap.get("error"))

        # -------- Stage 4
        stage_results["4"] = run_stage_items(4, recipe["stages"]["4"])
        check("stage4_all_succeeded", all(x["status"] == "succeeded" for x in stage_results["4"]) and len(stage_results["4"]) == len(recipe["stages"]["4"]),
              {"failed": [x for x in stage_results["4"] if x["status"] != "succeeded"]})
        cam = scene.camera
        cam_ok = False
        cam_detail = {}
        if cam is not None and cam.type == "CAMERA":
            r = scene.render
            cam_detail = {"camera": cam.name, "lens": float(cam.data.lens), "res": [int(r.resolution_x), int(r.resolution_y)],
                          "fps": int(r.fps), "frames": [int(scene.frame_start), int(scene.frame_end)],
                          "film_transparent": bool(r.film_transparent), "format": r.image_settings.file_format,
                          "color_mode": r.image_settings.color_mode,
                          "dof": {"use_dof": bool(cam.data.dof.use_dof), "fstop": float(cam.data.dof.aperture_fstop),
                                  "focus_object": cam.data.dof.focus_object.name if cam.data.dof.focus_object else None},
                          "bokeh_max_size": float(scene.eevee.bokeh_max_size)}
            cam_ok = (cam.name == "cam_main" and abs(cam_detail["lens"] - 32.0) < 1e-3
                      and cam_detail["res"] == [1080, 1920] and cam_detail["fps"] == 30
                      and cam_detail["frames"] == [1, 90] and cam_detail["film_transparent"] is True
                      and cam_detail["format"] == "PNG" and cam_detail["color_mode"] == "RGBA"
                      and cam_detail["dof"]["use_dof"] is True and abs(cam_detail["dof"]["fstop"] - 2.8) < 1e-3
                      and cam_detail["dof"]["focus_object"] == "scale_pivot"
                      and abs(cam_detail["bokeh_max_size"] - 64.0) < 1e-3)
        check("stage4_camera_and_contract", cam_ok, cam_detail)
        check("stage4_pending_dof_applied", not scene.get("lm_pending_dof"), bool(scene.get("lm_pending_dof")))

        pivot = bpy.data.objects.get("scale_pivot")
        fcs = fcurves_of(pivot, "rotation_euler", 1) if pivot else []
        samples = {}
        for f in (1, 15, 40, 48, 57, 90):
            scene.frame_set(f)
            samples[f] = round(math.degrees(float(pivot.rotation_euler[1])), 2)
        tilt = abs(samples[57] - samples[1])
        check("stage4_tilt_keyframes", len(fcs) == 1 and tilt >= 10.0 and abs(samples[1]) < 0.01,
              {"fcurves": len(fcs), "degrees_by_frame": samples, "tilt_1_to_57_deg": round(tilt, 2)})

        cam_locs = {}
        for f in (1, 57, 90):
            scene.frame_set(f)
            v = cam.matrix_world.translation
            cam_locs[f] = [round(float(v.x), 4), round(float(v.y), 4), round(float(v.z), 4)]
        d_1_90 = math.dist(cam_locs[1], cam_locs[90])
        check("stage4_camera_orbit", d_1_90 > 0.05 and d_1_90 < 1.0 and abs(cam_locs[57][0]) < 0.35,
              {"camera_by_frame": cam_locs, "dist_1_90": round(d_1_90, 4)})

        # framing: project key objects' bbox corners through the camera at frame 1
        scene.frame_set(1)
        bpy.context.view_layer.update()
        framing = {}
        all_in = True
        for name in ("plinth", "base_disc", "pan_left", "pan_right", "gold_bar_3", "yen_coin_04", "label_us", "label_jp"):
            o = bpy.data.objects.get(name)
            if o is None:
                continue
            import mathutils
            xs, ys = [], []
            if o.type == "MESH" and len(o.data.vertices) > 0:
                pts = [o.matrix_world @ v.co for v in o.data.vertices]
            else:
                pts = [o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]
            for p in pts:
                co = world_to_camera_view(scene, cam, p)
                xs.append(co.x); ys.append(co.y)
            framing[name] = {"x": [round(min(xs), 3), round(max(xs), 3)], "y": [round(min(ys), 3), round(max(ys), 3)]}
            if min(xs) < -0.02 or max(xs) > 1.02 or min(ys) < -0.02 or max(ys) > 1.02:
                all_in = False
        check("stage4_framing_all_in_frame", all_in and bool(framing), framing)

        r_snap = snapshot(4)
        check("stage4_snapshot", r_snap.get("status") == "succeeded" and 4 in snapshot_paths, r_snap.get("error"))
        check("stage4_snapshot_objects_count", r_snap.get("objects_count") == len(scene.objects),
              {"snapshot_objects": r_snap.get("objects_count"), "scene_objects": len(scene.objects)})

        # snapshots reopenable
        reopen = {}
        for st, p in snapshot_paths.items():
            with bpy.data.libraries.load(p, link=False) as (df, dt):
                reopen[st] = {"bytes": os.path.getsize(p), "objects_listed": len(list(df.objects))}
        check("all_stage_snapshots_readable", len(snapshot_paths) == 4 and all(v["objects_listed"] >= 18 for v in reopen.values()), reopen)

        # materials rerun stability (stage 2 re-send a single block)
        before_mat = len(bpy.data.materials)
        r_re = send("s2.pbr_material", {"target": "macro/gold_bar_*", "material_id": "acg_Metal034_2K-JPG",
                                        "projection": "box", "uv_scale": 1.2, "ao_strength": 0.5}, 2, "gold_mat")
        check("stage2_rerun_single_upsert", r_re.get("status") == "succeeded" and len(bpy.data.materials) == before_mat
              and mat_name("gold_bar_1") == "MAT_acg_Metal034_2K-JPG",
              {"status": r_re.get("status"), "materials_before": before_mat, "materials_after": len(bpy.data.materials),
               "gold_mat": mat_name("gold_bar_1")})
        # restore frame to 1
        scene.frame_set(1)

        summary = {
            "session_id": session_id,
            "recipe_id": recipe["recipe_id"],
            "objects_count": len(scene.objects),
            "materials_count": len(bpy.data.materials),
            "images_count": len(bpy.data.images),
            "snapshots": {str(k): v for k, v in snapshot_paths.items()},
            "final_snapshot": snapshot_paths.get(4),
            "session_revision": int(bridge.session["scene_revision"]),
            "last_seq": int(bridge.session["last_seq"]),
            "stage_results": stage_results,
            "framing": framing,
        }
    except Exception as e:  # noqa: BLE001
        failures.append({"name": "harness_exception", "detail": traceback.format_exc()[-3000:]})
        summary = {"session_id": session_id, "error": repr(e)}

    elapsed = round(time.time() - t_start, 2)
    result = {"ok": len(failures) == 0, "checks": checks, "failures": failures,
              "passed": sum(1 for c in checks if c["ok"]), "failed": len(failures),
              "seconds": elapsed, "summary": summary}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("RECIPE_SMOKE_RESULT " + json.dumps({
        "ok": result["ok"], "passed": result["passed"], "failed": result["failed"],
        "seconds": elapsed, "final_snapshot": summary.get("final_snapshot") if isinstance(summary, dict) else None,
        "out": out_path}, ensure_ascii=True), flush=True)
    if not result["ok"]:
        raise RuntimeError("test_recipe failed: %s" % ", ".join(f["name"] for f in failures[:6]))


if __name__ == "__main__":
    main()
