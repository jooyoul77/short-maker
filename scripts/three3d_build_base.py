"""425: 3D 스튜디오 D2 — 경제·뉴스 앵커 3D 캐릭터(anchor_v1) 베이스 생성.

`blender -b --python scripts/three3d_build_base.py --python-exit-code 3 -- ...` 로만 실행한다.
(Blender 안에서 도는 스크립트: 일반 파이썬으로 실행하면 bpy import 에서 실패한다.)

하는 일 (MakeHuman system assets CC0 + Rigify)
  1) MPFB 2.0.18 로 사람 생성 — 경제·뉴스용 단정한 앵커(남성 · 30~40대 · 동양인 · 정돈된 체형)
  2) 피부(skins/middleage_asian_male) · 눈(high-poly) · 눈썹(eyebrow003) · 속눈썹(eyelashes01)
     · 치아(teeth_base) · 머리(hair/short04, 옆가르마 단발) · 의상(male_elegantsuit01, 다크 정장+타이)
     · 신발(shoes04, 검정 구두+양말)을 GAMEENGINE 머티리얼(Principled BSDF → glTF 호환)로 장착
  3) Rigify(`rigify.human_toes`) 메타리그 부착 → 풀 리그 생성(실측 1,090본 기준). 메타리그는 hide 로 보존.
  4) 저장 (<out-dir> 기본: D:/tools/3d-studio/characters/anchor_v1):
       base_character.blend          — 캐릭터 정본(리그 + 메타리그 숨김)
       character_definition.json     — MPFB serialize 레시피(체형·에셋·머티리얼)
       anchor_v1.glb                 — 헬퍼 제거 export 사본에서 glTF(GLB) 내보내기
       preview_front.png, preview_34.png — EEVEE 렌더(실패 시 Workbench 폴백), 1080x1920
       build_result.json             — 실측 요약(마지막 줄 `BUILD_RESULT {json}`)

환경 (D:\\tools\\3d-studio 고정, --factory-startup 금지)
  BLENDER_USER_CONFIG=D:\\tools\\3d-studio\\blender_config
  BLENDER_USER_EXTENSIONS=D:\\tools\\3d-studio\\blender_extensions
  (설치 스크립트와 같이 BLENDER_USER_SCRIPTS / BLENDER_USER_DATAFILES 도 studio 아래를 가리킨다)
  리눅스 작업대 검증 시에는 같은 스크립트에 --studio <testroot> 만 바꿔 넘기면 된다.

인자(`--` 뒤, 모두 선택):
  --studio <dir>      기본 D:/tools/3d-studio
  --out-dir <dir>     기본 <studio>/characters/anchor_v1
  --character-id id   기본 anchor_v1
  --width 1080 --height 1920 --samples 32
  --engine auto|eevee|workbench   기본 auto (EEVEE 시도 후 실패하면 Workbench)
  --skip-render       미리보기 PNG 생략(스모크용)
  --no-shadows        EEVEE 섀도 끔(작업대 리눅스 소프트웨어 GL 메모리 한계 우회 — Windows 기본은 켬)
종료코드: 0 성공, 1 실패(사유는 build_result.json / 로그), 예외는 Blender `--python-exit-code 3`.
콘솔 출력은 cp949 안전을 위해 ASCII 로그만 찍는다(JSON 파일은 UTF-8).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import os
import struct
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone

import bpy
import addon_utils

KST = timezone(timedelta(hours=9))

SCHEMA = "three3d_build_base_v1"
TASK_ID = "425"
CHARACTER_ID_DEFAULT = "anchor_v1"
CHARACTER_NAME = "경제·뉴스 앵커 v1 (정장)"
WIN_STUDIO = "D:/tools/3d-studio"

# ---- 경제·뉴스 앵커 레시피 (MakeHuman system assets CC0) -------------------
# 남성 · 40대 초중반 · 동양인 · 단정한 체형(약간 슬림·어깨 있는 비율)
MACRO = {
    "gender": 1.0,      # 1.0 = male
    "age": 0.60,        # 0.5 = 25세 기준, 0.60 ~ 40대 초중반
    "muscle": 0.55,
    "weight": 0.45,
    "proportions": 0.62,
    "height": 0.56,
    "cupsize": 0.5,
    "firmness": 0.5,
    "race": {"asian": 1.0, "caucasian": 0.0, "african": 0.0},
}
SKIN_FRAGMENT = "middleage_asian_male/middleage_asian_male.mhmat"
SKIN_TYPE = "GAMEENGINE"        # Principled BSDF → EEVEE·glTF 모두 호환
MATERIAL_TYPE = "GAMEENGINE"
SUBDIV_LEVELS = 1               # 뷰포트 0 / 렌더 1 (렌더 품질용, GLB 는 export_apply=False 라 base 그대로)

# 장착 순서: 눈 → 눈썹 → 속눈썹 → 치아 → 머리 → 옷 (MPFB characterbuilder 의 bodypart 순서와 동일)
BODYPARTS = [
    ("eyes", "eyes/high-poly/high-poly.mhclo", "high-poly eyes (brown iris = mhclo 기본)"),
    ("eyebrows", "eyebrows/eyebrow003/eyebrow003.mhclo", "neat straight eyebrows"),
    ("eyelashes", "eyelashes/eyelashes01/eyelashes01.mhclo", "subtle eyelashes"),
    ("teeth", "teeth/teeth_base/teeth_base.mhclo", "neutral teeth"),
    ("hair", "hair/short04/short04.mhclo", "neat side-part short hair"),
]
CLOTHES = [
    ("clothes/male_elegantsuit01/male_elegantsuit01.mhclo", "dark three-piece suit + shirt + tie"),
    ("clothes/shoes04/shoes04.mhclo", "black lace-up dress shoes + dark socks"),
]
METARIG = "rigify.human_toes"
RIG_OBJECT_NAME = "rig"
RIGIFY_BONES_BASELINE = 1090    # #424 smoke S4 실측값 (같은 Blender 5.2.6 + MPFB 2.0.18 + human_toes)


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def log(msg: str) -> None:
    # cp949 콘솔 안전: ASCII 만
    print("[%s] %s" % (datetime.now(KST).strftime("%H:%M:%S"), msg), flush=True)


def sha256_file(path: str, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def parse_args():
    argv = sys.argv
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(prog="three3d_build_base")
    p.add_argument("--studio", default=os.environ.get("THREE3D_STUDIO", WIN_STUDIO))
    p.add_argument("--out-dir", default=None)
    p.add_argument("--character-id", default=CHARACTER_ID_DEFAULT)
    p.add_argument("--width", type=int, default=1080)
    p.add_argument("--height", type=int, default=1920)
    p.add_argument("--samples", type=int, default=32)
    p.add_argument("--engine", default="auto", choices=["auto", "eevee", "workbench"])
    p.add_argument("--skip-render", action="store_true")
    p.add_argument("--no-shadows", action="store_true",
                   help="EEVEE 섀도 끔 (작업대 리눅스 소프트웨어 GL 메모리 한계 우회 — Windows 기본은 켬)")
    return p.parse_args(rest)


# ---- MPFB 동적 import (확장은 실행 시점 모듈 경로가 달라 일반 import 가 안 된다) ----
def mpfb_get(module_tail: str, attr: str):
    """`mpfb.services.<module_tail>.<attr>` 를 sys.modules 에서 찾거나 bl_ext 경로로 import."""
    suffix = ".mpfb.services." + module_tail
    for mod_name in list(sys.modules):
        if mod_name.endswith(suffix):
            mod = sys.modules[mod_name]
            if hasattr(mod, attr):
                return getattr(mod, attr)
    for prefix in ("bl_ext.user_default.mpfb.services.", "mpfb.services."):
        try:
            mod = importlib.import_module(prefix + module_tail)
            if hasattr(mod, attr):
                return getattr(mod, attr)
        except Exception:
            continue
    raise ImportError("MPFB service not available: %s.%s" % (module_tail, attr))


def mpfb_module_name(module_tail: str) -> str:
    suffix = ".mpfb.services." + module_tail
    for mod_name in list(sys.modules):
        if mod_name.endswith(suffix):
            return mod_name
    return ""


def resolve_asset(AssetService, fragment: str, subdir: str) -> str:
    """MakeHuman 에셋 fragment(예: clothes/male_elegantsuit01/male_elegantsuit01.mhclo) -> 절대 경로."""
    basename = os.path.basename(fragment)
    try:
        path = AssetService.find_asset_absolute_path(basename, subdir)
    except Exception:
        path = None
    if not path:
        # fallback: user_data/<subdir>/<fragment>
        try:
            root = AssetService.get_asset_roots(subdir)
        except Exception:
            root = []
        cands = [os.path.join(r, fragment) for r in (root or [])]
        cands.append(os.path.join(os.path.dirname(__file__), fragment))
        path = next((c for c in cands if os.path.isfile(c)), None)
    if not path or not os.path.isfile(str(path)):
        raise FileNotFoundError("asset not found: %s (%s)" % (fragment, subdir))
    return str(path)


def clear_scene() -> None:
    for ob in list(bpy.data.objects):
        try:
            bpy.data.objects.remove(ob, do_unlink=True)
        except Exception:
            pass
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras,
                 bpy.data.armatures, bpy.data.curves, bpy.data.worlds):
        for blk in list(coll):
            if blk.users == 0:
                try:
                    coll.remove(blk)
                except Exception:
                    pass


def world_bbox_z(obj):
    """월드 좌표 기준 (min_z, max_z)."""
    from mathutils import Vector
    bpy.context.view_layer.update()
    zs = [(obj.matrix_world @ Vector(c)).z for c in obj.bound_box]
    return min(zs), max(zs)


def evaluated_height(basemesh):
    """(구버전) 평가 메시 기준 키 — 마스크로 발이 잘린 몸만 재면 작게 나와 악세사리(구두)와 비교해야 한다."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = basemesh.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        zs = [(ev.matrix_world @ v.co).z for v in me.vertices]
    finally:
        ev.to_mesh_clear()
    if not zs:
        return 0.0, 0.0
    return max(zs) - min(zs), min(zs)


