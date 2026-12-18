"""427: 3D 스튜디오 D3-v3 - 경제 미니어처 디오라마 1컷(금리 인상 -> 가계·기업 부담) v3 실측 렌더.

`blender -b --python scripts/three3d_diorama_rate.py --python-exit-code 3 -- ...` 로만 실행한다.
(Blender 안에서 도는 스크립트: 일반 파이썬으로 실행하면 bpy import 에서 실패한다.)

v3 업그레이드 4가지 (v2 `81aff62` 위에 얹는다. v2 scene 은 git 이력에서 복구)
  1. 틸트시프트 DOF     카메라 dof.use_dof=True, 금리 계단~집 사이에 초점, --dof-fstop 실측 조정
  2. 스튜디오 조명       따뜻한 키 SPOT + 차가운 림 SPOT + 차가운 필 Area + 집 창문 Emission 0->1(#ffb84d)
  3. 오브젝트 물리 모션  금리 3단 막대 4프레임 시차 팝핑(0->1.15->1.08->1.0) + 금색 화살표 상승
                        빨간 하강 화살표 지붕 위로 낙하->탄성 바운스->꾹 누름(집 살짝 압축)
                        동전 3장 미세 회전(금속 반사광)
  4. 프로시저럴 PBR      Noise Texture + ColorRamp + Bump -> 섬/집/기둥 매트 클레이, 금색 막대/동전 메탈
  투명 알파 규약은 v2 그대로: 1080x1920 / 30fps / 150프레임 / RGBA PNG straight alpha / sRGB / Standard.

한 컷의 계약
  1080x1920 / 30fps / 150프레임(5.0초) / RGBA PNG(straight alpha, sRGB) / 투명 배경
  3/4 아이소메트릭 카메라(42mm)가 150프레임 동안 7도 부드럽게 회전
  사람 없음(MakeHuman 금지)
  저장: <out-dir>/scene.blend, <out-dir>/frames/frame_0001.png ..., <out-dir>/manifest.json

모드
  build (기본)  장면을 절차적으로 만들고 scene.blend 로 저장한 뒤 렌더.
  reuse         이미 있는 scene.blend 를 열어(--blend) 카메라만 프리셋에 맞춰 바꿔 렌더.

인자(`--` 뒤, 모두 선택)
  --mode build|reuse        기본 build
  --studio <dir>            기본 D:/tools/3d-studio
  --out-dir <dir>           기본 <studio>/assets/3d/diorama_rate_v3
  --blend <file>            reuse 모드에서 열 scene.blend (기본 <out-dir>/scene.blend)
  --preset A|B              카메라 프리셋. A=정면 3/4(기본), B=반대편 각도
  --subdir frames|frames_cut2   프레임 폴더 이름 (기본 build=frames, reuse=frames_cut2)
  --manifest-name manifest.json|diorama_v3_manifest.json
  --width 1080 --height 1920 --fps 30 --frames 150
  --start-frame 1
  --frame-list 1,75,150     지정 프레임만 렌더(저해상 스모크용). 프레임 번호는 그대로 유지.
  --res-pct 100             해상도 퍼센트(스모크용)
  --samples 32              EEVEE taa_render_samples
  --engine auto|eevee|workbench   기본 auto (EEVEE 시도, 실패하면 Workbench)
  --orbit-deg 7.0           카메라 회전 폭(5~10 권장)
  --dof-fstop 0.10          틸트시프트 조리개 값(작을수록 얕다, 42mm·13.3m 스케일 실측). 0 이면 DOF 끔
  --dof-max-blur 72         EEVEE bokeh_max_size(px, 1080 기준)
  --focus-point x,y,z       초점 월드 좌표(기본 금리 계단~집 사이)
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
SCHEMA = "three3d_diorama_rate_v3"
TASK_ID = "427"
CUT_ID = "diorama_rate_v3"
WIN_STUDIO = "D:/tools/3d-studio"

# 인물 없음 - 사람 얼굴 대신 사물만. 색은 채널 팔레트(bg #070b14 / accent #f6cf55 / alert #e0261c)
PALETTE = {
    "bg": (0.027, 0.043, 0.078),
    "accent": (0.965, 0.812, 0.333),   # 금색 (#f6cf55)
    "alert": (0.878, 0.149, 0.110),    # 경고 빨강 (#e0261c)
    "island_top": (0.655, 0.620, 0.569),
    "island_side": (0.706, 0.647, 0.565),
    "island_soil": (0.365, 0.306, 0.243),
    "bank": (0.176, 0.224, 0.298),
    "bank_light": (0.278, 0.345, 0.435),
    "wall": (0.925, 0.867, 0.749),
    "roof": (0.545, 0.208, 0.153),
    "glass": (0.360, 0.427, 0.518),
    "window_glow": (1.0, 0.479, 0.0743),  # #ffb84d 의 선형값(Standard view 에서 #ffb84d 로 인코딩)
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

# v3 모션 타임라인(프레임 오프셋, start_frame 기준). 30fps 150프레임 = 5.0초.
MOTION = {
    "bar_starts": [8, 12, 16],              # 금리 1단->2단->3단 +4프레임 시차
    "pop_keys": [(0, 0.0), (6, 1.15), (10, 1.08), (14, 1.0)],   # 팝핑 스케일(강의 5강 수치)
    "rate_arrow_rise": 26,                  # 금색 화살표 상승 시작
    "red_drop_start": 44,                   # 빨간 화살표 낙하 시작
    "red_land": 60,                         # 지붕 닿음
    "red_press": 73,                        # 꾹 누름
    "window_on": (56, 82),                  # 창문 Emission 0 -> 1
}
# 초점: 금리 계단(중앙)과 집(오른쪽 앞) 사이 지점
FOCUS_POINT = (0.42, -0.22, 0.62)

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


def _noise_out(noise_node):
    """Blender 5.x = 'Factor', 4.x = 'Fac'."""
    return noise_node.outputs.get("Factor") or noise_node.outputs.get("Fac")


def _build_procedural(name: str, rgb, roughness: float, metallic: float, grain: float,
                      bump_strength: float, bump_distance: float, variance: float,
                      detail: float = 6.0, noise_scale: float = 2.0):
    """프로시저럴 재질 골격: TexCoord(Object)->Mapping->Noise->ColorRamp->BaseColor, Noise->Bump->Normal.

    노드는 전부 nodes.new()/links.new() 로 헤드리스 생성한다(강의 4강 노드 3종 세트).
    """
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf is None:
        return mat
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    tc = nodes.new("ShaderNodeTexCoord")
    tc.location = (-980, 120)
    mp = nodes.new("ShaderNodeMapping")
    mp.location = (-780, 120)
    mp.inputs["Scale"].default_value = (grain, grain, grain)
    links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nodes.new("ShaderNodeTexNoise")
    noise.location = (-560, 160)
    noise.inputs["Scale"].default_value = noise_scale
    noise.inputs["Detail"].default_value = detail
    noise.inputs["Roughness"].default_value = 0.55
    set_attr(noise.inputs.get("Distortion"), "default_value", 0.15)
    links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-310, 230)
    elems = ramp.color_ramp.elements
    elems[0].position = 0.30
    elems[1].position = 0.72
    dark = (max(0.0, rgb[0] * (1.0 - variance)),
            max(0.0, rgb[1] * (1.0 - variance)),
            max(0.0, rgb[2] * (1.0 - variance)), 1.0)
    light = (min(1.0, rgb[0] * (1.0 + variance) + 0.015),
             min(1.0, rgb[1] * (1.0 + variance) + 0.015),
             min(1.0, rgb[2] * (1.0 + variance) + 0.015), 1.0)
    elems[0].color = dark
    elems[1].color = light
    links.new(_noise_out(noise), ramp.inputs["Factor"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nodes.new("ShaderNodeBump")
    bump.location = (-310, -120)
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = bump_distance
    links.new(_noise_out(noise), bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_clay_material(name: str, rgb, roughness: float = 0.62, grain: float = 4.0,
                       bump_strength: float = 0.22, bump_distance: float = 0.02,
                       variance: float = 0.14, detail: float = 6.0):
    """매트 클레이(미세 요철 + 색 변화). 섬/집/기둥 등."""
    return _build_procedural(name, rgb, roughness=roughness, metallic=0.0, grain=grain,
                             bump_strength=bump_strength, bump_distance=bump_distance,
                             variance=variance, detail=detail)


def make_metal_material(name: str, rgb, roughness: float = 0.20, metallic: float = 1.0,
                        grain: float = 8.0, bump_strength: float = 0.06,
                        bump_distance: float = 0.006, variance: float = 0.10):
    """금속(금색 막대/동전). metallic 반사 + 미세 요철."""
    return _build_procedural(name, rgb, roughness=roughness, metallic=metallic, grain=grain,
                             bump_strength=bump_strength, bump_distance=bump_distance,
                             variance=variance, detail=3.0)


def make_flat_material(name: str, rgb, roughness: float = 0.5, metallic: float = 0.0,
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


def make_window_material(name: str, base_rgb, glow_rgb):
    """집 창문: Emission Strength 를 애니메이션으로 0 -> 1 (따뜻한 주황-노랑 #ffb84d)."""
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (base_rgb[0], base_rgb[1], base_rgb[2], 1.0)
        bsdf.inputs["Roughness"].default_value = 0.28
        bsdf.inputs["Metallic"].default_value = 0.0
        for key in ("Emission Color", "Emission"):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (glow_rgb[0], glow_rgb[1], glow_rgb[2], 1.0)
                break
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = 0.0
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


def origin_to_world_point(obj, point) -> None:
    """월드 좌표 point 가 오브젝트 원점이 되도록 메시를 옮긴다(회전 0 인 오브젝트 전용)."""
    p = mathutils.Vector(point)
    delta = p - obj.location
    obj.data.transform(mathutils.Matrix.Translation(-delta))
    obj.location = p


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


# ------------------------------------------------------------------- 오브제 9종(모션 단위 14오브젝트)
def build_diorama():
    """금리 인상 -> 가계·기업 부담. 사람은 쓰지 않는다(얼굴 3D 금지 합의).

    v3: 개별 모션을 위해 금리 막대 3장·화살표·동전 3장을 각각 따로 둔다(총 14오브젝트).
    재질은 프로시저럴 클레이/메탈(Noise+ColorRamp+Bump).
    """
    m = {
        "island_top": make_clay_material("m_island_top", PALETTE["island_top"], roughness=0.68,
                                         grain=6.0, bump_strength=0.20, bump_distance=0.016, variance=0.08),
        "island_side": make_clay_material("m_island_side", PALETTE["island_side"], roughness=0.68,
                                          grain=6.0, bump_strength=0.20, bump_distance=0.016, variance=0.09),
        "island_soil": make_clay_material("m_island_soil", PALETTE["island_soil"], roughness=0.80,
                                          grain=7.0, bump_strength=0.30, bump_distance=0.024, variance=0.08),
        "bank": make_clay_material("m_bank", PALETTE["bank"], roughness=0.46,
                                   grain=4.5, bump_strength=0.16, bump_distance=0.012, variance=0.10),
        "bank_light": make_clay_material("m_bank_light", PALETTE["bank_light"], roughness=0.50,
                                         grain=4.5, bump_strength=0.16, bump_distance=0.012, variance=0.10),
        "accent": make_metal_material("m_accent", PALETTE["accent"], roughness=0.22, metallic=0.85,
                                      grain=7.0, bump_strength=0.05, bump_distance=0.005, variance=0.10),
        "alert": make_clay_material("m_alert", PALETTE["alert"], roughness=0.42,
                                    grain=6.0, bump_strength=0.12, bump_distance=0.010, variance=0.08),
        "wall": make_clay_material("m_wall", PALETTE["wall"], roughness=0.60,
                                   grain=5.0, bump_strength=0.18, bump_distance=0.012, variance=0.07),
        "roof": make_clay_material("m_roof", PALETTE["roof"], roughness=0.48,
                                   grain=5.0, bump_strength=0.18, bump_distance=0.012, variance=0.10),
        "glass": make_flat_material("m_glass", PALETTE["glass"], roughness=0.22),
        "window": make_window_material("m_window", PALETTE["glass"], PALETTE["window_glow"]),
        "factory": make_clay_material("m_factory", PALETTE["factory"], roughness=0.52,
                                      grain=4.0, bump_strength=0.18, bump_distance=0.014, variance=0.10),
        "factory_light": make_clay_material("m_factory_light", PALETTE["factory_light"], roughness=0.52,
                                            grain=4.0, bump_strength=0.18, bump_distance=0.014, variance=0.10),
        "charcoal": make_clay_material("m_charcoal", PALETTE["charcoal"], roughness=0.58,
                                       grain=6.0, bump_strength=0.22, bump_distance=0.016, variance=0.12),
        "road": make_clay_material("m_road", PALETTE["road"], roughness=0.78,
                                   grain=5.0, bump_strength=0.28, bump_distance=0.022, variance=0.12),
        "smoke": make_flat_material("m_smoke", PALETTE["smoke"], roughness=0.85),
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
    #    v3: 각 막대를 따로 두고 원점을 바닥(z=0)에 두어 scale.z 가 아래->위로 차오르게 한다.
    bar_specs = [("rate_bar1", (-0.86, 0.62), 0.42),
                 ("rate_bar2", (-0.48, 0.62), 0.80),
                 ("rate_bar3", (-0.10, 0.62), 1.18)]
    for name, (bx, by), bh in bar_specs:
        b = box(name, (0.30, 0.30, bh), (bx, by, bh / 2.0), m["accent"], bevel_w=0.02)
        origin_to_world_point(b, (bx, by, 0.0))
        objs[name] = b
    objs["rate_arrow"] = arrow("rate_arrow", (0.10, 0.58, 1.18), (0.50, 0.0, 0.87), 0.90,
                               0.080, 0.17, 0.30, m["accent"])

    # 4) 가계 - 집(벽 + 박공지붕 + 창/문), 화면 오른쪽 앞
    walls = box("house", (1.02, 0.94, 0.62), (1.46, -0.98, 0.31), m["wall"], bevel_w=0.02)
    roof = cone("house_roof", 0.66, 0.0, 0.40, (1.46, -0.98, 0.82), m["roof"], verts=4,
                rot=(0.0, 0.0, 45.0))
    roof.scale = (1.04, 0.92, 1.0)
    activate(roof)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    door = box("house_door", (0.22, 0.06, 0.34), (1.46, -1.46, 0.17), m["glass"], bevel_w=0.01)
    win_a = box("house_win_a", (0.20, 0.05, 0.20), (1.18, -1.46, 0.40), m["window"], bevel_w=0.008)
    win_b = box("house_win_b", (0.20, 0.05, 0.20), (1.74, -1.46, 0.40), m["window"], bevel_w=0.008)
    house = join("house", [walls, roof, door, win_a, win_b])
    origin_to_world_point(house, (1.46, -0.98, 0.0))   # 압축(scale.z)이 바닥 기준이 되게
    objs["house"] = house

    # 5) 가계 부담 - 집 위에서 아래로 내리누르는 빨간 화살표 (v3: 낙하->바운스->꾹 누름)
    objs["house_arrow"] = arrow("house_arrow", (1.46, -0.98, 1.44), (0.0, 0.0, -1.0), 0.50,
                                0.078, 0.235, 0.30, m["alert"])

    # 6) 기업 - 공장(지붕 + 굴뚝 2 + 연기 2), 화면 오른쪽 뒤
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

    # 8) 동전 - 금리 부담의 값(3장, 각각 따로 두어 미세 회전을 준다), 화면 왼쪽 앞
    objs["coin1"] = cylinder("coin1", 0.21, 0.055, (-1.72, -0.44, 0.036), m["accent"], verts=28)
    objs["coin2"] = cylinder("coin2", 0.21, 0.055, (-1.44, -0.74, 0.100), m["accent"], verts=28)
    objs["coin3"] = cylinder("coin3", 0.21, 0.055, (-1.84, -0.92, 0.164), m["accent"], verts=28)

    # 9) 길 - 은행에서 집으로(공간 관계를 읽히게 하는 최소 요소)
    objs["road"] = path_segment("road", (-1.40, -0.30, 0.018), (0.72, -1.18, 0.018), 0.24,
                                0.035, m["road"])
    return objs


def look_at(obj, point: mathutils.Vector) -> None:
    direction = point - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def build_lights():
    """v3 스튜디오 조명: 따뜻한 키 SPOT + 차가운 림 SPOT + 차가운 필 AREA + 집 창문 확산광 POINT."""
    scene = bpy.context.scene
    world = bpy.data.worlds.new("diorama_world")
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (PALETTE["bg"][0], PALETTE["bg"][1], PALETTE["bg"][2], 1.0)
        bg.inputs["Strength"].default_value = 0.45
    scene.world = world

    lights = []

    def add_light(name, kind, energy, color, loc, aim, **kw):
        data = bpy.data.lights.new(name, type=kind)
        data.energy = energy
        data.color = color
        for k, v in kw.items():
            set_attr(data, k, v)
        set_attr(data, "use_shadow", True)
        obj = bpy.data.objects.new(name, data)
        scene.collection.objects.link(obj)
        obj.location = loc
        look_at(obj, mathutils.Vector(aim))
        lights.append(obj)
        return obj

    # 따뜻한 키 스포트라이트(왼쪽 앞 위)
    add_light("light_key_spot", "SPOT", 3000.0, (1.0, 0.80, 0.58),
              (-4.6, -5.0, 7.4), (0.0, 0.0, 0.55),
              spot_size=math.radians(46.0), spot_blend=0.55, shadow_soft_size=0.45)
    # 차가운 필(오른쪽 앞 낮게) - 그림자 안을 살짝 데운다
    add_light("light_fill_cool", "AREA", 110.0, (0.72, 0.84, 1.0),
              (5.4, -3.2, 3.0), (0.0, 0.0, 0.7), size=7.0, shadow_soft_size=3.0)
    # 차가운 림 스포트라이트(뒤쪽 위) - 윤곽에 푸른 대비
    add_light("light_rim_cool", "SPOT", 1600.0, (0.52, 0.72, 1.0),
              (1.0, 5.8, 5.4), (0.05, 0.15, 0.85),
              spot_size=math.radians(52.0), spot_blend=0.50, shadow_soft_size=0.35)
    # 집 창문 앞 확산광(창문 Emission 과 함께 0 -> 켜짐)
    add_light("light_house_glow", "POINT", 0.0, (1.0, 0.62, 0.25),
              (1.46, -1.86, 0.52), (1.46, -0.98, 0.5), shadow_soft_size=0.22)
    return lights


# ------------------------------------------------------------------------ 카메라
def make_camera_rig(preset: dict, dof_fstop: float):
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
    # v3 틸트시프트 DOF
    cam_data.dof.use_dof = bool(dof_fstop and dof_fstop > 0.0)
    cam_data.dof.aperture_fstop = float(dof_fstop if dof_fstop and dof_fstop > 0.0 else 2.8)
    cam_data.dof.aperture_blades = 6
    cam_data.dof.aperture_rotation = 0.0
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


def set_focus_distance(cam, scene, focus_point, frame: int) -> dict:
    """카메라 로컬 -Z 축 기준 초점 거리(월드 focus_point 가 초점면)."""
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    mw = cam.matrix_world.copy()
    local = mw.inverted() @ mathutils.Vector(focus_point)
    dist = max(0.05, -local.z)
    cam.data.dof.focus_distance = dist
    return {"focus_frame": frame, "focus_point_world": [float(v) for v in focus_point],
            "focus_distance": round(dist, 4)}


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
    - v3: 오브젝트 애니메이션(팝핑 오버슈트·화살표 낙하 시작 높이)까지 포함한 전 프레임 합집합으로 맞춘다.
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


def _smooth_fcurves(action) -> None:
    for fcurve in _iter_fcurves(action):
        for kp in fcurve.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"


# ------------------------------------------------------------- v3 오브젝트 물리 모션
def animate_objects(objs, start_frame: int, frames: int) -> dict:
    """금리 막대 팝핑(시차) -> 금색 화살표 상승 -> 빨간 화살표 낙하·바운스·누름 -> 창문 점등 / 동전 회전."""
    s0 = start_frame
    info = {"bar_pop": [], "rate_arrow": {}, "red_arrow": {}, "house_squash": {},
            "coins": [], "window_emission": {}, "house_glow": {}}

    # 1) 금색 금리 3단 막대: 1단->2단->3단 +4프레임 시차, 아래->위로 차오르며 팝핑
    for i, name in enumerate(["rate_bar1", "rate_bar2", "rate_bar3"]):
        obj = objs[name]
        start = MOTION["bar_starts"][i]
        keys = []
        for off, s in MOTION["pop_keys"]:
            obj.scale = (1.0, 1.0, s)
            obj.keyframe_insert("scale", frame=s0 + start + off)
            keys.append([s0 + start + off, s])
        _smooth_fcurves(obj.animation_data.action if obj.animation_data else None)
        info["bar_pop"].append({"name": name, "start_frame": s0 + start, "axis": "z",
                                "origin": "bottom(z=0)", "keys": keys})

    # 2) 금색 화살표 상승(막대 3단이 다 찬 뒤 솟는다)
    arr = objs["rate_arrow"]
    z0 = arr.location.z
    r0 = MOTION["rate_arrow_rise"]
    zkeys = [(r0, -0.50), (r0 + 14, 0.07), (r0 + 18, -0.015), (r0 + 22, 0.0)]
    for off, dz in zkeys:
        arr.location.z = z0 + dz
        arr.keyframe_insert("location", index=2, frame=s0 + off)
    skeys = [(r0 - 2, 0.0), (r0, 0.35), (r0 + 12, 1.12), (r0 + 16, 1.04), (r0 + 20, 1.0)]
    for off, s in skeys:
        arr.scale = (s, s, s)
        arr.keyframe_insert("scale", frame=s0 + off)
    _smooth_fcurves(arr.animation_data.action if arr.animation_data else None)
    info["rate_arrow"] = {"start_frame": s0 + r0, "z_keys": [[s0 + o, round(z0 + d, 4)] for o, d in zkeys],
                          "scale_keys": [[s0 + o, s] for o, s in skeys]}

    # 3) 빨간 하강 화살표: 지붕 위로 내려와 탄성 바운스 -> 꾹 누름
    red = objs["house_arrow"]
    rz0 = red.location.z
    dz_keys = [(MOTION["red_drop_start"], 0.58), (MOTION["red_land"], 0.02),
               (MOTION["red_land"] + 4, 0.10), (MOTION["red_land"] + 9, 0.0),
               (MOTION["red_press"], -0.035), (MOTION["red_press"] + 4, 0.02),
               (MOTION["red_press"] + 9, 0.0), (frames, 0.0)]
    for off, dz in dz_keys:
        red.location.z = rz0 + dz
        red.keyframe_insert("location", index=2, frame=s0 + off)
    _smooth_fcurves(red.animation_data.action if red.animation_data else None)
    info["red_arrow"] = {"z_rest": round(rz0, 4),
                         "keys": [[s0 + o, round(rz0 + d, 4)] for o, d in dz_keys if o >= 0],
                         "rest_tip_z": 0.94, "roof_apex_z": 1.02, "start_offset": 0.58}

    # 4) 집 살짝 압축(빨간 화살표가 꾹 누를 때)
    house = objs["house"]
    hs = house.scale[:]
    sq_keys = [(MOTION["red_land"], 1.0), (MOTION["red_land"] + 7, 0.985),
               (MOTION["red_press"] - 1, 0.968), (MOTION["red_press"] + 5, 0.992),
               (MOTION["red_press"] + 11, 1.0), (frames, 1.0)]
    for off, sz in sq_keys:
        house.scale = (hs[0], hs[1], hs[2] * sz)
        house.keyframe_insert("scale", frame=s0 + off)
    _smooth_fcurves(house.animation_data.action if house.animation_data else None)
    info["house_squash"] = {"axis": "z", "keys": [[s0 + o, sz] for o, sz in sq_keys if o >= 0]}

    # 5) 동전 3장: 미세 회전(스핀 + 살짝 기울임)으로 금속 반사광이 움직인다
    coin_specs = [("coin1", (0.0, 0.0, 0.0), 52.0, 4.0, 0.0),
                  ("coin2", (0.0, 0.0, 16.0), -44.0, 4.5, 70.0),
                  ("coin3", (0.0, 0.0, -9.0), 58.0, 4.0, 140.0)]
    for name, base_deg, spin, wob, phase in coin_specs:
        obj = objs[name]
        key_frames = list(range(1, frames, 10)) + [frames]
        last_rot = None
        for f in key_frames:
            t = (f - 1) / float(max(1, frames - 1))
            ease = t * t * (3.0 - 2.0 * t)
            rx = math.radians(base_deg[0]) + math.radians(wob) * math.sin(
                math.radians(phase) + 2.0 * math.pi * 1.25 * t)
            ry = math.radians(base_deg[1]) + math.radians(wob) * math.cos(
                math.radians(phase) + 2.0 * math.pi * 1.25 * t)
            rz = math.radians(base_deg[2] + spin * ease)
            obj.rotation_euler = (rx, ry, rz)
            obj.keyframe_insert("rotation_euler", frame=s0 + f - 1)
            last_rot = [round(math.degrees(rx), 2), round(math.degrees(ry), 2), round(math.degrees(rz), 2)]
        _smooth_fcurves(obj.animation_data.action if obj.animation_data else None)
        info["coins"].append({"name": name, "spin_deg": spin, "wobble_deg": wob,
                              "base_rot_deg": list(base_deg), "final_rot_deg": last_rot})

    # 6) 집 창문 Emission Strength 0 -> 1 (빨간 화살표 압박에 맞춰 부드럽게)
    wmat = bpy.data.materials.get("m_window")
    if wmat is not None:
        w0, w1 = MOTION["window_on"]
        nt = wmat.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if bsdf is not None and "Emission Strength" in bsdf.inputs:
            inp = bsdf.inputs["Emission Strength"]
            path = 'nodes["%s"].inputs["Emission Strength"].default_value' % bsdf.name
            for off, val in ((w0, 0.0), (w1, 1.0), (frames, 1.0)):
                inp.default_value = val
                nt.keyframe_insert(data_path=path, frame=s0 + off)
            if nt.animation_data and nt.animation_data.action:
                _smooth_fcurves(nt.animation_data.action)
            inp.default_value = 1.0
            info["window_emission"] = {"animated": True, "material": wmat.name,
                                       "color_linear": list(PALETTE["window_glow"]),
                                       "color_hex": "#ffb84d",
                                       "keys": [[s0 + w0, 0.0], [s0 + w1, 1.0], [s0 + frames, 1.0]]}

    # 7) 집 창문 앞 확산광(같은 타이밍에 0 -> 켜짐)
    glow = bpy.data.objects.get("light_house_glow")
    if glow is not None:
        w0, w1 = MOTION["window_on"]
        for off, e in ((w0, 0.0), (w1, 20.0), (frames, 20.0)):
            glow.data.energy = e
            glow.data.keyframe_insert("energy", frame=s0 + off)
        if glow.data.animation_data and glow.data.animation_data.action:
            _smooth_fcurves(glow.data.animation_data.action)
        glow.data.energy = 20.0
        info["house_glow"] = {"light": "light_house_glow", "keys": [[s0 + w0, 0.0], [s0 + w1, 20.0]]}

    return info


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
        # v3 DOF: 보케 최대 크기 제한(자막 띠 침범 방지 겸 성능)
        if args.dof_fstop and args.dof_fstop > 0.0:
            set_attr(scene.eevee, "bokeh_max_size", float(args.dof_max_blur))
            applied["bokeh_max_size"] = float(args.dof_max_blur)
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


def describe_materials() -> dict:
    """프로시저럴 재질 종류 기록(검수용): 노드 종류로 clay / metal / window_emit / flat 판별."""
    out = {}
    for mat in bpy.data.materials:
        if not mat.use_nodes or mat.node_tree is None:
            continue
        node_types = {n.bl_idname for n in mat.node_tree.nodes}
        kind = "flat"
        has_noise = "ShaderNodeTexNoise" in node_types
        has_bump = "ShaderNodeBump" in node_types
        has_ramp = "ShaderNodeValToRGB" in node_types
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        metallic = float(bsdf.inputs["Metallic"].default_value) if bsdf and "Metallic" in bsdf.inputs else 0.0
        if has_noise and has_bump and has_ramp:
            kind = "metal_procedural" if metallic >= 0.5 else "clay_procedural"
        elif mat.name == "m_window":
            kind = "window_emission"
        out[mat.name] = {"kind": kind, "nodes": len(mat.node_tree.nodes),
                         "procedural": bool(has_noise and has_bump and has_ramp)}
    return out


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
    ap.add_argument("--dof-fstop", type=float, default=0.10)
    ap.add_argument("--dof-max-blur", type=float, default=72.0)
    ap.add_argument("--focus-point", default="%.3f,%.3f,%.3f" % FOCUS_POINT)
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
    try:
        focus_point = tuple(float(x) for x in args.focus_point.split(","))
        if len(focus_point) != 3:
            focus_point = FOCUS_POINT
    except Exception:  # noqa: BLE001
        focus_point = FOCUS_POINT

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
            log("build: reset scene (v3)")
            reset_scene()
            scene = bpy.context.scene
            scene.render.fps = args.fps
            scene.frame_start = args.start_frame
            scene.frame_end = args.start_frame + args.frames - 1
            objs = build_diorama()
            lights = build_lights()
            rig, cam = make_camera_rig(preset, args.dof_fstop)
            animate_orbit(rig, preset, args.start_frame, args.frames)
            motion_info = animate_objects(objs, args.start_frame, args.frames)
            obj_list = list(objs.values())
            mats = describe_materials()
            result["scene"] = {
                "objects": [{"name": o.name, "type": o.type,
                             "triangles": _tri_count(o)} for o in obj_list],
                "object_count": len(obj_list),
                "lights": [l.name for l in lights],
                "materials": sorted({m.name for m in bpy.data.materials}),
                "material_kinds": mats,
                "procedural_material_count": sum(1 for v in mats.values() if v["procedural"]),
                "human_characters": 0,
            }
            result["upgrades_v3"] = {
                "dof": {"use_dof": bool(cam.data.dof.use_dof), "aperture_fstop": args.dof_fstop,
                        "aperture_blades": int(cam.data.dof.aperture_blades),
                        "bokeh_max_size": args.dof_max_blur, "focus_point_world": list(focus_point)},
                "lights": [{"name": l.name, "type": l.data.type, "energy": round(float(l.data.energy), 2),
                            "color": [round(float(c), 3) for c in l.data.color]}
                           for l in lights],
                "motion": motion_info,
                "procedural_materials": sorted(k for k, v in mats.items() if v["procedural"]),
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
            if args.dof_fstop and args.dof_fstop > 0.0:
                cam.data.dof.use_dof = True
                cam.data.dof.aperture_fstop = float(args.dof_fstop)
            result["scene"] = {"objects": [{"name": o.name, "triangles": _tri_count(o)}
                                           for o in obj_list],
                               "object_count": len(obj_list), "reused_blend": blend_path}

        # 렌더 설정
        engine_choice = "BLENDER_EEVEE"
        if args.engine == "workbench":
            engine_choice = "BLENDER_WORKBENCH"
        applied = configure_render(scene, args, engine_choice)

        # 카메라 피팅(자막 띠 비켜 두기) - v3 는 모션 전 프레임 합집합 포함
        scene.frame_set(args.start_frame)
        bpy.context.view_layer.update()
        frame_numbers = list(range(args.start_frame, args.start_frame + args.frames))
        if args.frame_list:
            wanted = [int(x.strip()) for x in args.frame_list.split(",") if x.strip()]
            frame_numbers = [f for f in wanted if f in frame_numbers] or frame_numbers
        fit = fit_camera(obj_list, rig, cam, preset, frame_numbers, args.width, args.height)
        # v3 초점: 금리 계단~집 사이 지점. fit 이 끝난 카메라 위치에서 중간 프레임 기준으로 계산.
        focus_info = set_focus_distance(cam, scene, focus_point,
                                        frame_numbers[len(frame_numbers) // 2])
        fit["dof"] = dict(cam.data.dof and {
            "use_dof": bool(cam.data.dof.use_dof),
            "aperture_fstop": round(float(cam.data.dof.aperture_fstop), 3),
            "aperture_blades": int(cam.data.dof.aperture_blades),
            "focus_distance": round(float(cam.data.dof.focus_distance), 4),
            "bokeh_max_size": float(args.dof_max_blur),
        })
        fit["dof"].update(focus_info)
        if isinstance(result.get("upgrades_v3"), dict):
            result["upgrades_v3"]["dof"].update({
                "focus_distance": focus_info["focus_distance"],
                "focus_point_world": focus_info["focus_point_world"],
                "focus_frame": focus_info["focus_frame"],
            })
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
