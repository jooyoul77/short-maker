"""럭셔리 모델하우스 세트장 2·3·4호기 (침실 · 욕실/세탁실 · 거실) — 주방 v2 공식 그대로.

Cycles+OptiX · Poly Haven/ambientCG CC0 2K PBR · 실내 HDRI · 광원 3종(morning/afternoon/evening) JSON 스위치.
런처(일반 python):
  python scripts/mbuild_studio_rooms_v1.py assets
  python scripts/mbuild_studio_rooms_v1.py all [--room bedroom|bath|living|all] [--samples 96] [--telegram] [--config cfg.json]
  python scripts/mbuild_studio_rooms_v1.py sheet|video [--room ..] [--light afternoon]
방은 한 개 끝날 때마다 블렌더 서브프로세스가 종료돼 VRAM 이 반환된다.
JSON: {"bedroom": {"tone": natural|gray, "light": morning|afternoon|evening, "props": [...]}, ...}
"""
import json
import math
import os
import random
import sys
from types import SimpleNamespace

try:
    import bpy
    from mathutils import Vector
    INSIDE = True
except ImportError:
    INSIDE = False

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mbuild_apt_kitchen_real_v2 as K  # noqa: E402  (에셋 내려받기·BLENDER 경로 재사용)

BLENDER = K.BLENDER
LED = K.LED_3000K
LIGHTS = K.LIGHTS
ROOMS = {
    "bedroom": r"D:\shorts_preview\studio_bedroom_v1",
    "bath": r"D:\shorts_preview\studio_bath_laundry_v1",
    "living": r"D:\shorts_preview\studio_living_v1",
}
LABEL = {"bedroom": "침실 2호기", "bath": "욕실·세탁실 3호기", "living": "거실·창가 4호기"}
ASSETS = dict(K.ASSETS)
ASSETS.update({"linen": ("ph", "rough_linen"), "fleece": ("ph", "knitted_fleece")})
LIGHTMODES = K.LIGHTMODES
TONES = {
    "natural": dict(wall=(1.0, 0.98, 0.94), fabric=(0.95, 0.92, 0.86), floor=(1.0, 0.95, 0.9), accent=(0.78, 0.74, 0.66)),
    "gray": dict(wall=(0.9, 0.9, 0.92), fabric=(0.6, 0.62, 0.64), floor=(0.8, 0.8, 0.82), accent=(0.35, 0.37, 0.4)),
}