def character_bounds(rig):
    """리그 자식 캐릭터 메시 전부(몸·정장·구두·머리…)를 평가 결과 기준으로 합친 월드 바운딩박스.
    신발이 마스크로 몸 발을 가려도 전체 키는 신발 밑창부터 머리끝까지여야 한다."""
    dg = bpy.context.evaluated_depsgraph_get()
    bpy.context.view_layer.update()
    xmin = ymin = zmin = 1e9
    xmax = ymax = zmax = -1e9
    for ob in rig.children_recursive:
        if ob.type != "MESH" or ob.name.startswith("WGT-") or ob.hide_render:
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            mw = ev.matrix_world
            for v in me.vertices:
                x, y, z = mw @ v.co
                if x < xmin: xmin = x
                if x > xmax: xmax = x
                if y < ymin: ymin = y
                if y > ymax: ymax = y
                if z < zmin: zmin = z
                if z > zmax: zmax = z
        finally:
            ev.to_mesh_clear()
    if xmin > xmax:
        return {"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0]}
    return {"min": [xmin, ymin, zmin], "max": [xmax, ymax, zmax]}


def mesh_stats(obj):
    me = obj.data
    try:
        me.calc_loop_triangles()
        tris = len(me.loop_triangles)
    except Exception:
        tris = sum(max(0, len(p.vertices) - 2) for p in me.polygons)
    return {"name": obj.name, "vertices": len(me.vertices), "polygons": len(me.polygons),
            "triangles": tris, "materials": len(me.materials),
            "modifiers": [m.type for m in obj.modifiers]}


def move_feet_to_ground(basemesh, ObjectService):
    """장착·리깅 뒤 가장 낮은 몸 정점이 z=0 에 오도록 루트를 이동 (characterbuilder 와 동일)."""
    root = ObjectService.find_object_of_type_amongst_nearest_relatives(basemesh, "Skeleton") or basemesh
    try:
        local_lowest = ObjectService.get_lowest_point(basemesh)
        mw = basemesh.matrix_world
        lowest_world_z = mw.translation.z + mw.to_scale().z * local_lowest
        root.location.z -= lowest_world_z
        bpy.context.view_layer.update()
        return float(lowest_world_z)
    except Exception as e:  # noqa: BLE001
        log("grounding skipped: %r" % (e,))
        return None


def glb_info(path: str) -> dict:
    """GLB JSON 청크 파싱 — skins/joints/meshes/materials/nodes 카운트."""
    data = open(path, "rb").read()
    magic, ver, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError("not a GLB")
    off = 12
    doc = None
    while off < length:
        clen, ctype = struct.unpack_from("<I4s", data, off)
        off += 8
        if ctype == b"JSON":
            doc = json.loads(data[off:off + clen].decode("utf-8").rstrip("\x00 "))
            break
        off += clen
    if doc is None:
        raise ValueError("no JSON chunk")
    skins = doc.get("skins", [])
    return {
        "bytes": os.path.getsize(path),
        "version": ver,
        "skins": len(skins),
        "joints": len(skins[0].get("joints", [])) if skins else 0,
        "meshes": len(doc.get("meshes", [])),
        "materials": len(doc.get("materials", [])),
        "nodes": len(doc.get("nodes", [])),
        "animations": [a.get("name") for a in doc.get("animations", [])],
        "images": len(doc.get("images", [])),
    }


def png_info(path: str) -> dict:
    """PNG IHDR 해상도 + (Blender numpy 로) 밝기 통계를 기록해 빈 그림을 걸러 낸다."""
    with open(path, "rb") as f:
        head = f.read(33)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    w, h = struct.unpack(">II", head[16:24])
    bit_depth, color_type = head[24], head[25]
    info = {"bytes": os.path.getsize(path), "width": w, "height": h,
            "bit_depth": bit_depth, "color_type": color_type}
    try:
        import numpy as np
        img = bpy.data.images.load(path, check_existing=False)
        try:
            px = np.empty(w * h * 4, dtype=np.float32)
            img.pixels.foreach_get(px)
            rgb = px.reshape(h, w, 4)[:, :, :3]
            lum = rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722
            info["lum_mean"] = round(float(lum.mean()), 4)
            info["lum_std"] = round(float(lum.std()), 4)
            info["lum_min"] = round(float(lum.min()), 4)
            info["lum_max"] = round(float(lum.max()), 4)
        finally:
            bpy.data.images.remove(img)
    except Exception as e:  # noqa: BLE001
        info["stats_error"] = repr(e)
    return info


# ---- 미리보기 렌더 ---------------------------------------------------------
def _look_at(obj, target) -> None:
    from mathutils import Vector
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def _setup_preview_set(height_m: float) -> None:
    """스튜디오 조명 3점 + 바닥 + 월드. (저장 뒤에만 호출 — blend 정본에는 들어가지 않는다)"""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("AnchorPreviewWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs[0].default_value = (0.55, 0.61, 0.69, 1.0)
        bg.inputs[1].default_value = 0.45

    # 바닥(그림자 받이)
    try:
        bpy.ops.mesh.primitive_plane_add(size=30.0, location=(0.0, 0.0, 0.0))
        floor = bpy.context.active_object
        floor.name = "PreviewFloor"
        mat = bpy.data.materials.new("PreviewFloorMat")
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = (0.60, 0.64, 0.69, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.9
        floor.data.materials.append(mat)
    except Exception as e:  # noqa: BLE001
        log("floor skipped: %r" % (e,))

    def add_area(name, loc, energy, size, target_z):
        data = bpy.data.lights.new(name, "AREA")
        data.energy = energy
        data.size = size
        ob = bpy.data.objects.new(name, data)
        scene.collection.objects.link(ob)
        ob.location = loc
        _look_at(ob, (0.0, 0.0, target_z))
        return ob

    # 키(정면 왼쪽 위) · 필(오른쪽) · 림(뒤)
    add_area("PreviewKey", (2.3, -3.2, height_m * 2.0), 380.0, 2.2, height_m * 0.62)
    add_area("PreviewFill", (-2.8, -2.6, height_m * 1.15), 110.0, 2.8, height_m * 0.55)
    add_area("PreviewRim", (-1.2, 3.0, height_m * 1.8), 260.0, 1.8, height_m * 0.70)


def _setup_camera():
    scene = bpy.context.scene
    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = 70.0
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = 36.0
    cam_data.clip_start = 0.05
    cam_data.clip_end = 100.0
    cam = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam


def _place_camera(cam, bbox: dict, angle_deg: float, margin: float = 1.06) -> float:
    """정면(0도)/반측면(angle_deg)에서 캐릭터 전체(A포즈 팔끝·구두까지)가 화면에 들어오게 카메라 거리 계산."""
    from mathutils import Vector
    scene = bpy.context.scene
    mn = Vector(bbox["min"])
    mx = Vector(bbox["max"])
    target = (mn + mx) * 0.5
    a = math.radians(angle_deg)
    v = Vector((math.sin(a), -math.cos(a), 0.0))   # target -> camera
    r = Vector((math.cos(a), math.sin(a), 0.0))    # camera right
    u = Vector((0.0, 0.0, 1.0))
    cam_data = cam.data
    tan_v = cam_data.sensor_height / (2.0 * cam_data.lens)
    aspect = float(scene.render.resolution_x) / float(scene.render.resolution_y)
    tan_h = tan_v * aspect
    need = 0.0
    for ix in (mn.x, mx.x):
        for iy in (mn.y, mx.y):
            for iz in (mn.z, mx.z):
                p = Vector((ix, iy, iz)) - target
                pv = p.dot(v)
                need = max(need,
                           pv + (abs(p.dot(r)) * margin) / tan_h,
                           pv + (abs(p.dot(u)) * margin) / tan_v)
    dist = max(need, 0.5) * 1.03
    cam.location = target + v * dist
    _look_at(cam, target)
    return dist


def _set_engine(engine: str, samples: int, shadows: bool = True) -> str:
    scene = bpy.context.scene
    if engine == "workbench":
        scene.render.engine = "BLENDER_WORKBENCH"
        sh = scene.display.shading
        try:
            sh.light = "STUDIO"
            sh.color_type = "TEXTURE"
            sh.show_shadows = True
            sh.show_cavity = True
            sh.background_type = "VIEWPORT"
            sh.background_color = (0.62, 0.66, 0.72)
        except Exception as e:  # noqa: BLE001
            log("workbench shading setup: %r" % (e,))
        return "BLENDER_WORKBENCH"
    scene.render.engine = "BLENDER_EEVEE"
    ee = scene.eevee
    for attr, val in (("taa_render_samples", samples), ("use_shadows", bool(shadows)),
                      ("use_raytracing", False)):
        if hasattr(ee, attr):
            try:
                setattr(ee, attr, val)
            except Exception:
                pass
    return "BLENDER_EEVEE"


def render_previews(out_dir: str, bbox: dict, width: int, height: int,
                    samples: int, engine_pref: str, skip: bool, shadows: bool = True) -> dict:
    """preview_front.png / preview_34.png 렌더. EEVEE 실패 시 Workbench 로 폴백."""
    result = {"requested_engine": engine_pref, "engine_used": None, "fallback": False,
              "files": {}, "errors": [], "seconds": 0.0}
    if skip:
        result["skipped"] = True
        return result
    scene = bpy.context.scene
    height_m = max(0.1, bbox["max"][2] - bbox["min"][2])
    t0 = time.time()
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.use_overwrite = True

    _setup_preview_set(height_m)
    cam = _setup_camera()
    shots = [("front", 0.0, "preview_front.png"), ("34", 32.0, "preview_34.png")]

    engines = ["eevee", "workbench"] if engine_pref == "auto" else [engine_pref]
    for eng in engines:
        used = None
        try:
            used = _set_engine(eng, samples, shadows=shadows)
            for _, angle, fname in shots:
                cam_dist = _place_camera(cam, bbox, angle)
                result.setdefault("camera", {})[fname] = {"angle_deg": angle, "dist_m": round(cam_dist, 3)}
                path = os.path.join(out_dir, fname)
                if os.path.exists(path):
                    os.remove(path)
                scene.render.filepath = path
                ts = time.time()
                bpy.ops.render.render(write_still=True)
                if not os.path.isfile(path) or os.path.getsize(path) < 1000:
                    raise RuntimeError("render produced no file: " + path)
                log("render %s (%s) %.1fs" % (fname, used, time.time() - ts))
            result["engine_used"] = used
            result["fallback"] = (engine_pref == "auto" and eng != "eevee")
            break
        except Exception as e:  # noqa: BLE001
            result["errors"].append("%s: %r" % (eng, e))
            log("render engine %s failed: %r" % (eng, e))
            traceback.print_exc(limit=2)
    result["seconds"] = round(time.time() - t0, 1)
    for _, _, fname in shots:
        path = os.path.join(out_dir, fname)
        if os.path.isfile(path):
            try:
                result["files"][fname] = png_info(path)
            except Exception as e:  # noqa: BLE001
                result["files"][fname] = {"error": repr(e)}
    return result


def main() -> int:
    args = parse_args()
    studio = os.path.abspath(args.studio)
    out_dir = os.path.abspath(args.out_dir or os.path.join(studio, "characters", args.character_id))
    os.makedirs(out_dir, exist_ok=True)

    started = time.time()
    res = {
        "schema_version": SCHEMA,
        "task": TASK_ID,
        "kind": "three3d_build_base",
        "character_id": args.character_id,
        "name": CHARACTER_NAME,
        "style": "경제·뉴스용 단정한 앵커 — 다크 정장·타이·구두, 옆가르마 단발, 동양인 남성 30~40대",
        "started_at": now_kst(),
        "studio": studio.replace("\\", "/"),
        "out_dir": out_dir.replace("\\", "/"),
        "ok": False,
        "errors": [],
        "warnings": [],
        "steps": {},
    }

    def die(step: str, msg: str) -> int:
        res["errors"].append("%s: %s" % (step, msg))
        res["ended_at"] = now_kst()
        res["seconds"] = round(time.time() - started, 1)
        res["summary"] = {"ok": False, "err": msg[:300]}
        try:
            with open(os.path.join(out_dir, "build_result.json"), "w", encoding="utf-8") as f:
                json.dump(res, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
        log("FAILED step=%s %s" % (step, msg))
        print("BUILD_RESULT " + json.dumps(res["summary"], ensure_ascii=True, separators=(",", ":")))
        return 1

    # ---- 0. 환경 확인 ------------------------------------------------------
    res["blender"] = {"version_string": str(bpy.app.version_string),
                      "version": [int(x) for x in bpy.app.version],
                      "build_hash": str(getattr(bpy.app, "build_hash", ""))}
    log("blender %s (build %s)" % (res["blender"]["version_string"], res["blender"]["build_hash"]))
    res["env"] = {"BLENDER_USER_CONFIG": os.environ.get("BLENDER_USER_CONFIG", ""),
                  "BLENDER_USER_EXTENSIONS": os.environ.get("BLENDER_USER_EXTENSIONS", ""),
                  "BLENDER_USER_SCRIPTS": os.environ.get("BLENDER_USER_SCRIPTS", "")}
    if not os.path.isdir(studio):
        return die("studio", "studio dir missing: " + studio)
    toolchain_path = os.path.join(studio, "toolchain.json")
    if os.path.isfile(toolchain_path):
        try:
            with open(toolchain_path, "r", encoding="utf-8") as f:
                tc = json.load(f)
            res["toolchain"] = {"file": toolchain_path.replace("\\", "/"),
                                "sha256": sha256_file(toolchain_path),
                                "blender": (tc.get("blender") or {}).get("version"),
                                "mpfb": (tc.get("mpfb") or {}).get("version")}
        except Exception as e:  # noqa: BLE001
            res["warnings"].append("toolchain.json read: %r" % (e,))

    # ---- 1. Rigify + MPFB 활성 --------------------------------------------
    try:
        addon_utils.enable("rigify", default_set=True)
        res["steps"]["rigify_enable"] = {"ok": True}
    except Exception as e:  # noqa: BLE001
        res["errors"].append("rigify enable: %r" % (e,))
        res["steps"]["rigify_enable"] = {"ok": False, "error": repr(e)}
    try:
        addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)
    except Exception:
        pass  # 이미 켜져 있으면 조용히 지나간다

    try:
        HumanService = mpfb_get("humanservice", "HumanService")
        RigService = mpfb_get("rigservice", "RigService")
        TargetService = mpfb_get("targetservice", "TargetService")
        ObjectService = mpfb_get("objectservice", "ObjectService")
        AssetService = mpfb_get("assetservice", "AssetService")
        ExportService = mpfb_get("exportservice", "ExportService")
        SystemService = mpfb_get("systemservice", "SystemService")
        module_name = mpfb_module_name("humanservice")
        res["mpfb"] = {"module": module_name, "check_for_rigify": bool(SystemService.check_for_rigify())}
        if not res["mpfb"]["check_for_rigify"]:
            return die("rigify", "SystemService.check_for_rigify() is False")
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("mpfb_import", repr(e))

    clear_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    # ---- 2. 사람 생성 ------------------------------------------------------
    basemesh = None
    try:
        t0 = time.time()
        macro = TargetService.get_default_macro_info_dict()
        macro.update({k: v for k, v in MACRO.items() if k != "race"})
        macro["race"] = dict(MACRO["race"])
        basemesh = HumanService.create_human(mask_helpers=True, detailed_helpers=True,
                                             extra_vertex_groups=True, feet_on_ground=True,
                                             scale=0.1, macro_detail_dict=macro)
        basemesh.name = "anchor_body"
        verts = len(basemesh.data.vertices)
        res["steps"]["create_human"] = {"ok": verts > 10000, "object": basemesh.name,
                                        "vertices": verts, "seconds": round(time.time() - t0, 2)}
        res["macro"] = macro
        log("create_human ok: %s verts=%d" % (basemesh.name, verts))
        if verts <= 10000:
            return die("create_human", "vertex count too low: %d" % verts)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("create_human", repr(e))

    # ---- 3. 메타리그 부착 (스킨·에셋보다 먼저 — add_mhclo_asset 이 Skeleton 을 찾는다) ----
    meta = None
    try:
        t0 = time.time()
        meta = HumanService.add_builtin_rig(basemesh, METARIG, import_weights=True)
        ok = meta is not None and len(meta.data.bones) > 50
        res["steps"]["metarig"] = {"ok": ok, "metarig": METARIG,
                                   "object": getattr(meta, "name", None),
                                   "bones": len(meta.data.bones) if meta else 0,
                                   "seconds": round(time.time() - t0, 2)}
        log("metarig %s -> %s bones=%s" % (METARIG, getattr(meta, "name", None),
                                            res["steps"]["metarig"]["bones"]))
        if not ok:
            return die("metarig", "metarig not attached")
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("metarig", repr(e))

    # ---- 4. 피부 -----------------------------------------------------------
    try:
        t0 = time.time()
        skin_path = resolve_asset(AssetService, SKIN_FRAGMENT, "skins")
        HumanService.set_character_skin(skin_path, basemesh, bodyproxy=None,
                                        skin_type=SKIN_TYPE, material_instances=True)
        res["steps"]["skin"] = {"ok": True, "fragment": SKIN_FRAGMENT, "path": skin_path,
                                "skin_type": SKIN_TYPE, "seconds": round(time.time() - t0, 2)}
        log("skin ok: %s" % os.path.basename(skin_path))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("skin", repr(e))

    # ---- 5. 눈·눈썹·속눈썹·치아·머리 ---------------------------------------
    res["assets"] = {"skin": SKIN_FRAGMENT, "bodyparts": {}, "clothes": []}
    for asset_type, fragment, note in BODYPARTS:
        try:
            t0 = time.time()
            path = resolve_asset(AssetService, fragment, asset_type)
            obj = HumanService.add_mhclo_asset(path, basemesh, asset_type=asset_type,
                                               subdiv_levels=SUBDIV_LEVELS,
                                               material_type=MATERIAL_TYPE)
            res["assets"]["bodyparts"][asset_type] = {"fragment": fragment, "path": path,
                                                      "object": getattr(obj, "name", None), "note": note}
            res["steps"]["asset_" + asset_type] = {"ok": obj is not None,
                                                    "seconds": round(time.time() - t0, 2)}
            log("asset %s ok: %s -> %s" % (asset_type, os.path.basename(fragment),
                                           getattr(obj, "name", None)))
            if obj is None:
                return die("asset_" + asset_type, "asset not attached: " + fragment)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc(limit=3)
            return die("asset_" + asset_type, repr(e))

    # ---- 6. 의상(정장) ------------------------------------------------------
    for i, (fragment, note) in enumerate(CLOTHES):
        try:
            t0 = time.time()
            path = resolve_asset(AssetService, fragment, "clothes")
            obj = HumanService.add_mhclo_asset(path, basemesh, asset_type="Clothes",
                                               subdiv_levels=SUBDIV_LEVELS,
                                               material_type=MATERIAL_TYPE)
            res["assets"]["clothes"].append({"fragment": fragment, "path": path,
                                             "object": getattr(obj, "name", None), "note": note})
            res["steps"]["clothes_%d" % i] = {"ok": obj is not None, "seconds": round(time.time() - t0, 2)}
            log("clothes %s -> %s" % (os.path.basename(fragment), getattr(obj, "name", None)))
            if obj is None:
                return die("clothes_%d" % i, "clothes not attached: " + fragment)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc(limit=3)
            return die("clothes_%d" % i, repr(e))

    # ---- 7. Rigify 풀 리그 생성 (메타리그는 hide 로 보존) --------------------
    rig = None
    try:
        t0 = time.time()
        bpy.ops.object.select_all(action="DESELECT")
        meta.select_set(True)
        bpy.context.view_layer.objects.active = meta
        rig = RigService.generate_rigify_rig(meta, name=RIG_OBJECT_NAME, meta_rig_action="hide")
        if rig is None:
            return die("rigify_generate", "generate_rigify_rig returned None")
        nb = len(rig.data.bones)
        deform = sum(1 for b in rig.data.bones if b.use_deform)
        rig_id = ""
        try:
            rig_id = str(RigService.identify_rig(rig))
        except Exception:
            pass
        rig.name = RIG_OBJECT_NAME
        res["steps"]["rigify_generate"] = {"ok": True, "object": rig.name, "bones": nb,
                                           "deform_bones": deform, "identify_rig": rig_id,
                                           "baseline_bones": RIGIFY_BONES_BASELINE,
                                           "baseline_match": nb == RIGIFY_BONES_BASELINE,
                                           "seconds": round(time.time() - t0, 2)}
        res["rig"] = {"type": "rigify", "metarig": METARIG, "metarig_object": meta.name,
                      "metarig_hidden": bool(meta.hide_viewport and meta.hide_render),
                      "object": rig.name, "bone_count": nb, "deform_bones": deform,
                      "identify_rig": rig_id, "unit": "meter",
                      "bone_names_sha256": hashlib.sha256(
                          "\n".join(sorted(b.name for b in rig.data.bones)).encode("utf-8")).hexdigest()}
        log("rigify rig ok: bones=%d deform=%d (%s)" % (nb, deform, rig_id))
        if not (nb == RIGIFY_BONES_BASELINE):
            res["warnings"].append("RIGIFY_BONES_DIFF:%d!=%d" % (nb, RIGIFY_BONES_BASELINE))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("rigify_generate", repr(e))

    # ---- 8. 접지 재보정 + 치수 ---------------------------------------------
    try:
        moved = move_feet_to_ground(basemesh, ObjectService)
        bb = character_bounds(rig)
        zmin = bb["min"][2]
        ground_fix = 0.0
        if abs(zmin) > 0.005:
            root = ObjectService.find_object_of_type_amongst_nearest_relatives(basemesh, "Skeleton") or basemesh
            root.location.z -= zmin
            ground_fix = -zmin
            bpy.context.view_layer.update()
            bb = character_bounds(rig)
            zmin = bb["min"][2]
        height_m = bb["max"][2] - zmin
        res["height_m"] = round(height_m, 4)
        res["ground_z_after"] = round(zmin, 5)
        res["ground_shift"] = moved
        res["ground_fix"] = round(ground_fix, 5)
        res["bbox"] = {"min": [round(v, 4) for v in bb["min"]],
                       "max": [round(v, 4) for v in bb["max"]]}
        log("height=%.3fm ground_z=%.4f fix=%.4f" % (height_m, zmin, ground_fix))
        if not (1.35 <= height_m <= 2.05):
            res["warnings"].append("HEIGHT_OUT_OF_RANGE:%.3f" % height_m)
    except Exception as e:  # noqa: BLE001
        res["warnings"].append("height measure: %r" % (e,))
        height_m = 1.75
        bb = {"min": [-0.8, -0.3, 0.0], "max": [0.8, 0.3, height_m]}

    # ---- 9. 메시 통계 -------------------------------------------------------
    try:
        bpy.context.view_layer.update()
        # 캐릭터 메시 = 리그 자식 중 WGT- 위젯(custom shape) 제외한 것 (export 사본은 이미 제거됨)
        char_meshes = [ob for ob in rig.children_recursive
                       if ob.type == "MESH" and not ob.name.startswith("WGT-")]
        objs = [mesh_stats(ob) for ob in char_meshes]
        res["mesh"] = {
            "objects": [o["name"] for o in objs],
            "count": len(objs),
            "total_vertices": sum(o["vertices"] for o in objs),
            "total_triangles": sum(o["triangles"] for o in objs),
            "materials": len([m for m in bpy.data.materials if m.users > 0]),
            "details": objs,
        }
    except Exception as e:  # noqa: BLE001
        res["warnings"].append("mesh stats: %r" % (e,))

    # ---- 10. character_definition.json (MPFB serialize — 레시피) ------------
    def_path = os.path.join(out_dir, "character_definition.json")
    try:
        HumanService.serialize_to_json_file(basemesh, def_path)
        with open(def_path, "r", encoding="utf-8") as f:
            defn = json.load(f)
        res["steps"]["definition"] = {"ok": True, "path": def_path.replace("\\", "/"),
                                      "bytes": os.path.getsize(def_path), "keys": sorted(defn.keys()),
                                      "rig": defn.get("rig")}
        log("definition ok: %d bytes" % os.path.getsize(def_path))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        res["steps"]["definition"] = {"ok": False, "error": repr(e)}
        res["errors"].append("definition: %r" % (e,))

    # ---- 11. base_character.blend 저장 (정본 — 카메라·조명 넣기 전에 저장) ----
    blend_path = os.path.join(out_dir, "base_character.blend")
    try:
        bpy.ops.object.select_all(action="DESELECT")
        rig.select_set(True)
        bpy.context.view_layer.objects.active = rig
        if os.path.exists(blend_path):
            os.remove(blend_path)
        bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=False)
        res["steps"]["blend"] = {"ok": os.path.isfile(blend_path),
                                 "path": blend_path.replace("\\", "/"),
                                 "bytes": os.path.getsize(blend_path) if os.path.isfile(blend_path) else 0}
        log("blend saved: %d bytes" % (res["steps"]["blend"].get("bytes") or 0))
        if not res["steps"]["blend"]["ok"]:
            return die("blend", "blend file missing after save")
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("blend", repr(e))

    # ---- 12. GLB 내보내기 (헬퍼 제거 export 사본 → 내보내고 사본 삭제) ------
    glb_path = os.path.join(out_dir, "%s.glb" % args.character_id)
    export_objs = []
    try:
        t0 = time.time()
        export_root = ExportService.create_character_copy(rig, name_suffix="_export")
        export_mesh = ObjectService.find_object_of_type_amongst_nearest_relatives(export_root)
        if export_mesh is None:
            return die("glb_export", "export copy basemesh not found")
        ExportService.bake_modifiers_remove_helpers(export_mesh, bake_masks=True, remove_helpers=True)
        export_objs.append(export_root)
        export_objs.extend(export_root.children_recursive)
        bpy.ops.object.select_all(action="DESELECT")
        for ob in export_objs:
            ob.hide_viewport = False
            ob.hide_set(False)
            ob.select_set(True)
        bpy.context.view_layer.objects.active = export_root
        if os.path.exists(glb_path):
            os.remove(glb_path)
        bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", use_selection=True,
                                  export_yup=True, export_apply=False, export_skins=True,
                                  export_animations=False)
        gi = glb_info(glb_path)
        res["steps"]["glb_export"] = {"ok": gi["bytes"] > 500 * 1024, "path": glb_path.replace("\\", "/"),
                                      "seconds": round(time.time() - t0, 2), **gi}
        log("glb ok: %d bytes skins=%d joints=%d meshes=%d materials=%d" % (
            gi["bytes"], gi["skins"], gi["joints"], gi["meshes"], gi["materials"]))
        if not res["steps"]["glb_export"]["ok"]:
            res["errors"].append("glb too small: %d" % gi["bytes"])
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        return die("glb_export", repr(e))
    finally:
        # export 사본은 원본(저장된 .blend)에 영향을 주지 않도록 즉시 제거
        for ob in list(export_objs):
            try:
                bpy.data.objects.remove(ob, do_unlink=True)
            except Exception:
                pass

    # ---- 13. 미리보기 렌더 (EEVEE 우선, 실패 시 Workbench 폴백) -------------
    try:
        r = render_previews(out_dir, bb, args.width, args.height, args.samples,
                            args.engine, args.skip_render, shadows=not args.no_shadows)
        res["render"] = r
        if not args.skip_render and not r.get("engine_used"):
            res["errors"].append("preview render failed: " + "; ".join(r.get("errors", [])))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc(limit=3)
        res["render"] = {"error": repr(e)}
        res["errors"].append("render: %r" % (e,))

    # ---- 14. 파일 목록·해시 -------------------------------------------------
    files = {}
    for key, fname in (("blend", "base_character.blend"),
                       ("definition", "character_definition.json"),
                       ("glb", "%s.glb" % args.character_id),
                       ("preview_front", "preview_front.png"),
                       ("preview_34", "preview_34.png")):
        p = os.path.join(out_dir, fname)
        if os.path.isfile(p):
            files[key] = {"file": fname, "path": p.replace("\\", "/"),
                          "bytes": os.path.getsize(p), "sha256": sha256_file(p)}
    res["files"] = files

    # ---- 15. 최종 요약 -----------------------------------------------------
    need = ["blend", "definition", "glb"]
    if not args.skip_render:
        need += ["preview_front", "preview_34"]
    missing = [k for k in need if k not in files]
    if missing and not res["errors"]:
        res["errors"].append("missing outputs: " + ",".join(missing))
    res["ok"] = (len(res["errors"]) == 0) and not missing
    res["ended_at"] = now_kst()
    res["seconds"] = round(time.time() - started, 1)
    res["summary"] = {
        "ok": res["ok"],
        "character_id": args.character_id,
        "blender": res["blender"]["version_string"],
        "mpfb": (res.get("toolchain") or {}).get("mpfb"),
        "rig_bones": (res.get("rig") or {}).get("bone_count"),
        "deform_bones": (res.get("rig") or {}).get("deform_bones"),
        "height_m": res.get("height_m"),
        "vertices": (res.get("mesh") or {}).get("total_vertices"),
        "triangles": (res.get("mesh") or {}).get("total_triangles"),
        "glb_bytes": (files.get("glb") or {}).get("bytes"),
        "glb_joints": (res.get("steps", {}).get("glb_export") or {}).get("joints"),
        "render_engine": (res.get("render") or {}).get("engine_used"),
        "preview_front": (res.get("render", {}).get("files", {}).get("preview_front.png") or {}).get("width"),
        "seconds": res["seconds"],
    }
    with open(os.path.join(out_dir, "build_result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    log("DONE ok=%s in %.1fs" % (res["ok"], res["seconds"]))
    print("BUILD_RESULT " + json.dumps(res["summary"], ensure_ascii=True, separators=(",", ":")))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    try:
        rc = main()
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        rc = 1
    sys.exit(rc)
