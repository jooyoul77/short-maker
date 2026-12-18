"""426: 3D 스튜디오 D3 - 경제 미니어처 디오라마 1컷(금리 인상 -> 가계·기업 부담) 실측 렌더.

`blender -b --python scripts/three3d_diorama_rate.py --python-exit-code 3 -- ...` 로만 실행한다.
(Blender 안에서 도는 스크립트: 일반 파이썬으로 실행하면 bpy import 에서 실패한다.)

한 컷의 계약 (docs: downloads/3d_video_use_debate.md 7장 실행안 ②)
  1080x1920 / 30fps / 150프레임(5.0초) / RGBA PNG(straight alpha, sRGB) / 투명 배경
  3/4 아이소메트릭 카메라(35~50mm)가 150프레임 동안 5~10도 부드럽게 회전
  미니멀·스타일라이즈드 로우폴리 오브제 9개(사람 없음 - MakeHuman 금지)
  저장: <out-dir>/scene.blend, <out-dir>/frames/frame_0001.png ..., <out-dir>/manifest.json

모드
  build (기본)  장면을 절차적으로 만들고 scene.blend 로 저장한 뒤 렌더.
  reuse         이미 있는 scene.blend 를 열어(--blend) 카메라만 프리셋에 맞춰 바꿔 렌더.
                합격 기준 ⑤(같은 scene.blend 로 2차 각도 렌더)를 이 모드로 검증한다.

인자(`--` 뒤, 모두 선택)
  --mode build|reuse        기본 build
  --studio <dir>            기본 D:/tools/3d-studio
  --out-dir <dir>           기본 <studio>/assets/3d/diorama_rate
  --blend <file>            reuse 모드에서 열 scene.blend (기본 <out-dir>/scene.blend)
  --preset A|B              카메라 프리셋. A=정면 3/4(기본), B=반대편 각도
  --subdir frames|frames_cut2   프레임 폴더 이름 (기본 build=frames, reuse=frames_cut2)
  --manifest-name manifest.json|manifest_cut2.json
  --width 1080 --height 1920 --fps 30 --frames 150
  --start-frame 1
  --frame-list 1,75,150     지정 프레임만 렌더(저해상 스모크용). 프레임 번호는 그대로 유지.
  --res-pct 100             해상도 퍼센트(스모크용)
  --samples 32              EEVEE taa_render_samples
  --engine auto|eevee|workbench   기본 auto (EEVEE 시도, 실패하면 Workbench)
  --orbit-deg 7.0           카메라 회전 폭(5~10 권장)
  --view-transform Standard|AgX   기본 Standard (sRGB 로 바로 인코딩)
  --time-budget 1800        렌더 상한(초). 넘으면 계속 렌더하되 manifest 에 over_budget 기록
  --resume                  이미 있는 프레임은 건너뛴다
  --skip-render             장면·manifest 만 쓰고 렌더 생략
  --no-shadows              그림자 끔(리눅스 소프트웨어 GL 메모리 한계 우회)
  --no-save-blend           scene.blend 저장 생략
종료코드: 0 성공, 1 실패(사유는 manifest.json / 로그), 예외는 Blender `--python-exit-code 3`.
콘솔 출력은 cp949 안전을 위해 ASCII 만 찍는다(JSON 파일은 UTF-8).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone

import bpy
import mathutils
from bpy_extras.object_utils import world_to_camera_view

KST = timezone(timedelta(hours=9))
SCHEMA = "three3d_diorama_rate_v1"
TASK_ID = "426"
CUT_ID = "diorama_rate"
WIN_STUDIO = "D:/tools/3d-studio"

# 인물 없음 - 사람 얼굴 대신 사물만. 색은 채널 팔레트(bg #070b14 / accent #f6cf55 / alert #e0261c)
PALETTE = {
    "bg": (0.027, 0.043, 0.078),
    "accent": (0.965, 0.812, 0.333),   # 금색
    "alert": (0.878, 0.149, 0.110),    # 경고 빨강
    "island_top": (0.655, 0.620, 0.569),
    "island_side": (0.706, 0.647, 0.565),
    "island_soil": (0.365, 0.306, 0.243),
    "bank": (0.176, 0.224, 0.298),
    "bank_light": (0.278, 0.345, 0.435),
    "wall": (0.925, 0.867, 0.749),
    "roof": (0.545, 0.208, 0.153),
    "glass": (0.360, 0.427, 0.518),
    "factory": (0.353, 0.408, 0.482),
    "factory_light": (0.549, 0.612, 0.686),
    "charcoal": (0.157, 0.173, 0.204),
    "road": (0.404, 0.384, 0.353),
    "smoke": (0.780, 0.812, 0.847),
}

# StoryGenNews 9:16 레이아웃(scripts/news_bridge_to_html.py LAYOUTS["9:16"]) 중
# 자막·진행바가 실제로 사는 띠. 이 띠 안에 3D 알파 픽셀이 하나도 없어야 한다(합격 기준 ④).
# 진행바 top 0..8 / kicker 176..232 / headline 246..496 / chiron 1660..1750 / ticker 1790..1850
SAFE_BANDS_9X16 = {
    "progress_bar": [0, 0, 1080, 8],
    "kicker": [64, 176, 640, 56],
    "headline": [64, 246, 952, 250],
    "chiron": [0, 1660, 1080, 90],
    "ticker": [0, 1790, 1080, 60],
}
# 3D 피사체가 앉아도 되는 구역 — 기준 해상도 1080x1920 픽셀(렌더 해상도와 무관한 설계 좌표).
REF_W, REF_H = 1080, 1920
SUBJECT_WINDOW_PX = {"x0": 48, "x1": 1032, "y0": 520, "y1": 1620}

PRESETS = {
    "A": {"azimuth": 32.0, "elevation": 30.0, "focal": 42.0, "orbit": 7.0, "target_z": 0.55},
    "B": {"azimuth": 108.0, "elevation": 25.0, "focal": 48.0, "orbit": 6.0, "target_z": 0.55},
}

LOG_LINES: list[str] = []


def log(msg: str) -> None:
    line = "[%s] %s" % (datetime.now(KST).strftime("%H:%M:%S"), msg)
    LOG_LINES.append(line)
    print(line, flush=True)


def set_attr(obj, name, value) -> bool:
    """Blender 버전마다 이름이 다른 프로퍼티를 안전하게 세팅."""
    try:
        if hasattr(obj, name):
            setattr(obj, name, value)
            return True
    except Exception as exc:  # noqa: BLE001
        log("ATTR_SKIP %s.%s (%s)" % (type(obj).__name__, name, exc))
    return False


def sha256_file(path: str) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fp:
            for chunk in iter(lambda: fp.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:  # noqa: BLE001
        return None


# --------------------------------------------------------------------------- 장면
def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 150
    # 색: Blender 안에서 sRGB 까지 끝내고 PNG 로 넘긴다(합성 단계에서 색 변환 없음)
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0
    scene.view_settings.gamma = 1.0
    scene.display_settings.display_device = "sRGB"
    # 투명 배경(RGBA straight alpha)
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    scene.render.image_settings.color_management = "FOLLOW_SCENE"
    scene.render.use_file_extension = True
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False


def make_material(name: str, rgb, roughness: float = 0.5, metallic: float = 0.0,
                  emission: float = 0.0):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission > 0:
            for key in ("Emission Color", "Emission"):
                if key in bsdf.inputs:
                    bsdf.inputs[key].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
                    break
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def assign(obj, mat) -> None:
    obj.data.materials.clear()
    obj.data.materials.append(mat)


def bevel(obj, width: float = 0.02, segments: int = 2) -> None:
    mod = obj.modifiers.new("bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(50.0)


def smooth_by_angle(obj, angle_deg: float = 32.0) -> None:
    """3.x~5.x 공통: 가능한 방법을 차례로 시도, 실패하면 flat 유지(로우폴리 톤)."""
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg))
    except Exception:  # noqa: BLE001
        try:
            bpy.ops.object.shade_auto_smooth(angle=math.radians(angle_deg))
        except Exception:  # noqa: BLE001
            try:
                bpy.ops.object.shade_smooth()
            except Exception:  # noqa: BLE001
                pass


def activate(obj) -> None:
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def box(name: str, size, loc, mat, rot_z: float = 0.0, bevel_w: float = 0.02):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = (size[0], size[1], size[2])
    obj.rotation_euler = (0.0, 0.0, math.radians(rot_z))
    activate(obj)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(obj, mat)
    if bevel_w > 0:
        bevel(obj, bevel_w)
    return obj


def cylinder(name: str, radius: float, depth: float, loc, mat, verts: int = 32,
             rot=(0.0, 0.0, 0.0), bevel_w: float = 0.0, smooth: bool = True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=radius, depth=depth, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (math.radians(rot[0]), math.radians(rot[1]), math.radians(rot[2]))
    assign(obj, mat)
    if bevel_w > 0:
        bevel(obj, bevel_w, 2)
    if smooth:
        activate(obj)
        smooth_by_angle(obj, 34.0)
    return obj


def cone(name: str, r1: float, r2: float, depth: float, loc, mat, verts: int = 4,
         rot=(0.0, 0.0, 0.0), smooth: bool = False):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = (math.radians(rot[0]), math.radians(rot[1]), math.radians(rot[2]))
    assign(obj, mat)
    if smooth:
        activate(obj)
        smooth_by_angle(obj, 34.0)
    return obj


def uv_sphere(name: str, radius: float, loc, mat, scale=(1.0, 1.0, 1.0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=radius, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    activate(obj)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(obj, mat)
    smooth_by_angle(obj, 40.0)
    return obj


def join(name: str, objs, mat_keep: bool = True):
    objs = [o for o in objs if o is not None]
    activate(objs[0])
    for o in objs[1:]:
        o.select_set(True)
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = name
    return obj


def _align_z(obj, direction: mathutils.Vector) -> None:
    """+Z 축을 direction 으로 돌린다(원기둥·원뿔을 화살표 방향에 맞출 때)."""
    d = mathutils.Vector(direction).normalized()
    obj.rotation_euler = d.to_track_quat("Z", "Y").to_euler()


def arrow(name: str, base, direction, length: float, shaft_r: float, head_r: float,
          head_len: float, mat, mat_head=None):
    """base 에서 direction 으로 솟는 3D 화살표(원기둥 + 원뿔)."""
    d = mathutils.Vector(direction).normalized()
    shaft_len = max(0.02, length - head_len)
    shaft_center = mathutils.Vector(base) + d * (shaft_len / 2.0)
    head_center = mathutils.Vector(base) + d * (shaft_len + head_len / 2.0)
    shaft = cylinder(name + "_shaft", shaft_r, shaft_len, shaft_center[:], mat, verts=20)
    _align_z(shaft, d)
    head = cone(name + "_head", head_r, 0.0, head_len, head_center[:], mat_head or mat, verts=18)
    _align_z(head, d)
    smooth_by_angle(head, 40.0)
    activate(shaft)
    head.select_set(True)
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = name
    return obj


def path_segment(name: str, p0, p1, width: float, thickness: float, mat):
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    rot = math.degrees(math.atan2(-dx, dy))
    cx, cy = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
    z = p0[2] if len(p0) > 2 else thickness / 2.0
    return box(name, (width, length, thickness), (cx, cy, z), mat, rot_z=rot, bevel_w=0.01)


# ------------------------------------------------------------------- 오브제 9개
def build_diorama():
    """금리 인상 -> 가계·기업 부담. 사람은 쓰지 않는다(얼굴 3D 금지 합의)."""
    m = {
        "island_top": make_material("m_island_top", PALETTE["island_top"], 0.62),
        "island_side": make_material("m_island_side", PALETTE["island_side"], 0.66),
        "island_soil": make_material("m_island_soil", PALETTE["island_soil"], 0.78),
        "bank": make_material("m_bank", PALETTE["bank"], 0.42),
        "bank_light": make_material("m_bank_light", PALETTE["bank_light"], 0.48),
        "accent": make_material("m_accent", PALETTE["accent"], 0.26, metallic=0.85),
        "alert": make_material("m_alert", PALETTE["alert"], 0.34),
        "wall": make_material("m_wall", PALETTE["wall"], 0.55),
        "roof": make_material("m_roof", PALETTE["roof"], 0.45),
        "glass": make_material("m_glass", PALETTE["glass"], 0.18),
        "factory": make_material("m_factory", PALETTE["factory"], 0.5),
        "factory_light": make_material("m_factory_light", PALETTE["factory_light"], 0.5),
        "charcoal": make_material("m_charcoal", PALETTE["charcoal"], 0.55),
        "road": make_material("m_road", PALETTE["road"], 0.75),
        "smoke": make_material("m_smoke", PALETTE["smoke"], 0.85),
    }
    objs = {}

    # 1) 섬 바닥 - 크림색 상판 + 흙 단면(미니어처 받침)
    top = box("island", (4.6, 3.8, 0.16), (0.0, 0.0, -0.08), m["island_top"], bevel_w=0.10)
    soil = box("island_soil", (4.42, 3.62, 0.62), (0.0, 0.0, -0.47), m["island_soil"], bevel_w=0.10)
    objs["island"] = join("island", [top, soil])

    # 2) 중앙은행 - 계단식 페데스탈 + 원기둥 + 금테 3줄 (금리 기둥), 화면 왼쪽 뒤
    base_hi = box("bank_base_hi", (1.20, 1.20, 0.14), (-1.62, 1.30, 0.07), m["bank"], bevel_w=0.03)
    base_lo = box("bank_base_lo", (0.98, 0.98, 0.20), (-1.62, 1.30, 0.24), m["bank_light"], bevel_w=0.03)
    column = cylinder("bank_column", 0.31, 1.44, (-1.62, 1.30, 1.06), m["bank"], verts=32)
    ring_a = cylinder("bank_ring_a", 0.345, 0.055, (-1.62, 1.30, 1.50), m["accent"], verts=32)
    ring_b = cylinder("bank_ring_b", 0.345, 0.055, (-1.62, 1.30, 1.22), m["accent"], verts=32)
    ring_c = cylinder("bank_ring_c", 0.345, 0.055, (-1.62, 1.30, 0.94), m["accent"], verts=32)
    cap = cylinder("bank_cap", 0.37, 0.09, (-1.62, 1.30, 1.80), m["bank_light"], verts=32)
    objs["bank"] = join("bank", [base_hi, base_lo, column, ring_a, ring_b, ring_c, cap])

    # 3) 금리 상승 - 3단 계단(금) + 계단 끝에서 솟는 금색 화살표, 화면 가운데
    bar1 = box("rate_bar1", (0.30, 0.30, 0.42), (-0.86, 0.62, 0.21), m["accent"], bevel_w=0.02)
    bar2 = box("rate_bar2", (0.30, 0.30, 0.80), (-0.48, 0.62, 0.40), m["accent"], bevel_w=0.02)
    bar3 = box("rate_bar3", (0.30, 0.30, 1.18), (-0.10, 0.62, 0.59), m["accent"], bevel_w=0.02)
    up = arrow("rate_arrow", (0.10, 0.58, 1.18), (0.50, 0.0, 0.87), 0.90, 0.080, 0.17, 0.30,
               m["accent"])
    objs["rate_stack"] = join("rate_stack", [bar1, bar2, bar3, up])

    # 4) 가계 - 집(벽 + 박공지붕 + 창/문), 화면 오른쪽 앞
    walls = box("house", (1.02, 0.94, 0.62), (1.46, -0.98, 0.31), m["wall"], bevel_w=0.02)
    roof = cone("house_roof", 0.66, 0.0, 0.40, (1.46, -0.98, 0.82), m["roof"], verts=4,
                rot=(0.0, 0.0, 45.0))
    roof.scale = (1.04, 0.92, 1.0)
    activate(roof)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    door = box("house_door", (0.22, 0.06, 0.34), (1.46, -1.46, 0.17), m["glass"], bevel_w=0.01)
    win_a = box("house_win_a", (0.20, 0.05, 0.20), (1.18, -1.46, 0.40), m["glass"], bevel_w=0.008)
    win_b = box("house_win_b", (0.20, 0.05, 0.20), (1.74, -1.46, 0.40), m["glass"], bevel_w=0.008)
    objs["house"] = join("house", [walls, roof, door, win_a, win_b])

    # 5) 가계 부담 - 집 위에서 아래로 내리누르는 빨간 화살표
    down = arrow("house_arrow", (1.46, -0.98, 1.44), (0.0, 0.0, -1.0), 0.42, 0.070, 0.21, 0.26,
                 m["alert"])
    objs["house_arrow"] = down

    # 6) 기업 - 공장(지붕 + 굴뚝 2 + 연기 3), 화면 오른쪽 뒤
    body = box("factory", (1.30, 0.78, 0.60), (1.26, 1.44, 0.30), m["factory"], rot_z=-18.0,
               bevel_w=0.02)
    roof_f = box("factory_roof", (1.38, 0.86, 0.10), (1.26, 1.44, 0.66), m["factory"],
                 rot_z=-18.0, bevel_w=0.02)
    chim_a = cylinder("factory_chim_a", 0.085, 0.46, (1.06, 1.62, 0.89), m["factory_light"], verts=20)
    chim_b = cylinder("factory_chim_b", 0.075, 0.36, (1.44, 1.56, 0.84), m["factory_light"], verts=20)
    p1 = uv_sphere("smoke_a", 0.075, (1.06, 1.62, 1.16), m["smoke"])
    p2 = uv_sphere("smoke_b", 0.058, (1.00, 1.66, 1.28), m["smoke"])
    objs["factory"] = join("factory", [body, roof_f, chim_a, chim_b, p1, p2])

    # 7) 기업 부담 - 공장 지붕을 누르는 무게추
    weight = box("factory_weight", (0.60, 0.60, 0.44), (1.26, 1.44, 0.92), m["charcoal"],
                 rot_z=12.0, bevel_w=0.03)
    strap = box("factory_weight_strap", (0.64, 0.11, 0.12), (1.26, 1.44, 0.92), m["accent"],
                rot_z=12.0, bevel_w=0.01)
    objs["factory_weight"] = join("factory_weight", [weight, strap])

    # 8) 동전 - 금리 부담의 값(3장), 화면 왼쪽 앞
    c1 = cylinder("coin1", 0.21, 0.055, (-1.72, -0.44, 0.03), m["accent"], verts=28)
    c2 = cylinder("coin2", 0.21, 0.055, (-1.44, -0.74, 0.09), m["accent"], verts=28, rot=(0.0, 0.0, 16.0))
    c3 = cylinder("coin3", 0.21, 0.055, (-1.84, -0.92, 0.15), m["accent"], verts=28, rot=(0.0, 0.0, -9.0))
    objs["coins"] = join("coins", [c1, c2, c3])

    # 9) 길 - 은행에서 집으로(공간 관계를 읽히게 하는 최소 요소)
    road = path_segment("road", (-1.40, -0.30, 0.018), (0.72, -1.18, 0.018), 0.24, 0.035,
                        m["road"])
    objs["road"] = road

    return objs


def build_lights():
    scene = bpy.context.scene
    world = bpy.data.worlds.new("diorama_world")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (PALETTE["bg"][0], PALETTE["bg"][1], PALETTE["bg"][2], 1.0)
        bg.inputs["Strength"].default_value = 0.45
    scene.world = world

    specs = [
        # 이름, 위치, 크기, 출력, 색온도 느낌
        ("key", (-4.3, -4.8, 6.4), 6.5, 700.0, (1.0, 0.97, 0.92)),
        ("fill", (5.2, -2.9, 3.2), 7.5, 300.0, (0.93, 0.96, 1.0)),
        ("rim", (0.8, 5.4, 4.9), 5.0, 620.0, (1.0, 0.98, 0.95)),
    ]
    lights = []
    for name, loc, size, energy, color in specs:
        data = bpy.data.lights.new("light_%s" % name, type="AREA")
        data.energy = energy
        data.size = size
        data.color = color
        set_attr(data, "use_shadow", True)
        set_attr(data, "shadow_soft_size", size * 0.5)
        obj = bpy.data.objects.new("light_%s" % name, data)
        scene.collection.objects.link(obj)
        obj.location = loc
        look_at(obj, mathutils.Vector((0.0, 0.0, 0.7)))
        lights.append(obj)
    return lights


def look_at(obj, point: mathutils.Vector) -> None:
    direction = point - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# ------------------------------------------------------------------------ 카메라
def make_camera_rig(preset: dict):
    scene = bpy.context.scene
    rig = bpy.data.objects.new("CamRig", None)
    rig.empty_display_type = "PLAIN_AXES"
    rig.empty_display_size = 0.4
    scene.collection.objects.link(rig)
    rig.location = (0.0, 0.0, 0.0)

    cam_data = bpy.data.cameras.new("diorama_cam")
    cam_data.lens = preset["focal"]
    cam_data.sensor_width = 36.0
    cam_data.sensor_fit = "AUTO"
    cam_data.clip_start = 0.1
    cam_data.clip_end = 200.0
    cam = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam)
    cam.parent = rig
    scene.camera = cam
    return rig, cam


def camera_at(rig, cam, preset: dict, azimuth_deg: float, distance: float, target_z: float):
    el = math.radians(preset["elevation"])
    az = math.radians(azimuth_deg)
    rel = mathutils.Vector((
        distance * math.cos(el) * math.sin(az),
        -distance * math.cos(el) * math.cos(az),
        target_z + distance * math.sin(el),
    ))
    cam.location = rel
    look_at_local(cam, mathutils.Vector((0.0, 0.0, target_z)))


def look_at_local(cam, point_world_in_rig_space: mathutils.Vector) -> None:
    direction = point_world_in_rig_space - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def projected_bounds(objs, cam, frames) -> tuple[float, float, float, float]:
    """주어진 프레임들에서 오브제 bbox 8개 꼭짓점의 화면 투영 합집합(정규화, 좌하 원점)."""
    scene = bpy.context.scene
    x0, y0, x1, y1 = 1e9, 1e9, -1e9, -1e9
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        for ob in objs:
            for corner in ob.bound_box:
                world = ob.matrix_world @ mathutils.Vector(corner)
                co = world_to_camera_view(scene, cam, world)
                if co.z <= 0:
                    continue
                x0 = min(x0, co.x)
                x1 = max(x1, co.x)
                y0 = min(y0, co.y)
                y1 = max(y1, co.y)
    return x0, y0, x1, y1


def fit_camera(objs, rig, cam, preset: dict, frames, width: int, height: int) -> dict:
    """3D 피사체가 자막 띠를 비켜 둔 창(SUBJECT_WINDOW_PX) 안에 들어오도록 거리·구도를 맞춘다.

    - 거리 = 크기, 카메라 렌즈 시프트(shift_x/shift_y) = 화면 내 위치.
    - rig 는 섬 중심에 둔다(회전축 = 디오라마 중심이라 궤도 회전이 흔들리지 않는다).
    """
    scene = bpy.context.scene
    rect = {
        "x0": SUBJECT_WINDOW_PX["x0"] / REF_W,
        "x1": SUBJECT_WINDOW_PX["x1"] / REF_W,
        "y0": 1.0 - SUBJECT_WINDOW_PX["y1"] / REF_H,
        "y1": 1.0 - SUBJECT_WINDOW_PX["y0"] / REF_H,
    }
    rect_w = rect["x1"] - rect["x0"]
    rect_h = rect["y1"] - rect["y0"]
    rect_cx = (rect["x0"] + rect["x1"]) / 2.0
    rect_cy = (rect["y0"] + rect["y1"]) / 2.0

    distance = 7.2
    target_z = preset["target_z"]
    az0 = preset["azimuth"]
    rig.location = (0.0, 0.0, 0.0)
    cam.data.shift_x = 0.0
    cam.data.shift_y = 0.0
    camera_at(rig, cam, preset, az0, distance, target_z)

    probe = sorted(set(list(frames[::5]) + [frames[0], frames[-1]]))
    history = []
    for iteration in range(7):
        x0, y0, x1, y1 = projected_bounds(objs, cam, probe)
        w, h = (x1 - x0), (y1 - y0)
        scale = max(w / rect_w, h / rect_h)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        ex, ey = cx - rect_cx, cy - rect_cy
        history.append({"iter": iteration, "scale": round(scale, 4),
                        "dx": round(ex, 4), "dy": round(ey, 4),
                        "distance": round(distance, 3),
                        "shift": [round(cam.data.shift_x, 4), round(cam.data.shift_y, 4)]})
        if abs(scale - 1.0) < 0.003 and abs(ex) < 0.003 and abs(ey) < 0.003:
            break
        if abs(scale - 1.0) >= 0.003:
            distance = distance * (1.0 + (scale - 1.0) * 0.95)
            camera_at(rig, cam, preset, az0, distance, target_z)
            bpy.context.view_layer.update()
        # 화면 이동: 렌즈 시프트의 수치 미분(2x2)으로 해를 구한다.
        ex, ey = cx - rect_cx, cy - rect_cy
        if abs(ex) > 0.003 or abs(ey) > 0.003:
            step = 0.01
            base_x, base_y = cam.data.shift_x, cam.data.shift_y
            f = [frames[len(frames) // 2]]
            cam.data.shift_x = base_x + step
            bpy.context.view_layer.update()
            bx0, by0, bx1, by1 = projected_bounds(objs, cam, f)
            dxx = ((bx0 + bx1) / 2.0 - cx) / step
            dyx = ((by0 + by1) / 2.0 - cy) / step
            cam.data.shift_x = base_x
            cam.data.shift_y = base_y + step
            bpy.context.view_layer.update()
            bx0, by0, bx1, by1 = projected_bounds(objs, cam, f)
            dxy = ((bx0 + bx1) / 2.0 - cx) / step
            dyy = ((by0 + by1) / 2.0 - cy) / step
            cam.data.shift_x = base_x
            cam.data.shift_y = base_y
            det = dxx * dyy - dxy * dyx
            if abs(det) > 1e-9:
                move_x = (-ex * dyy + ey * dxy) / det
                move_y = (-ey * dxx + ex * dyx) / det
                cam.data.shift_x = max(-1.2, min(1.2, base_x + move_x))
                cam.data.shift_y = max(-1.2, min(1.2, base_y + move_y))
            bpy.context.view_layer.update()

    # 최종 안전 보정: 전체 프레임 합집합이 창을 벗어나면 3% 씩 줄인다(최대 4회)
    safety = 0
    while safety < 4:
        x0, y0, x1, y1 = projected_bounds(objs, cam, frames)
        contained = (x0 >= rect["x0"] and x1 <= rect["x1"] and y0 >= rect["y0"] and y1 <= rect["y1"])
        if contained:
            break
        distance *= 1.03
        camera_at(rig, cam, preset, az0, distance, target_z)
        bpy.context.view_layer.update()
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        cam.data.shift_x += (rect_cx - cx)
        cam.data.shift_y += (rect_cy - cy)
        bpy.context.view_layer.update()
        safety += 1

    x0, y0, x1, y1 = projected_bounds(objs, cam, frames)
    inside = (x0 >= 0.0 and x1 <= 1.0 and y0 >= 0.0 and y1 <= 1.0)
    contained = (x0 >= rect["x0"] - 1e-4 and x1 <= rect["x1"] + 1e-4
                 and y0 >= rect["y0"] - 1e-4 and y1 <= rect["y1"] + 1e-4)
    return {
        "distance": round(distance, 4),
        "rig_location": [round(v, 4) for v in rig.location],
        "lens_shift": [round(cam.data.shift_x, 4), round(cam.data.shift_y, 4)],
        "target_z": target_z,
        "orbit_deg": preset["orbit"],
        "azimuth_start": round(az0 - preset["orbit"] / 2.0, 3),
        "azimuth_end": round(az0 + preset["orbit"] / 2.0, 3),
        "elevation_deg": preset["elevation"],
        "focal_mm": preset["focal"],
        "subject_window_px": SUBJECT_WINDOW_PX,
        "projected_bbox_norm": [round(v, 5) for v in (x0, y0, x1, y1)],
        "projected_bbox_px": [
            round(x0 * width), round((1.0 - y1) * height),
            round(x1 * width), round((1.0 - y0) * height),
        ],
        "inside_frame": inside,
        "inside_subject_window": contained,
        "safety_shrinks": safety,
        "fit_iterations": history,
    }


def animate_orbit(rig, preset: dict, start_frame: int, frames: int) -> None:
    orbit = preset["orbit"]
    az0 = preset["azimuth"]
    rig.animation_data_clear()
    rig.rotation_euler = (0.0, 0.0, math.radians(-orbit / 2.0))
    rig.keyframe_insert("rotation_euler", index=2, frame=start_frame)
    mid = start_frame + (frames - 1) / 2.0
    rig.rotation_euler = (0.0, 0.0, 0.0)
    rig.keyframe_insert("rotation_euler", index=2, frame=int(round(mid)) if frames % 2 else int(round(mid + 0.5)))
    rig.rotation_euler = (0.0, 0.0, math.radians(orbit / 2.0))
    rig.keyframe_insert("rotation_euler", index=2, frame=start_frame + frames - 1)
    action = rig.animation_data.action if rig.animation_data else None
    for fcurve in _iter_fcurves(action):
        for kp in fcurve.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
    _ = az0


def _iter_fcurves(action):
    """Blender 4.x(action.fcurves)와 5.x(레이어/슬롯) 둘 다에서 F-Curve 를 꺼낸다."""
    if action is None:
        return []
    try:
        curves = list(action.fcurves)
        if curves:
            return curves
    except Exception:  # noqa: BLE001
        pass
    out = []
    try:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in getattr(strip, "channelbags", []):
                    out.extend(list(bag.fcurves))
    except Exception:  # noqa: BLE001
        pass
    return out


def configure_render(scene, args, engine_choice: str) -> dict:
    applied = {}
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = args.res_pct
    scene.render.fps = args.fps
    scene.frame_start = args.start_frame
    scene.frame_end = args.start_frame + args.frames - 1
    scene.render.engine = engine_choice
    if engine_choice == "BLENDER_EEVEE":
        applied["taa_render_samples"] = args.samples
        set_attr(scene.eevee, "taa_render_samples", args.samples)
        set_attr(scene.eevee, "use_raytracing", True)
        set_attr(scene.eevee, "use_shadows", True)
        set_attr(scene.eevee, "use_volumetric_shadows", False)
        set_attr(scene.eevee, "shadow_ray_count", 2)
        set_attr(scene.eevee, "shadow_step_count", 6)
        set_attr(scene.eevee, "use_gtao", True)
        set_attr(scene.eevee, "fast_gi_method", "GLOBAL_ILLUMINATION")
        if args.no_shadows:
            for light in bpy.data.lights:
                set_attr(light, "use_shadow", False)
            set_attr(scene.eevee, "use_shadows", False)
        set_attr(scene.render, "use_high_quality_normals", True)
    scene.render.film_transparent = True
    scene.view_settings.view_transform = args.view_transform
    scene.view_settings.look = "None"
    return applied


def gpu_info() -> dict:
    info = {}
    try:
        prefs = bpy.context.preferences.addons.get("cycles")
        if prefs:
            cp = prefs.preferences
            info["compute_device_type"] = getattr(cp, "compute_device_type", None)
    except Exception:  # noqa: BLE001
        pass
    try:
        import gpu  # noqa: F401
        info["gpu_platform"] = bpy.app.build_options.__class__.__name__ if False else None
        info["render_device"] = bpy.context.preferences.system.__class__.__name__ if False else None
    except Exception:  # noqa: BLE001
        pass
    info["blender_version"] = bpy.app.version_string
    info["blender_build_hash"] = bpy.app.build_hash.decode() if isinstance(bpy.app.build_hash, bytes) else str(bpy.app.build_hash)
    info["platform"] = sys.platform
    return info


def render_frames(scene, out_frames_dir: str, frame_numbers, args) -> dict:
    os.makedirs(out_frames_dir, exist_ok=True)
    per_frame = []
    rendered = []
    skipped = []
    t_all = time.time()
    over_budget = False
    for idx, f in enumerate(frame_numbers):
        path = os.path.join(out_frames_dir, "frame_%04d.png" % f)
        if args.resume and os.path.exists(path) and os.path.getsize(path) > 0:
            skipped.append(f)
            continue
        scene.frame_set(f)
        scene.render.filepath = path
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        size = os.path.getsize(path) if os.path.exists(path) else 0
        per_frame.append({"frame": f, "seconds": round(dt, 3), "bytes": size})
        rendered.append(f)
        if (idx + 1) % 10 == 0 or idx == 0:
            log("render %d/%d frame %04d %.2fs %d bytes" %
                (idx + 1, len(frame_numbers), f, dt, size))
        if time.time() - t_all > args.time_budget:
            over_budget = True
    total = time.time() - t_all
    secs = [p["seconds"] for p in per_frame]
    stats = {}
    if secs:
        secs_sorted = sorted(secs)
        stats = {
            "count": len(secs),
            "total": round(total, 3),
            "min": round(min(secs), 3),
            "max": round(max(secs), 3),
            "mean": round(sum(secs) / len(secs), 3),
            "median": round(secs_sorted[len(secs_sorted) // 2], 3),
            "p95": round(secs_sorted[min(len(secs_sorted) - 1, int(len(secs_sorted) * 0.95))], 3),
        }
    return {
        "frames_dir": out_frames_dir,
        "rendered_frames": rendered,
        "skipped_existing": skipped,
        "per_frame": per_frame,
        "stats": stats,
        "wall_seconds": round(total, 3),
        "time_budget_seconds": args.time_budget,
        "over_budget": over_budget,
    }


# -------------------------------------------------------------------------- main
def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(prog="three3d_diorama_rate.py")
    ap.add_argument("--mode", choices=["build", "reuse"], default="build")
    ap.add_argument("--studio", default=WIN_STUDIO)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--blend", default=None)
    ap.add_argument("--preset", choices=["A", "B"], default="A")
    ap.add_argument("--subdir", default=None)
    ap.add_argument("--manifest-name", default=None)
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--frames", type=int, default=150)
    ap.add_argument("--start-frame", type=int, default=1)
    ap.add_argument("--frame-list", default="")
    ap.add_argument("--res-pct", type=int, default=100)
    ap.add_argument("--samples", type=int, default=32)
    ap.add_argument("--engine", choices=["auto", "eevee", "workbench"], default="auto")
    ap.add_argument("--orbit-deg", type=float, default=None)
    ap.add_argument("--view-transform", choices=["Standard", "AgX"], default="Standard")
    ap.add_argument("--time-budget", type=int, default=1800)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--skip-render", action="store_true")
    ap.add_argument("--no-shadows", action="store_true")
    ap.add_argument("--no-save-blend", action="store_true")
    return ap.parse_args(argv)


def main() -> int:
    args = parse_args()
    started = time.time()
    out_dir = args.out_dir or os.path.join(args.studio, "assets", "3d", CUT_ID)
    out_dir = os.path.normpath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    preset = dict(PRESETS[args.preset])
    if args.orbit_deg is not None:
        preset["orbit"] = args.orbit_deg
    subdir = args.subdir or ("frames" if args.mode == "build" else "frames_cut2")
    manifest_name = args.manifest_name or ("manifest.json" if args.mode == "build" else "manifest_cut2.json")
    manifest_path = os.path.join(out_dir, manifest_name)
    blend_path = args.blend or os.path.join(out_dir, "scene.blend")

    result = {
        "schema": SCHEMA,
        "task_id": TASK_ID,
        "cut_id": CUT_ID,
        "mode": args.mode,
        "preset": args.preset,
        "ok": False,
        "errors": [],
        "warnings": [],
        "started_at": datetime.now(KST).isoformat(timespec="seconds"),
        "contract": {
            "width": args.width, "height": args.height, "fps": args.fps, "frames": args.frames,
            "duration_seconds": round(args.frames / float(args.fps), 4),
            "format": "PNG RGBA", "alpha": "straight", "colorspace": "sRGB",
            "frame_pattern": "frame_%04d.png", "start_frame": args.start_frame,
            "film_transparent": True,
        },
        "scene": {},
        "render": {},
        "files": {},
    }

    scene = bpy.context.scene
    try:
        if args.mode == "build":
            log("build: reset scene")
            reset_scene()
            scene = bpy.context.scene
            scene.render.fps = args.fps
            scene.frame_start = args.start_frame
            scene.frame_end = args.start_frame + args.frames - 1
            objs = build_diorama()
            lights = build_lights()
            rig, cam = make_camera_rig(preset)
            animate_orbit(rig, preset, args.start_frame, args.frames)
            obj_list = list(objs.values())
            result["scene"] = {
                "objects": [{"name": o.name, "type": o.type,
                             "triangles": _tri_count(o)} for o in obj_list],
                "object_count": len(obj_list),
                "lights": [l.name for l in lights],
                "materials": sorted({m.name for m in bpy.data.materials}),
                "human_characters": 0,
            }
        else:
            log("reuse: loaded %s" % blend_path)
            objs = {}
            rig = bpy.data.objects.get("CamRig")
            cam = bpy.data.objects.get("Camera")
            if rig is None or cam is None:
                raise RuntimeError("reuse: CamRig/Camera not found in %s" % blend_path)
            obj_list = [o for o in bpy.data.objects if o.type == "MESH"]
            animate_orbit(rig, preset, args.start_frame, args.frames)
            cam.data.lens = preset["focal"]
            result["scene"] = {"objects": [{"name": o.name, "triangles": _tri_count(o)}
                                           for o in obj_list],
                               "object_count": len(obj_list), "reused_blend": blend_path}

        # 렌더 설정
        engine_choice = "BLENDER_EEVEE"
        if args.engine == "workbench":
            engine_choice = "BLENDER_WORKBENCH"
        applied = configure_render(scene, args, engine_choice)

        # 카메라 피팅(자막 띠 비켜 두기)
        scene.frame_set(args.start_frame)
        bpy.context.view_layer.update()
        frame_numbers = list(range(args.start_frame, args.start_frame + args.frames))
        if args.frame_list:
            wanted = [int(x.strip()) for x in args.frame_list.split(",") if x.strip()]
            frame_numbers = [f for f in wanted if f in frame_numbers] or frame_numbers
        fit = fit_camera(obj_list, rig, cam, preset, frame_numbers, args.width, args.height)
        result["camera"] = fit
        result["render"]["engine_requested"] = args.engine
        result["render"]["engine"] = scene.render.engine
        result["render"]["eevee_applied"] = applied
        result["render"]["resolution_percentage"] = args.res_pct
        result["render"]["view_transform"] = scene.view_settings.view_transform
        result["render"]["display_device"] = scene.display_settings.display_device

        if args.mode == "build" and not args.no_save_blend:
            bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True)
            log("saved blend %s (%d bytes)" % (blend_path, os.path.getsize(blend_path)))
            result["files"]["scene_blend"] = blend_path
            result["files"]["scene_blend_bytes"] = os.path.getsize(blend_path)
            result["files"]["scene_blend_sha256"] = sha256_file(blend_path)

        frames_dir = os.path.join(out_dir, subdir)
        if not args.skip_render:
            try:
                render = render_frames(scene, frames_dir, frame_numbers, args)
            except Exception as exc:  # noqa: BLE001
                if args.engine != "auto" or scene.render.engine.endswith("WORKBENCH"):
                    raise
                result["warnings"].append("EEVEE render failed (%s); falling back to Workbench" % exc)
                log("EEVEE failed -> Workbench fallback")
                configure_render(scene, args, "BLENDER_WORKBENCH")
                result["render"]["engine"] = scene.render.engine
                result["render"]["workbench_fallback"] = True
                render = render_frames(scene, frames_dir, frame_numbers, args)
            result["render"].update(render)
            result["files"]["frames_dir"] = frames_dir
            result["files"]["frame_count"] = len(render["rendered_frames"]) + len(render["skipped_existing"])
            log("render done wall=%ss median=%ss" % (render["wall_seconds"], render["stats"].get("median")))
        else:
            result["files"]["frames_dir"] = frames_dir

        result["safety_bands_9x16"] = SAFE_BANDS_9X16
        result["toolchain"] = gpu_info()
        result["toolchain"]["engine"] = scene.render.engine
        result["toolchain"]["samples"] = args.samples
        result["toolchain"]["script"] = os.path.abspath(__file__)
        result["toolchain"]["script_sha256"] = sha256_file(os.path.abspath(__file__))
        toolchain_json = os.path.join(args.studio, "toolchain.json")
        result["toolchain"]["toolchain_json_sha256"] = sha256_file(toolchain_json)
        h = hashlib.sha256()
        h.update((result["toolchain"].get("script_sha256") or "").encode())
        h.update((result["toolchain"].get("blender_version") or "").encode())
        h.update((result["toolchain"].get("toolchain_json_sha256") or "").encode())
        result["toolchain_sha256"] = h.hexdigest()
        result["render_seconds"] = result["render"].get("wall_seconds", 0.0)
        result["ok"] = True
    except Exception as exc:  # noqa: BLE001
        result["errors"].append("%s: %s" % (type(exc).__name__, exc))
        result["traceback"] = traceback.format_exc()
        log("FAILED %s" % exc)
        try:
            if args.engine == "auto":
                result["warnings"].append("engine auto failed; see traceback")
        except Exception:  # noqa: BLE001
            pass
    finally:
        result["seconds"] = round(time.time() - started, 2)
        result["log_tail"] = LOG_LINES[-40:]
        with open(manifest_path, "w", encoding="utf-8") as fp:
            json.dump(result, fp, ensure_ascii=False, indent=2)
        print("DIORAMA_RESULT %s" % json.dumps({
            "ok": result["ok"],
            "mode": result["mode"],
            "preset": result["preset"],
            "frames": result["files"].get("frame_count"),
            "render_seconds": result.get("render_seconds"),
            "median_frame_seconds": result["render"].get("stats", {}).get("median"),
            "engine": result["render"].get("engine"),
            "manifest": manifest_path,
        }, ensure_ascii=False), flush=True)

    return 0 if result["ok"] else 1


def _tri_count(obj) -> int:
    try:
        mesh = obj.data
        mesh.calc_loop_triangles()
        return len(mesh.loop_triangles)
    except Exception:  # noqa: BLE001
        return 0


if __name__ == "__main__":
    sys.exit(main())