# ───────────────────────── 블렌더 내부 공용 도구 ─────────────────────────
def make_kit(A, sc, L):
    k = SimpleNamespace(sc=sc, L=L, groups={})

    def mat(name, col, rough=0.5, metal=0.0, emit=None, st=0.0, coat=0.0):
        m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
        if coat: b.inputs["Coat Weight"].default_value = coat
        if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = st
        return m

    def glass(name, tint=(0.9, 0.96, 0.97)):
        m = mat(name, tint, 0.02); b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Transmission Weight"].default_value = 1.0; b.inputs["IOR"].default_value = 1.45
        return m

    def pbr(name, key, size_m, tint=(1, 1, 1), rough_mul=1.0, metal=0.0, coat=0.0, normal_str=1.0, sat=1.0, val=1.0):
        mp = A[key]; m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
        tc = nt.nodes.new("ShaderNodeTexCoord"); mapn = nt.nodes.new("ShaderNodeMapping")
        for i in range(3): mapn.inputs["Scale"].default_value[i] = 1.0 / size_m
        nt.links.new(tc.outputs["Object"], mapn.inputs["Vector"])

        def img(path, cs):
            n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(path); n.image.colorspace_settings.name = cs
            n.projection = 'BOX'; n.projection_blend = 0.25; nt.links.new(mapn.outputs["Vector"], n.inputs["Vector"]); return n
        if "color" in mp:
            c = img(mp["color"], "sRGB"); mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'
            mx.inputs["Factor"].default_value = 1.0; mx.inputs["B"].default_value = (*tint, 1)
            hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = sat; hs.inputs["Value"].default_value = val
            nt.links.new(c.outputs["Color"], hs.inputs["Color"]); nt.links.new(hs.outputs["Color"], mx.inputs["A"])
            nt.links.new(mx.outputs["Result"], b.inputs["Base Color"])
        if "rough" in mp:
            r = img(mp["rough"], "Non-Color"); ma = nt.nodes.new("ShaderNodeMath"); ma.operation = 'MULTIPLY'; ma.inputs[1].default_value = rough_mul
            nt.links.new(r.outputs["Color"], ma.inputs[0]); nt.links.new(ma.outputs["Value"], b.inputs["Roughness"])
        if "normal" in mp:
            n = img(mp["normal"], "Non-Color"); nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = normal_str
            nt.links.new(n.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
        if "metal" in mp and metal:
            mt = img(mp["metal"], "Non-Color"); nt.links.new(mt.outputs["Color"], b.inputs["Metallic"])
        elif metal:
            b.inputs["Metallic"].default_value = metal
        if coat: b.inputs["Coat Weight"].default_value = coat
        return m

    def box(loc, size, m, bevel=0.0, grp=None):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = size
        bpy.ops.object.transform_apply(scale=True); o.data.materials.append(m)
        if bevel:
            md = o.modifiers.new("b", "BEVEL"); md.width = min(bevel, min(size) * 0.45); md.segments = 3
        if grp: k.groups.setdefault(grp, []).append(o)
        return o

    def cyl(loc, r, d, m, rot=(0, 0, 0), v=32, grp=None):
        bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d, location=loc, rotation=rot); o = bpy.context.object
        o.data.materials.append(m); [setattr(p, "use_smooth", True) for p in o.data.polygons]
        if grp: k.groups.setdefault(grp, []).append(o)
        return o

    def sph(loc, scale, m):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=1, location=loc); o = bpy.context.object
        o.scale = scale; o.data.materials.append(m); [setattr(p, "use_smooth", True) for p in o.data.polygons]; return o

    def tube(points, r, m):
        cu = bpy.data.curves.new("tube", 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 4
        sp = cu.splines.new('POLY'); sp.points.add(len(points) - 1)
        for p, c in zip(sp.points, points): p.co = (*c, 1)
        o = bpy.data.objects.new("tube", cu); sc.collection.objects.link(o); o.data.materials.append(m); return o

    def light(kind, loc, energy, color=(1, 1, 1), size=None, size_y=None, rot=(0, 0, 0), radius=None):
        ld = bpy.data.lights.new("l", kind); ld.energy = energy; ld.color = color
        if kind == 'AREA':
            ld.shape = 'RECTANGLE'; ld.size = size or 1.0; ld.size_y = size_y or size or 1.0
        if kind == 'POINT': ld.shadow_soft_size = radius or 0.08
        o = bpy.data.objects.new("l", ld); sc.collection.objects.link(o); o.location = loc; o.rotation_euler = rot; return o

    def lamp(loc, r, h, base_m, shade_m, w):
        """간접 조명 스탠드: 받침 + 3000K 발광 갓 + 점광원."""
        x, y, z = loc
        cyl((x, y, z + 0.03), 0.045, 0.06, base_m); cyl((x, y, z + 0.1 + h / 2), r, h, shade_m)
        light('POINT', (x, y, z + 0.1 + h / 2), w, LED, radius=0.06)

    def plant(x, y, scale=1.0):
        cyl((x, y, 0.16 * scale), 0.13 * scale, 0.32 * scale, k.M["pot"])
        for i in range(7):
            a = i * 0.9; r = 0.07 * scale * (i % 3 + 1) / 2
            sph((x + math.cos(a) * r, y + math.sin(a) * r, (0.5 + 0.13 * (i % 4)) * scale), (0.1 * scale, 0.1 * scale, 0.17 * scale), k.M["leaf"])

    k.mat, k.glass, k.pbr, k.box, k.cyl, k.sph, k.tube, k.light, k.lamp, k.plant = mat, glass, pbr, box, cyl, sph, tube, light, lamp, plant
    k.A = A
    return k


def shell(k, X0, X1, Y0, Y1, H, win, wallm, floorm, frame_m, mullions=(), sky_depth=0.8):
    """4면 벽(왼벽에 창 구멍 win=(y0,y1,z0,z1)) + 바닥 + 천장 + 창틀 + 하늘 패널. 벽은 그룹 S/N/W/E."""
    b, cx, cy = k.box, (X0 + X1) / 2, (Y0 + Y1) / 2
    b((cx, cy, -0.025), (X1 - X0 + 0.4, Y1 - Y0 + 0.4, 0.05), floorm)
    b((cx, Y1, H / 2), (X1 - X0 + 0.4, 0.2, H), wallm, grp="N"); b((cx, Y0, H / 2), (X1 - X0 + 0.4, 0.2, H), wallm, grp="S")
    b((X1, cy, H / 2), (0.2, Y1 - Y0, H), wallm, grp="E")
    wy0, wy1, wz0, wz1 = win
    b((X0, (Y0 + wy0) / 2, H / 2), (0.2, wy0 - Y0, H), wallm, grp="W"); b((X0, (wy1 + Y1) / 2, H / 2), (0.2, Y1 - wy1, H), wallm, grp="W")
    if wz0 > 0.02: b((X0, (wy0 + wy1) / 2, wz0 / 2), (0.2, wy1 - wy0, wz0), wallm, grp="W")
    b((X0, (wy0 + wy1) / 2, (wz1 + H) / 2), (0.2, wy1 - wy0, H - wz1), wallm, grp="W")
    ceil = b((cx, cy, H), (X1 - X0 + 0.4, Y1 - Y0 + 0.4, 0.1), wallm); ceil.visible_shadow = False
    zc = (wz0 + wz1) / 2
    for y in (wy0, wy1): b((X0 + 0.03, y, zc), (0.16, 0.06, wz1 - wz0 + 0.06), frame_m, grp="W")
    for z in (wz0, wz1): b((X0 + 0.03, (wy0 + wy1) / 2, z), (0.16, wy1 - wy0 + 0.06, 0.06), frame_m, grp="W")
    for t in mullions: b((X0 + 0.03, wy0 + t * (wy1 - wy0), zc), (0.1, 0.045, wz1 - wz0), frame_m, grp="W")
    L = k.L
    k.sky = b((X0 - sky_depth, (wy0 + wy1) / 2, zc), (0.02, wy1 - wy0 + 0.8, wz1 - wz0 + 0.8), k.mat("sky", (1, 1, 1), 1, emit=L["sky"], st=L["sky_st"]))
    return ceil


def sun_and_world(k, LIGHT, fill_pos, fill_size, fill_e):
    sc, L = k.sc, k.L
    sun = k.light('SUN', (0, 0, 5), L["sun_e"], L["sun_col"]); sun.data.angle = math.radians(2.5)
    sun.rotation_euler = Vector(L["sun_dir"]).normalized().to_track_quat('-Z', 'Y').to_euler()
    k.light('AREA', fill_pos, fill_e if LIGHT != "evening" else fill_e * 0.4, (1.0, 0.95, 0.9), size=fill_size[0], size_y=fill_size[1])
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; wt = sc.world.node_tree
    for n in list(wt.nodes): wt.nodes.remove(n)
    env = wt.nodes.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(k.A["hdri"]["hdri"])
    bg = wt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = L["hdri"]
    wo = wt.nodes.new("ShaderNodeOutputWorld")
    wt.links.new(env.outputs["Color"], bg.inputs["Color"]); wt.links.new(bg.outputs[0], wo.inputs[0])


def common_mats(k, tone):
    A, pbr, mat = k.A, k.pbr, k.mat
    k.M = dict(
        wall=pbr("wall", "wall", 1.2, tint=tone["wall"], normal_str=0.4, sat=0.08, val=2.1),
        floor=pbr("floor", "floor", 1.2, tint=tone["floor"], rough_mul=0.9, coat=0.1),
        oak=pbr("oak", "oak", 0.8, rough_mul=0.9, coat=0.15),
        steel=pbr("steel", "steel", 0.6, metal=1.0, rough_mul=0.9),
        ceramic=pbr("ceramic", "ceramic", 1.0, rough_mul=0.45, coat=0.35, normal_str=0.3, sat=0.12, val=1.5),
        porcelain=pbr("porcelain", "porcelain", 1.2, rough_mul=0.5, coat=0.3, sat=0.3, val=1.2),
        linen=pbr("linen", "linen", 0.5, tint=tone["fabric"], rough_mul=1.0, normal_str=0.8, sat=0.12, val=1.5),
        linen2=pbr("linen2", "linen", 0.5, tint=tone["accent"], normal_str=0.8, sat=0.25, val=1.2),
        fleece=pbr("fleece", "fleece", 0.7, tint=(0.95, 0.92, 0.86), normal_str=1.0, sat=0.4, val=1.4),
        frame=mat("frame", (0.93, 0.93, 0.92), 0.4), white=mat("white", (0.95, 0.95, 0.93), 0.35, coat=0.2),
        black=mat("black", (0.03, 0.03, 0.035), 0.3), gap=mat("gap", (0.05, 0.05, 0.05), 0.9),
        led=mat("led", (1, 1, 1), 1, emit=LED, st=k.L["led_st"]), shade=mat("shade", (1, 1, 1), 0.9, emit=LED, st=k.L["pend"]),
        mirror=mat("mirror", (0.92, 0.93, 0.95), 0.02, 1.0), tv=mat("tv", (0.01, 0.01, 0.012), 0.04, coat=0.9),
        pot=mat("pot", (0.85, 0.82, 0.76), 0.5), leaf=mat("leaf", (0.2, 0.42, 0.14), 0.5),
        sheer=mat("sheer", (0.97, 0.96, 0.93), 0.9), glass=k.glass("glass"),
    )


# ───────────────────────── 방 1: 침실 ─────────────────────────
def room_bedroom(k, LIGHT, tone, props):
    M, b, cyl, sph = k.M, k.box, k.cyl, k.sph; L = k.L
    X0, X1, Y0, Y1, H = -2.6, 2.6, -2.6, 2.6, 2.6
    shell(k, X0, X1, Y0, Y1, H, (-1.0, 1.6, 0.35, 2.3), M["wall"], M["floor"], M["frame"], mullions=(0.5,))
    bx = 0.4
    b((bx, 1.45, 0.17), (1.75, 2.1, 0.22), M["oak"], 0.01)
    b((bx, 2.47, 0.85), (2.2, 0.06, 1.0), M["oak"], 0.005)
    for i in range(9): b((bx - 1.0 + i * 0.25, 2.43, 0.85), (0.03, 0.03, 0.98), M["gap"])      # 슬랫 그림자 틈
    b((bx, 2.4, 0.78), (1.9, 0.08, 0.7), M["linen"], 0.03)
    b((bx, 1.45, 0.40), (1.65, 2.0, 0.22), M["white"], 0.06)
    b((bx, 1.1, 0.53), (1.7, 1.5, 0.1), M["linen"], 0.04)
    b((bx, 0.55, 0.6), (1.72, 0.32, 0.07), M["linen2"], 0.03)
    for px in (bx - 0.45, bx + 0.45): b((px, 2.15, 0.6), (0.62, 0.36, 0.14), M["white"], 0.06)
    b((bx, 0.95, 0.008), (3.0, 2.4, 0.016), M["fleece"], 0.004)
    b((bx, 0.0, 0.22), (1.5, 0.42, 0.44), M["linen2"], 0.05)
    for nx in (bx - 1.15, bx + 1.15):
        b((nx, 2.3, 0.23), (0.45, 0.42, 0.46), M["oak"], 0.006); b((nx, 2.08, 0.3), (0.012, 0.01, 0.3), M["gap"])
        k.lamp((nx, 2.3, 0.46), 0.11, 0.2, M["black"], M["shade"], L["lamp_w"])
    if "dresser" in props:
        b((0.8, -2.3, 0.4), (1.6, 0.45, 0.8), M["oak"], 0.006)
        for i in range(3): b((0.8, -2.07, 0.2 + i * 0.27), (1.5, 0.01, 0.01), M["gap"])
        cyl((0.8, -2.5, 1.5), 0.46, 0.015, M["oak"], rot=(math.pi / 2, 0, 0)); cyl((0.8, -2.48, 1.5), 0.42, 0.02, M["mirror"], rot=(math.pi / 2, 0, 0))
        cyl((0.4, -2.3, 0.9), 0.05, 0.2, M["pot"])
    b((2.22, 0.3, 1.15), (0.55, 2.4, 2.3), M["white"], 0.006, grp="E")
    for i in range(5):
        y = -0.9 + i * 0.6 + 0.0
        b((1.94, y, 1.15), (0.01, 0.012, 2.2), M["gap"], grp="E"); b((1.93, y + 0.07, 1.1), (0.012, 0.02, 0.35), M["steel"], grp="E")
    for y in (-1.35, 1.95):                                     # 쉬어 커튼 + 봉
        b((-2.4, y, 1.3), (0.035, 0.45, 2.3), M["sheer"])
    cyl((-2.4, 0.3, 2.45), 0.012, 3.6, M["steel"], rot=(math.pi / 2, 0, 0))
    b((-1.85, 2.0, 0.22), (0.75, 0.75, 0.44), M["linen2"], 0.07); b((-2.2, 2.0, 0.58), (0.14, 0.75, 0.55), M["linen2"], 0.06)
    b((-1.85, 2.0, 0.5), (0.65, 0.65, 0.1), M["linen"], 0.05)
    if "plant" in props: k.plant(-2.2, -2.1, 1.3)
    # 3000K 간접등: 헤드보드 위 코브
    b((bx, 2.35, 2.4), (2.6, 0.04, 0.02), M["led"])
    k.light('AREA', (bx, 2.25, 2.38), L["led_e"], LED, size=2.6, size_y=0.3, rot=(math.pi / 2, 0, 0))
    b((bx, -0.4, 0.015), (2.6, 0.02, 0.012), M["led"])
    sun_and_world(k, "bed", (0, 0, 2.45), (3.4, 2.4), 90 if L["pend"] < 10 else 90)
    return dict(
        views=[("1_bed", "S", (0.0, -2.45, 1.35), (0.4, 2.6, 0.8), 20), ("2_window", "E", (2.45, 0.3, 1.35), (-2.6, 0.3, 1.1), 20),
               ("3_wardrobe", "W", (-2.45, 0.0, 1.35), (2.6, 0.3, 1.1), 20), ("4_dresser", "N", (0.4, 2.45, 1.4), (0.6, -2.6, 1.1), 20)],
        path=((-0.8, -2.4, 1.5), (0.7, -0.4, 1.25), (0.4, 2.6, 0.9), (0.4, 1.7, 0.7), 24, 34))


# ───────────────────────── 방 2: 욕실·세탁실 ─────────────────────────
def room_bath(k, LIGHT, tone, props):
    M, b, cyl, sph = k.M, k.box, k.cyl, k.sph; L = k.L
    X0, X1, Y0, Y1, H = -2.0, 2.0, -2.2, 2.2, 2.5
    tile = k.pbr("tile", "porcelain", 1.2, tint=(0.97, 0.96, 0.93), rough_mul=0.5, coat=0.3, sat=0.3, val=1.2)
    ftile = k.pbr("ftile", "ceramic", 0.9, tint=(0.62, 0.62, 0.64), rough_mul=0.6, coat=0.25, normal_str=0.2, sat=0.1, val=1.0)
    shell(k, X0, X1, Y0, Y1, H, (0.5, 1.9, 1.85, 2.35), tile, ftile, M["black"])
    # 워시타워(세탁기 + 건조기) + 옆 선반 공간
    for i, z in enumerate((0.43, 1.30)):
        b((-1.4, 1.74, z), (0.64, 0.66, 0.84), M["white"], 0.012)
        cyl((-1.4, 1.40, z + 0.02), 0.2, 0.02, M["black"], rot=(math.pi / 2, 0, 0)); cyl((-1.4, 1.385, z + 0.02), 0.15, 0.02, M["glass"], rot=(math.pi / 2, 0, 0))
        b((-1.4, 1.405, z + 0.33), (0.5, 0.01, 0.07), M["black"])
    b((-1.4, 1.74, 0.87), (0.66, 0.68, 0.02), M["gap"])
    for z in (0.8, 1.3, 1.8): b((-0.55, 2.0, z), (0.5, 0.3, 0.035), M["oak"], 0.004)
    for z, c in ((0.83, (0.9, 0.88, 0.82)), (1.33, (0.7, 0.75, 0.78))): b((-0.55, 2.0, z + 0.09), (0.34, 0.24, 0.14), k.mat("tw", c, 0.9), 0.04)
    b((-0.55, 2.0, 0.2), (0.4, 0.4, 0.38), M["linen2"], 0.04)                             # 세탁 바구니
    # 샤워부스: 유리 파티션 + 블랙 프레임
    b((1.25, 1.55, 0.012), (1.5, 1.3, 0.025), ftile)
    b((0.5, 1.55, 1.0), (0.012, 1.3, 2.0), M["glass"]); b((1.25, 0.9, 1.0), (1.5, 0.012, 2.0), M["glass"])
    for x, y, sx, sy, sz, z in ((0.5, 0.9, 0.03, 0.03, 2.0, 1.0), (0.5, 2.18, 0.03, 0.03, 2.0, 1.0), (1.98, 0.9, 0.03, 0.03, 2.0, 1.0),
                                (0.5, 1.55, 0.03, 1.3, 0.03, 2.0), (1.25, 0.9, 1.5, 0.03, 0.03, 2.0), (1.25, 0.9, 1.5, 0.03, 0.03, 0.01)):
        b((x, y, z), (sx, sy, sz), M["black"])
    b((1.3, 0.9, 1.1), (0.012, 0.03, 0.4), M["black"]) if False else None
    cyl((1.6, 2.1, 2.0), 0.012, 0.3, M["steel"], rot=(math.pi / 2, 0, 0)); cyl((1.6, 1.95, 2.0), 0.13, 0.02, M["steel"], rot=(0.3, 0, 0))
    cyl((1.6, 2.12, 1.1), 0.012, 1.8, M["steel"]); b((1.3, 2.12, 1.1), (0.14, 0.01, 0.2), M["steel"])
    cyl((1.25, 1.7, 0.03), 0.045, 0.01, M["steel"])                                       # 배수구
    # 세면대 + 3000K 거울등
    b((-1.65, -0.3, 0.4), (0.5, 1.3, 0.8), M["oak"], 0.006)
    b((-1.65, -0.3, 0.82), (0.54, 1.34, 0.04), M["ceramic"], 0.004)
    cyl((-1.65, -0.3, 0.86), 0.24, 0.05, M["white"]); cyl((-1.65, -0.3, 0.885), 0.19, 0.02, M["gap"])
    k.tube([(-1.82, -0.3, 0.86), (-1.82, -0.3, 1.05), (-1.74, -0.3, 1.08), (-1.68, -0.3, 1.0)], 0.011, M["steel"])
    for i in range(3): b((-1.4, -0.3 - 0.4 + i * 0.4, 0.4), (0.01, 0.01, 0.74), M["gap"])
    b((-1.94, -0.3, 1.55), (0.015, 1.05, 0.85), M["mirror"])
    for y, z, sy, sz in ((-0.3, 2.0, 1.15, 0.025), (-0.3, 1.1, 1.15, 0.025), (-0.85, 1.55, 0.025, 0.9), (0.25, 1.55, 0.025, 0.9)):
        b((-1.93, y, z), (0.01, sy, sz), M["led"])
    k.light('AREA', (-1.75, -0.3, 1.55), L["led_e"] * 0.7, LED, size=1.0, size_y=0.8, rot=(0, -math.pi / 2, 0))
    # 변기·수건걸이
    b((1.55, -1.3, 0.2), (0.7, 0.4, 0.4), M["ceramic"], 0.08); b((1.8, -1.3, 0.55), (0.2, 0.42, 0.6), M["ceramic"], 0.03)
    cyl((1.8, -1.3, 0.87), 0.025, 0.04, M["steel"])
    for z in (1.15, 1.45): cyl((1.88, -0.1, z), 0.01, 0.7, M["steel"], rot=(math.pi / 2, 0, 0))
    b((1.86, -0.1, 1.0), (0.04, 0.4, 0.5), M["linen"], 0.01); b((1.86, 0.0, 1.3), (0.04, 0.4, 0.3), M["linen2"], 0.01)
    if "plant" in props: k.plant(1.4, -1.9, 0.8)
    sun_and_world(k, "bath", (0.0, 0.0, 2.35), (2.6, 2.6), 60)
    return dict(
        views=[("1_tower", "S", (0.3, -2.1, 1.35), (-0.9, 2.2, 1.0), 20), ("2_vanity", "E", (1.9, 0.5, 1.35), (-2.0, -0.3, 1.2), 20),
               ("3_shower", "W", (-1.9, -0.4, 1.35), (1.9, 1.4, 1.1), 20), ("4_entry", "N", (0.0, 2.1, 1.4), (0.2, -2.2, 0.9), 20)],
        path=((0.6, -2.0, 1.5), (0.0, -0.5, 1.4), (0.3, 2.0, 1.1), (-0.9, 1.8, 1.0), 22, 32))


# ───────────────────────── 방 3: 거실·창가 ─────────────────────────
def room_living(k, LIGHT, tone, props):
    M, b, cyl, sph = k.M, k.box, k.cyl, k.sph; L = k.L
    X0, X1, Y0, Y1, H = -3.2, 3.2, -2.8, 2.8, 2.6
    shell(k, X0, X1, Y0, Y1, H, (-2.0, 2.1, 0.05, 2.45), M["wall"], M["floor"], M["black"], mullions=(0.25, 0.5, 0.75))
    # 창가 벤치(코지 공용) + 쿠션·식물
    b((-2.8, 0.05, 0.2), (0.5, 3.4, 0.4), M["oak"], 0.008, grp="W"); b((-2.8, 0.05, 0.45), (0.46, 3.3, 0.1), M["linen2"], 0.04, grp="W")
    for y, c in ((-1.2, "linen"), (1.3, "linen")): b((-2.95, y, 0.65), (0.14, 0.45, 0.35), M[c], 0.05, grp="W")
    b((-2.75, 0.2, 0.55), (0.5, 0.8, 0.06), M["fleece"], 0.03, grp="W")                    # 담요
    # 소파 (+X 의 TV 월을 바라봄)
    sx, sy = -0.7, 0.3
    b((sx, sy, 0.22), (0.95, 2.7, 0.28), M["linen"], 0.03); b((sx - 0.4, sy, 0.55), (0.18, 2.7, 0.5), M["linen"], 0.05)
    for y in (sy - 1.37, sy + 1.37): b((sx, y, 0.4), (0.95, 0.18, 0.5), M["linen"], 0.05)
    for i in range(3):
        y = sy + (i - 1) * 0.78
        b((sx + 0.05, y, 0.44), (0.72, 0.74, 0.14), M["linen"], 0.05); b((sx - 0.25, y, 0.68), (0.2, 0.72, 0.4), M["linen"], 0.07)
    b((sx, sy - 0.95, 0.66), (0.2, 0.45, 0.4), M["linen2"], 0.07); b((sx, sy + 0.95, 0.66), (0.2, 0.45, 0.4), M["fleece"], 0.07)
    for y in (sy - 1.15, sy + 1.15): cyl((sx, y, 0.04), 0.03, 0.08, M["black"])
    b((1.2, 0.3, 0.008), (3.4, 2.6, 0.016), M["fleece"], 0.004)                              # 러그
    cyl((1.2, 0.3, 0.36), 0.5, 0.04, M["oak"]); cyl((1.2, 0.3, 0.18), 0.08, 0.34, M["black"]); cyl((1.2, 0.3, 0.02), 0.28, 0.03, M["black"])
    cyl((1.15, 0.2, 0.4), 0.05, 0.1, M["pot"])
    # TV 월: 오크 패널 + TV + 미디어 콘솔 + 코브등
    b((3.07, 0.3, 1.3), (0.06, 4.0, 2.6), M["oak"], grp="E")
    b((3.0, 0.3, 1.4), (0.04, 1.7, 0.96), M["tv"], 0.004, grp="E")
    b((2.85, 0.3, 0.25), (0.42, 2.8, 0.4), M["white"], 0.006, grp="E")
    for i in range(5): b((2.63, -0.9 + i * 0.6, 0.25), (0.01, 0.012, 0.36), M["gap"], grp="E")
    b((2.95, 0.3, 0.06), (0.02, 2.7, 0.012), M["led"], grp="E"); b((2.97, 0.3, 2.45), (0.03, 3.6, 0.02), M["led"], grp="E")
    k.light('AREA', (2.9, 0.3, 2.4), L["led_e"] * 1.2, LED, size=0.25, size_y=3.6)
    # 책장(북벽) · 사이드보드(남벽)
    b((1.3, 2.62, 1.0), (2.2, 0.3, 2.0), M["oak"], 0.004, grp="N")
    for i in range(5): b((1.3, 2.5, 0.05 + i * 0.5), (2.1, 0.28, 0.03), M["oak"], grp="N")
    random.seed(5)
    for sh in range(4):
        x = 0.3
        while x < 2.25:
            w = random.uniform(0.03, 0.07); h = random.uniform(0.22, 0.4)
            if random.random() < 0.82:
                b((x, 2.55, 0.07 + sh * 0.5 + h / 2), (w, 0.2, h), k.mat("bk", random.choice([(0.8, 0.75, 0.66), (0.3, 0.38, 0.45), (0.85, 0.82, 0.78), (0.55, 0.4, 0.3)]), 0.6), grp="N")
            x += w + 0.01
    b((0.6, -2.55, 0.35), (1.9, 0.4, 0.7), M["oak"], 0.006, grp="S")
    for c, (x, w, h) in enumerate(((-0.3, 0.6, 0.8), (0.55, 0.6, 0.8), (1.4, 0.6, 0.8))):
        b((x + 0.3, -2.68, 1.5), (w, 0.03, h), M["oak"], 0.004, grp="S"); b((x + 0.3, -2.665, 1.5), (w - 0.08, 0.01, h - 0.08), M["linen"], grp="S")
    if "plant" in props:
        k.plant(-2.4, -2.3, 1.7); k.plant(2.6, 2.2, 1.4)
    # 플로어 스탠드 3000K
    cyl((-1.3, -1.7, 0.75), 0.012, 1.5, M["black"]); cyl((-1.3, -1.7, 0.02), 0.15, 0.03, M["black"])
    cyl((-1.3, -1.7, 1.6), 0.2, 0.28, M["shade"]); k.light('POINT', (-1.3, -1.7, 1.6), L["lamp_w"] * 1.5, LED, radius=0.1)
    sun_and_world(k, "living", (0.2, 0.2, 2.45), (4.0, 3.0), 110)
    return dict(
        views=[("1_sofa_tv", "W", (-3.0, -0.2, 1.35), (3.2, 0.3, 1.1), 20), ("2_window", "E", (3.0, 0.0, 1.4), (-3.2, 0.1, 1.2), 20),
               ("3_shelf", "S", (-0.5, -2.7, 1.4), (1.3, 2.8, 1.1), 20), ("4_entry", "N", (0.5, 2.7, 1.4), (0.3, -2.8, 1.0), 20)],
        path=((-2.5, -2.4, 1.5), (-1.3, -0.9, 1.2), (1.8, 0.8, 0.9), (3.1, 0.3, 1.2), 24, 34))


BUILDERS = {"bedroom": room_bedroom, "bath": room_bath, "living": room_living}


def build(cfg, room, MODE, OUT, SAMPLES, LIGHT):
    rc = cfg[room]; tone = TONES[rc.get("tone", "natural")]; props = rc.get("props", ["dresser", "plant"])
    res = cfg.get("res", [1080, 1920]); L = dict(LIGHTMODES[LIGHT]); L["lamp_w"] = {"morning": 6, "afternoon": 15, "evening": 90}[LIGHT]
    os.makedirs(OUT, exist_ok=True); random.seed(11)
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    k = make_kit(cfg["assets"], sc, L); common_mats(k, tone)
    info = BUILDERS[room](k, LIGHT, tone, props)
    sc.render.engine = 'CYCLES'; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 10
    sc.cycles.device = 'CPU'
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
            if gp:
                for x in pr.devices: x.use = (x.type == t)
                sc.cycles.device = 'GPU'; print("GPU", t); break
    except Exception as e:
        print("gpu err", e)
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'; sc.view_settings.exposure = L["exposure"]
    cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co

    def aim(pos, tgt, lens):
        cam.lens = lens; co.location = pos; co.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()

    if MODE == "sheet":
        sc.render.resolution_x, sc.render.resolution_y = 960, 540
        for name, hide, pos, tgt, lens in info["views"]:
            for g, objs in k.groups.items():
                for o in objs: o.hide_render = (g == hide)
            if hide == "W": k.sky.hide_render = True
            else: k.sky.hide_render = False
            aim(pos, tgt, lens); sc.render.filepath = os.path.join(OUT, f"{LIGHT}_{name}.png"); bpy.ops.render.render(write_still=True)
    else:
        sc.render.resolution_x, sc.render.resolution_y = res
        for o in k.groups.get("S", []): o.hide_render = True           # 카메라 뒤 벽만 숨김(경로가 앞쪽에서 시작)
        FPS, SEC = 24, 8; n = FPS * SEC; sc.frame_start, sc.frame_end = 1, n; sc.render.fps = FPS
        p0, p1, t0, t1, l0, l1 = [Vector(v) if isinstance(v, tuple) else v for v in info["path"]]
        for f in range(1, n + 1):
            u = (f - 1) / (n - 1); u = u * u * (3 - 2 * u)
            aim(p0.lerp(p1, u), t0.lerp(t1, u), l0 + (l1 - l0) * u)
            co.keyframe_insert("location", frame=f); co.keyframe_insert("rotation_euler", frame=f); cam.keyframe_insert("lens", frame=f)
        sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = os.path.join(OUT, "f_")
        bpy.ops.render.render(animation=True)


# ───────────────────────── 런처 ─────────────────────────
def launcher(argv):
    import shutil
    import subprocess
    mode = argv[0]
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 96
    tele = "--telegram" in argv
    cfgp = argv[argv.index("--config") + 1] if "--config" in argv else os.path.join(HERE, "configs", "studio_rooms_v1.json")
    cfg = json.load(open(cfgp, encoding="utf-8"))
    rooms = argv[argv.index("--room") + 1] if "--room" in argv else "all"
    rooms = list(ROOMS) if rooms == "all" else rooms.split(",")
    K.ASSETS = ASSETS
    cfg["assets"] = K.fetch_assets()
    if mode == "assets":
        return 0
    status = 0
    for room in rooms:
        OUTROOT = ROOMS[room]; os.makedirs(OUTROOT, exist_ok=True)
        run_cfg = os.path.join(OUTROOT, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
        vlight = argv[argv.index("--light") + 1] if "--light" in argv else cfg[room].get("light", "afternoon")
        outs = []

        def run(m, out, s, light):
            r = subprocess.run([BLENDER, "-b", "-P", os.path.abspath(__file__), "--", run_cfg, room, m, out, str(s), light], capture_output=True, text=True)
            print(r.stdout[-400:], r.stderr[-600:])
            return r.returncode == 0 and "Error" not in r.stdout[-3000:]

        if mode in ("sheet", "all"):
            d = os.path.join(OUTROOT, "_tmp_sheet"); shutil.rmtree(d, ignore_errors=True)
            if all(run("sheet", d, samples, lt) for lt in LIGHTS):
                from PIL import Image, ImageDraw, ImageFont
                W, Hh = 960, 540; names = sorted({f.split("_", 1)[1] for f in os.listdir(d)})
                im = Image.new("RGB", (W * 3, Hh * len(names)), (20, 20, 20)); dr = ImageDraw.Draw(im)
                try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 32)
                except Exception: ft = ImageFont.load_default()
                lab = {"morning": "MORNING 아침", "afternoon": "AFTERNOON 오후", "evening": "EVENING 저녁 3000K"}
                for c, lt in enumerate(LIGHTS):
                    for r_, nm in enumerate(names):
                        im.paste(Image.open(os.path.join(d, f"{lt}_{nm}")).convert("RGB"), (c * W, r_ * Hh))
                        dr.text((c * W + 14, r_ * Hh + 10), f"{lab[lt]} · {nm[:-4]}", font=ft, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
                sheet = os.path.join(OUTROOT, "light3_compare_sheet.png"); im.save(sheet); outs.append(sheet); shutil.rmtree(d, ignore_errors=True)
            else:
                status = 1
        if mode in ("video", "all"):
            d = os.path.join(OUTROOT, "_tmp_video"); shutil.rmtree(d, ignore_errors=True)
            if run("video", d, max(32, samples // 2), vlight):
                mp4 = os.path.join(OUTROOT, f"{os.path.basename(OUTROOT)}_move_{vlight}_8s.mp4")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24", "-i", os.path.join(d, "f_%04d.png"),
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", mp4])
                outs.append(mp4); shutil.rmtree(d, ignore_errors=True)
            else:
                status = 1
        print("OUT", room, outs)   # 블렌더는 -b 서브프로세스라 종료 시 VRAM 자동 반환
        if tele and outs:
            sys.path.insert(0, os.path.join(HERE, "..", "tools")); import telegram_notify as tn
            for p in outs:
                if p.endswith(".mp4"): tn.send_video(p, LABEL[room] + " " + os.path.basename(p))
            tn.send_text(f"{LABEL[room]} 완료: " + ", ".join(os.path.basename(p) for p in outs) + " → " + OUTROOT)
    return status


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        build(json.load(open(a[0], encoding="utf-8")), a[1], a[2], a[3], int(a[4]), a[5])
    else:
        sys.exit(launcher(sys.argv[1:] or ["all"]))
