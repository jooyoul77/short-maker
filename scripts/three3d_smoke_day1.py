"""3D 스튜디오 1일차 스모크 (Blender 5.2.6 LTS + MPFB 2.0.18) — `blender -b -P` 로만 실행.

검사 S1~S5 (docs/3d_mvp_plan.md §2.5):
  S1 MPFB 모듈 로드            : HumanService / RigService / TargetService 동적 import 성공
  S2 사람 생성                  : create_human() 정점 수 > 10,000
  S3 리그 부착                  : add_builtin_rig(basemesh, "default") 예외 없음, 본 수 > 50
  S4 Rigify 경로                : check_for_rigify() True + rigify.human_toes metarig 부착(+생성 시도)
  S5 GLB 내보내기               : export_scene.gltf 성공 + 파일 크기 > 500KB (+ GLB JSON 청크 skins/joints 확인)

인자(선택): `-- --out <smoke_day1.json> --work-dir <dir>`
종료: 모두 통과 0, 하나라도 실패 1, 스크립트 예외는 Blender `--python-exit-code 3` 로 3.
"""
import json
import os
import struct
import sys
import time
import traceback
from datetime import datetime, timezone, timedelta

import bpy
import addon_utils

KST = timezone(timedelta(hours=9))


def _args():
    argv = sys.argv
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    out, work = None, None
    i = 0
    while i < len(rest):
        if rest[i] == "--out" and i + 1 < len(rest):
            out = rest[i + 1]; i += 2
        elif rest[i] == "--work-dir" and i + 1 < len(rest):
            work = rest[i + 1]; i += 2
        else:
            i += 1
    return out, work


def _dynamic_import(package_suffix, key):
    import importlib
    for mod in list(sys.modules):
        if mod.endswith(package_suffix):
            m = importlib.import_module(mod)
            if hasattr(m, key):
                return getattr(m, key)
    # fallback: direct import (extension is installed as bl_ext.user_default.mpfb)
    for cand in ("bl_ext.user_default.mpfb",):
        try:
            m = importlib.import_module(cand + package_suffix[len(".mpfb"):] if package_suffix.startswith(".mpfb") else cand + "." + package_suffix.lstrip("."))
            if hasattr(m, key):
                return getattr(m, key)
        except Exception:
            pass
    raise ImportError("MPFB not loaded/installed: " + package_suffix)


def glb_json_chunk(path):
    data = open(path, "rb").read()
    magic, ver, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a GLB")
    off = 12
    while off < length:
        clen, ctype = struct.unpack_from("<I4s", data, off); off += 8
        if ctype == b"JSON":
            return json.loads(data[off:off + clen].decode("utf-8").rstrip("\x00 "))
        off += clen
    raise ValueError("no JSON chunk")


