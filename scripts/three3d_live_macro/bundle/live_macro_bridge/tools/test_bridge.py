"""Headless bridge contract test (run inside Blender --background):

    blender -b --factory-startup --python test_bridge.py --python-exit-code 3 -- \
            --studio <studio_dir> --out <result.json>

Covers protocol/validation errors, idempotent replay, upsert, exception
isolation (timer survival), timeout, snapshot file + reopen header,
E_INTERRUPTED recovery, E_BAD_JSON, registry static scan, purge_owned and
status.json heartbeat. Uses an isolated runtime root under out/_lm_test_bridge.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path


def _args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    a = {"studio": None, "out": None}
    i = 0
    while i < len(argv):
        if argv[i] in ("--studio", "--out") and i + 1 < len(argv):
            a[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            i += 1
    return a


def main():
    a = _args()
    studio = os.path.abspath(a["studio"])
    out_path = os.path.abspath(a["out"]) if a.get("out") else os.path.join(studio, "out", "live_macro_bridge_test.json")
    os.environ["LIVE_MACRO_STUDIO"] = studio
    os.environ["LIVE_MACRO_ROOT"] = os.path.join(studio, "live_macro_bridge")
    if studio not in sys.path:
        sys.path.insert(0, studio)

    import bpy
    from live_macro_bridge.config import Config
    from live_macro_bridge.bridge import Bridge
    from live_macro_bridge.registry import scan_source
    from live_macro_bridge.util import new_id

    t_start = time.time()
    rt = Path(studio) / "out" / "_lm_test_bridge"
    if rt.exists():
        shutil.rmtree(rt, ignore_errors=True)
    rt.mkdir(parents=True, exist_ok=True)

    checks = []

    def check(name, ok, detail=None):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    # clean scene: remove all objects / collections, recreate LM_Stage1..4
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for n in ("LM_Stage1", "LM_Stage2", "LM_Stage3", "LM_Stage4"):
        col = bpy.data.collections.new(n)
        scene.collection.children.link(col)

    cfg = Config(studio=studio, runtime_root=str(rt))
    bridge = Bridge(cfg, headless=True)
    bridge.init_session(new=True, session_id="s_test_bridge", recipe_id=None)
    bridge.recover_interrupted()
    bridge.write_status(force=True)

    # 1) registry
    ids = bridge.registry.ids()
    expected = ["s1.scene_base", "s1.primitive", "s1.text_3d", "s1.empty", "s1.parent",
                "s1.duplicate_linear", "s1.collection", "s1.place_asset",
                "s2.pbr_material", "s2.principled", "s2.text_material", "s2.glass_acrylic",
                "s2.procedural_variation", "s2.assign",
                "s3.color_management", "s3.world_hdri", "s3.light", "s3.three_point",
                "s3.volume_fog", "s3.dof", "s3.eevee",
                "s4.camera", "s4.frame_range", "s4.keyframe_transform", "s4.camera_orbit",
                "s4.dolly_push", "system.snapshot", "system.set_view", "system.purge_owned"]
    missing = [b for b in expected if b not in ids]
    check("registry_loaded", len(ids) >= len(expected) and not missing,
          {"blocks": len(ids), "missing": missing, "errors": bridge.registry.errors[:5]})
    check("registry_validate_zero_errors", len(bridge.registry.validate()) == 0, bridge.registry.validate()[:5])
    check("registry_no_debug_exec", "debug.exec" not in ids, {"has_debug_exec": "debug.exec" in ids})
    check("static_scan_detects_forbidden", bool(scan_source("import subprocess\n"))
          and bool(scan_source("bpy.ops.wm.open_mainfile()\n")) and not scan_source("import math\n"),
          {"subprocess": scan_source("import subprocess"), "wm_open": scan_source("bpy.ops.wm.open_mainfile()")})

    seq_box = [0]

    def send(block, params=None, stage=None, macro_id="", seq=None, rid=None, expected_rev="__current__",
             timeout_sec=None, protocol_version=1, session_id=None, raw=None, filename=None, process=True):
        if seq is None:
            seq_box[0] += 1
            seq = seq_box[0]
        rid = rid or new_id()
        if raw is not None:
            name = filename or ("%06d_%s.json" % (seq, rid))
            (cfg.inbox / name).write_text(raw, encoding="utf-8")
        else:
            cmd = {
                "protocol_version": protocol_version,
                "id": rid,
                "seq": seq,
                "session_id": session_id if session_id is not None else bridge.session["session_id"],
                "stage": stage,
                "block": block,
                "macro_id": macro_id,
                "params": params or {},
                "timeout_sec": timeout_sec,
                "expected_scene_revision": (bridge.session["scene_revision"] if expected_rev == "__current__" else expected_rev),
                "created_at": "2026-12-18T17:00:00+09:00",
            }
            if cmd["timeout_sec"] is None:
                cmd.pop("timeout_sec")
            if cmd["expected_scene_revision"] is None:
                cmd.pop("expected_scene_revision")
            bridge.enqueue(cmd, seq=seq)
        if not process:
            return None
        return bridge.process_next()

    def err_code(res):
        return ((res or {}).get("error") or {}).get("code")

    try:
        # 2) valid base command
        r = send("s1.scene_base", {"resolution": [540, 960], "fps": 30, "frame_range": [1, 30]}, stage=1)
        check("scene_base_succeeded", r["status"] == "succeeded" and r["scene_revision"] == 1, r)
        rev1 = r["scene_revision"]

        # 3) idempotent replay (same id & seq)
        rid_replay = r["id"]
        r2 = send("s1.scene_base", {"resolution": [540, 960], "fps": 30, "frame_range": [1, 30]}, stage=1,
                  seq=r["seq"], rid=rid_replay)
        check("idempotent_replay", r2["status"] == "succeeded" and r2["scene_revision"] == rev1 and r2["id"] == rid_replay,
              {"status": r2["status"], "rev": r2["scene_revision"]})
        audit_text = (cfg.audit / "commands.jsonl").read_text(encoding="utf-8")
        check("replay_audited", '"type": "replay"' in audit_text, None)

        # 4) validation errors
        r = send("s1.scene_base", {}, stage=1, seq=r["seq"])  # seq <= last_seq, new id
        check("E_SEQ", r["status"] == "failed" and err_code(r) == "E_SEQ", err_code(r))
        r = send("s1.scene_base", {}, stage=1, session_id="s_wrong")
        check("E_SESSION", r["status"] == "failed" and err_code(r) == "E_SESSION", err_code(r))
        r = send("s1.scene_base", {}, stage=1, protocol_version=2)
        check("E_PROTOCOL", r["status"] == "failed" and err_code(r) == "E_PROTOCOL", err_code(r))
        r = send("s9.hack", {}, stage=1)
        check("E_NO_BLOCK", r["status"] == "failed" and err_code(r) == "E_NO_BLOCK", err_code(r))
        r = send("debug.exec", {"code": "print(1)"}, stage=1)
        check("debug_exec_blocked", r["status"] == "failed" and err_code(r) == "E_NO_BLOCK", err_code(r))
        r = send("s1.primitive", {"shape": "box", "dimensions": [1, 1, 1]}, stage=2, macro_id="x")
        check("E_STAGE", r["status"] == "failed" and err_code(r) == "E_STAGE", err_code(r))
        r = send("s1.primitive", {"shape": "box", "dimensions": [1, 1, 1], "bogus": 1}, stage=1, macro_id="x")
        check("E_PARAMS_extra_prop", r["status"] == "failed" and err_code(r) == "E_PARAMS" and "bogus" in str(r.get("error")),
              r.get("error"))
        r = send("s1.primitive", {"shape": "box"}, stage=1, macro_id="x")
        check("E_PARAMS_block_path", r["status"] == "failed" and err_code(r) == "E_PARAMS" and r["error"].get("path") == "dimensions",
              r.get("error"))
        r = send("s1.primitive", {"shape": "box", "dimensions": [1, 1, 1]}, stage=1)
        check("E_MACRO_ID_required", r["status"] == "failed" and err_code(r) == "E_MACRO_ID", err_code(r))
        r = send("s1.primitive", {"shape": "box", "dimensions": [1, 1, 1]}, stage=1, macro_id="Bad-Id!")
        check("E_MACRO_ID_pattern", r["status"] == "failed" and err_code(r) == "E_MACRO_ID", err_code(r))
        r = send("s1.scene_base", {}, stage=1, expected_rev=rev1 + 5)
        check("E_REVISION", r["status"] == "failed" and err_code(r) == "E_REVISION", err_code(r))
        r = send("s1.scene_base", {}, stage=1, timeout_sec=999)
        check("E_PARAMS_timeout", r["status"] == "failed" and err_code(r) == "E_PARAMS", err_code(r))
        r = send("system.set_view", {"viewport_mode": "RENDERED"}, stage=1)
        check("set_view_rejects_rendered", r["status"] == "failed" and err_code(r) == "E_PARAMS", err_code(r))
        r = send("system.set_view", {"viewport_mode": "SOLID"}, stage=1)
        check("set_view_solid_headless", r["status"] == "succeeded" and r["result"]["viewport_mode"] == "SOLID", r.get("result"))

        # 5) primitive + upsert
        r = send("s1.primitive", {"shape": "box", "dimensions": [1, 1, 1], "location": [0, 0, 0.5]}, stage=1, macro_id="cube_test")
        check("primitive_succeeded", r["status"] == "succeeded" and "cube_test" in r["result"]["objects"], r.get("result"))
        cnt1 = r["objects_count"]
        r = send("s1.primitive", {"shape": "box", "dimensions": [1, 1, 1], "location": [1, 0, 0.5]}, stage=1, macro_id="cube_test")
        names = [o.name for o in bpy.data.objects]
        ob = bpy.data.objects.get("cube_test")
        check("upsert_no_duplicate", r["status"] == "succeeded" and r["objects_count"] == cnt1
              and not any(n.endswith(".001") for n in names) and ob is not None and abs(ob.location.x - 1.0) < 1e-6,
              {"count": r["objects_count"], "names": names, "x": ob.location.x if ob else None})

        # 6) target / asset errors
        r = send("s2.principled", {"target": "macro/no_such_object"}, stage=2, macro_id="mat_x")
        check("E_TARGET", r["status"] == "failed" and err_code(r) == "E_TARGET", err_code(r))
        r = send("s2.pbr_material", {"target": "macro/cube_test", "material_id": "nope_missing_asset"}, stage=2, macro_id="mat_y")
        check("E_ASSET_unknown", r["status"] == "failed" and err_code(r) == "E_ASSET", err_code(r))
        r = send("s2.pbr_material", {"target": "macro/cube_test", "material_id": "../../Windows"}, stage=2, macro_id="mat_z")
        check("E_ASSET_path_escape", r["status"] == "failed" and err_code(r) == "E_ASSET", err_code(r))
        r = send("s1.place_asset", {"asset_id": "no_prop_asset"}, stage=1, macro_id="prop_x")
        check("place_asset_E_ASSET", r["status"] == "failed" and err_code(r) == "E_ASSET", err_code(r))

        # 7) exception isolation + timeout (test-only blocks)
        def _boom(api, params, ctx):
            raise RuntimeError("intentional boom")

        def _slow(api, params, ctx):
            time.sleep(0.35)
            return {"slept": 0.35}

        bridge.registry.add_test_block({
            "id": "test.fail", "stage": 1, "version": "1.0.0", "summary": "test failing block",
            "params_schema": {"type": "object", "properties": {}, "additionalProperties": False},
            "mutates": True, "timeout_sec": 10,
        }, _boom)
        bridge.registry.add_test_block({
            "id": "test.slow", "stage": 1, "version": "1.0.0", "summary": "test slow block",
            "params_schema": {"type": "object", "properties": {}, "additionalProperties": False},
            "mutates": True, "timeout_sec": 10,
        }, _slow)
        r = send("test.fail", {}, stage=1)
        check("E_BLOCK_exception_isolated", r["status"] == "failed" and err_code(r) == "E_BLOCK"
              and "intentional boom" in str(r.get("error")), r.get("error"))
        r = send("test.slow", {}, stage=1, timeout_sec=0.1)
        check("E_TIMEOUT", r["status"] == "failed" and err_code(r) == "E_TIMEOUT", err_code(r))
        r = send("s1.primitive", {"shape": "cube", "dimensions": [0.5, 0.5, 0.5], "location": [-1, 0, 0.25]}, stage=1, macro_id="cube_after_fail")
        check("next_command_after_errors", r["status"] == "succeeded", r.get("error"))

        # 8) snapshot + reopen header
        r = send("system.snapshot", {"label": "S1", "note": "bridge test"}, stage=1)
        snap = (r.get("result") or {}).get("snapshot")
        snap_ok = bool(snap and os.path.exists(snap) and os.path.getsize(snap) > 0)
        listed = []
        if snap_ok:
            with bpy.data.libraries.load(snap, link=False) as (df, dt):
                listed = list(df.objects)
        check("snapshot_created", r["status"] == "succeeded" and snap_ok and "cube_test" in listed,
              {"snapshot": snap, "bytes": os.path.getsize(snap) if snap and os.path.exists(snap) else 0,
               "objects_in_file": len(listed), "block": r.get("block")})
        sess = json.loads(cfg.session_path.read_text(encoding="utf-8"))
        check("session_snapshot_index", len(sess.get("snapshots") or []) == 1
              and sess["snapshots"][0]["label"] == "S1", sess.get("snapshots"))

        # 9) E_INTERRUPTED recovery
        fake = {"protocol_version": 1, "id": "interrupted_test_1", "seq": 9999, "session_id": "s_test_bridge",
                "stage": 1, "block": "s1.scene_base", "params": {}}
        (cfg.processing / "009999_interrupted_test_1.json").write_text(json.dumps(fake), encoding="utf-8")
        n_rec = bridge.recover_interrupted()
        rec_res = json.loads((cfg.outbox / "interrupted_test_1.result.json").read_text(encoding="utf-8"))
        check("E_INTERRUPTED_recovery", n_rec == 1 and rec_res["status"] == "failed"
              and rec_res["error"]["code"] == "E_INTERRUPTED", {"n": n_rec, "code": rec_res["error"]["code"]})

        # 10) E_BAD_JSON
        (cfg.inbox / "000001_badjson_test.json").write_text("{not valid json", encoding="utf-8")
        rb = bridge.process_next()
        check("E_BAD_JSON", rb is not None and rb["status"] == "failed" and rb["error"]["code"] == "E_BAD_JSON",
              rb.get("error") if rb else None)

        # 11) purge_owned
        r = send("system.purge_owned", {}, stage=1)
        check("purge_owned", r["status"] == "succeeded" and len(bpy.data.objects) == 0,
              {"objects_left": [o.name for o in bpy.data.objects], "purged": r["result"]})

        # 12) status heartbeat
        st = json.loads(cfg.status_path.read_text(encoding="utf-8"))
        need = ["protocol_version", "bridge_version", "blender_version", "pid", "session_id", "scene_revision",
                "last_seq", "last_status", "objects_count", "materials_count", "viewport_mode", "queue_depth",
                "render_engine", "updated_at"]
        miss = [k for k in need if k not in st]
        check("status_json_fields", not miss and st["pid"] == os.getpid() and st["session_id"] == "s_test_bridge",
              {"missing": miss, "pid": st.get("pid")})
        check("status_updated_at_fresh", (time.time() - time.mktime(time.strptime(st["updated_at"][:19], "%Y-%m-%dT%H:%M:%S"))) < 30
              if st.get("updated_at") else False, st.get("updated_at"))
    except Exception as e:  # noqa: BLE001
        checks.append({"name": "harness_exception", "ok": False, "detail": traceback.format_exc()[-2000:]})

    elapsed = round(time.time() - t_start, 2)
    failed = [c for c in checks if not c["ok"]]
    result = {"ok": len(failed) == 0, "checks": checks, "passed": len(checks) - len(failed),
              "failed": len(failed), "seconds": elapsed, "blocks": len(bridge.registry.blocks),
              "outbox_results": len(list(cfg.outbox.glob("*.result.json")))}
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("BRIDGE_TEST_RESULT " + json.dumps({"ok": result["ok"], "passed": result["passed"], "failed": result["failed"],
                                              "seconds": elapsed, "out": out_path}, ensure_ascii=True), flush=True)
    try:
        shutil.rmtree(rt, ignore_errors=True)
    except Exception:
        pass
    if not result["ok"]:
        raise RuntimeError("test_bridge failed: %d checks" % len(failed))


if __name__ == "__main__":
    main()