def main():
    out_path, work_dir = _args()
    if not out_path:
        out_path = os.path.join(work_dir or ".", "smoke_day1.json")
    if not work_dir:
        work_dir = os.path.dirname(os.path.abspath(out_path))
    os.makedirs(work_dir, exist_ok=True)
    glb_path = os.path.join(work_dir, "smoke_day1.glb")

    started = time.time()
    def _s(v):
        if isinstance(v, (bytes, bytearray)):
            return bytes(v).decode("utf-8", "replace")
        return v

    res = {
        "schema_version": "1.0",
        "kind": "smoke_day1",
        "started_at": datetime.now(KST).isoformat(timespec="seconds"),
        "blender": {"version_string": str(bpy.app.version_string), "version": [int(x) for x in bpy.app.version],
                    "build_hash": _s(getattr(bpy.app, "build_hash", None))},
        "checks": {}, "errors": [],
    }

    def rec(name, ok, metrics, error=""):
        res["checks"][name] = {"ok": bool(ok), "metrics": metrics, "error": error}

    # ---- Rigify (Blender 번들 core addon) 활성화 -------------------------
    try:
        addon_utils.enable("rigify", default_set=True)
    except Exception as e:
        res["errors"].append("rigify enable: %r" % (e,))

    S = {}
    # ---- S1 MPFB 모듈 로드 -----------------------------------------------
    try:
        HumanService = _dynamic_import(".mpfb.services.humanservice", "HumanService")
        RigService = _dynamic_import(".mpfb.services.rigservice", "RigService")
        TargetService = _dynamic_import(".mpfb.services.targetservice", "TargetService")
        SystemService = _dynamic_import(".mpfb.services.systemservice", "SystemService")
        S = dict(HumanService=HumanService, RigService=RigService,
                 TargetService=TargetService, SystemService=SystemService)
        mpfb_mod = HumanService.__module__.split(".")[0:4]
        manifest = None
        try:
            import bl_ext.user_default.mpfb as _mpfb_pkg
            manifest = os.path.join(os.path.dirname(_mpfb_pkg.__file__), "blender_manifest.toml")
        except Exception:
            pass
        rec("S1", True, {"module": HumanService.__module__,
                         "manifest": manifest,
                         "manifest_exists": bool(manifest and os.path.isfile(manifest))})
    except Exception as e:
        rec("S1", False, {}, repr(e))
        res["errors"].append("S1: " + traceback.format_exc(limit=2))

    # ---- S2 사람 생성 ------------------------------------------------------
    basemesh = None
    if S:
        try:
            t0 = time.time()
            macro = TargetService.get_default_macro_info_dict()
            basemesh = HumanService.create_human(macro_detail_dict=macro, feet_on_ground=True)
            nv = len(basemesh.data.vertices) if basemesh else 0
            rec("S2", nv > 10000, {"vertices": nv, "object": getattr(basemesh, "name", None),
                                   "seconds": round(time.time() - t0, 2)})
        except Exception as e:
            rec("S2", False, {}, repr(e))
            res["errors"].append("S2: " + traceback.format_exc(limit=3))
            basemesh = None

    # ---- S3 리그 부착 (default) ------------------------------------------
    arm = None
    if S and basemesh is not None:
        try:
            t0 = time.time()
            arm = HumanService.add_builtin_rig(basemesh, "default")
            nb = len(arm.data.bones) if arm is not None else 0
            deform = sum(1 for b in arm.data.bones if b.use_deform) if arm is not None else 0
            rec("S3", nb > 50, {"rig": getattr(arm, "name", None), "bones": nb,
                                "deform_bones": deform,
                                "vertex_groups": len(basemesh.vertex_groups),
                                "seconds": round(time.time() - t0, 2)})
        except Exception as e:
            rec("S3", False, {}, repr(e))
            res["errors"].append("S3: " + traceback.format_exc(limit=3))
            arm = None

    # ---- S5 GLB 내보내기 (S3 결과물) ---------------------------------------
    if S and basemesh is not None and arm is not None:
        try:
            t0 = time.time()
            bpy.ops.object.select_all(action="DESELECT")
            arm.select_set(True)
            basemesh.select_set(True)
            bpy.context.view_layer.objects.active = arm
            bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", use_selection=True,
                                      export_yup=True, export_apply=False, export_skins=True,
                                      export_animations=False)
            size = os.path.getsize(glb_path) if os.path.exists(glb_path) else 0
            extra = {}
            try:
                doc = glb_json_chunk(glb_path)
                extra = {"skins": len(doc.get("skins", [])),
                         "joints": len(doc["skins"][0]["joints"]) if doc.get("skins") else 0,
                         "meshes": len(doc.get("meshes", [])),
                         "materials": len(doc.get("materials", [])),
                         "animations": len(doc.get("animations", []))}
            except Exception as ge:
                extra = {"parse_error": repr(ge)}
            rec("S5", size > 500 * 1024, {"path": glb_path, "bytes": size,
                                          "seconds": round(time.time() - t0, 2), **extra})
        except Exception as e:
            rec("S5", False, {}, repr(e))
            res["errors"].append("S5: " + traceback.format_exc(limit=3))

    # ---- S4 Rigify 경로 -----------------------------------------------------
    if S:
        try:
            rigify_ok = bool(S["SystemService"].check_for_rigify())
            metrics = {"check_for_rigify": rigify_ok}
            ok = rigify_ok
            err = ""
            if rigify_ok:
                # 1차 사람 오브젝트들을 지우고 새 사람에 metarig 부착
                for ob in list(bpy.data.objects):
                    try:
                        bpy.data.objects.remove(ob, do_unlink=True)
                    except Exception:
                        pass
                basemesh2 = S["HumanService"].create_human(
                    macro_detail_dict=S["TargetService"].get_default_macro_info_dict(), feet_on_ground=True)
                t0 = time.time()
                meta = S["HumanService"].add_builtin_rig(basemesh2, "rigify.human_toes")
                metrics["metarig"] = getattr(meta, "name", None)
                metrics["metarig_bones"] = len(meta.data.bones) if meta else 0
                metrics["attach_seconds"] = round(time.time() - t0, 2)
                ok = meta is not None and metrics["metarig_bones"] > 50
                if ok:
                    try:
                        t0 = time.time()
                        gen = S["RigService"].generate_rigify_rig(meta, name="rig", meta_rig_action="hide")
                        metrics["generated"] = getattr(gen, "name", None)
                        metrics["generated_bones"] = (len(gen.data.bones) if gen else 0)
                        metrics["generate_seconds"] = round(time.time() - t0, 2)
                        metrics["generate_ok"] = gen is not None
                    except Exception as ge:
                        metrics["generate_ok"] = False
                        metrics["generate_error"] = repr(ge)
            rec("S4", ok, metrics, err)
        except Exception as e:
            rec("S4", False, {}, repr(e))
            res["errors"].append("S4: " + traceback.format_exc(limit=3))

    passed = sum(1 for c in res["checks"].values() if c.get("ok"))
    total = 5
    res["summary"] = {"passed": passed, "total": total,
                      "status": "pass" if passed == total else "fail"}
    res["ok"] = passed == total
    res["seconds"] = round(time.time() - started, 2)
    res["ended_at"] = datetime.now(KST).isoformat(timespec="seconds")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    print("SMOKE_RESULT " + json.dumps(res, ensure_ascii=True, separators=(",", ":")))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    try:
        rc = main()
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        rc = 1
    sys.exit(rc)
