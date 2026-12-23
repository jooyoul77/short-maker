"""오리지널 다크 판타지(고딕 성당) 3D 10초 파일럿 — "한 골목 60m" 편법, Cycles+OptiX.
100% 오리지널 형상(기존 게임 명칭·로고·캐릭터 복제 없음). 에셋: assets/cc0_dark_fantasy_pbr/ (CC0 2K PBR 5종) 만 사용.

런처(일반 python):
  python scripts/mbuild_dark_fantasy_pilot.py test                 # 960x540 빠른 시험 1장
  python scripts/mbuild_dark_fantasy_pilot.py all [--hs 320] [--ss 128] [--vs 64] [--telegram]
  python scripts/mbuild_dark_fantasy_pilot.py hero|sheet|video
블렌더 내부(자동 호출): blender -b -P 이파일 -- MODE OUTDIR SAMPLES
결과: D:\\shorts_preview\\dark_fantasy_pilot\\ (still_hero.png, sheet_4way.jpg, dark_fantasy_10s.mp4)
"""
import math
import os
import random
import shutil
import subprocess
import sys

try:
    import bpy
    import bmesh
    from mathutils import Vector, Matrix
    INSIDE = True
except ImportError:
    INSIDE = False

BLENDER = r"D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
PBR = os.path.join(ROOT, "assets", "cc0_dark_fantasy_pbr")
OUT = r"D:\shorts_preview\dark_fantasy_pilot"
FPS, NFR = 30, 300
CANDLE_2200K = (1.0, 0.56, 0.20)
MOON = (0.55, 0.70, 1.0)

# 재질: 키 -> (폴더, 타일 m, 틴트, 거칠기 배수, 금속, 이끼, 젖음)
MATS = {
    "stone": ("cracked_stone", 3.0, (0.50, 0.55, 0.66), 0.75, False, True, False),
    "floor": ("dark_ground", 2.5, (0.45, 0.47, 0.55), 0.8, False, False, True),
    "iron": ("rusted_iron", 1.0, (1.0, 0.9, 0.85), 1.0, True, False, False),
    "wood": ("charred_wood", 1.5, (0.9, 0.85, 0.8), 1.0, False, False, False),
    "leather": ("worn_leather", 1.2, (0.55, 0.1, 0.09), 1.0, False, False, False),
}


# ---------------------------------------------------------------- 재질
def tex(nt, path, nc, uv):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path, check_existing=True)
    n.image.colorspace_settings.name = "Non-Color" if nc else "sRGB"
    n.interpolation = "Smart"
    nt.links.new(uv.outputs[0], n.inputs[0])
    return n


def mk_mat(key):
    folder, tile, tint, rmul, metal, moss, wet = MATS[key]
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bs.outputs[0], out.inputs[0])
    uv = nt.nodes.new("ShaderNodeUVMap")
    d = os.path.join(PBR, folder)
    alb = tex(nt, os.path.join(d, "albedo_2k.jpg"), False, uv)
    rou = tex(nt, os.path.join(d, "roughness_2k.jpg"), True, uv)
    nor = tex(nt, os.path.join(d, "normal_gl_2k.jpg"), True, uv)
    arm = tex(nt, os.path.join(d, "arm_2k.jpg"), True, uv)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(arm.outputs[0], sep.inputs[0])

    def mix(a, b, fac, mode="MIX"):
        x = nt.nodes.new("ShaderNodeMix")
        x.data_type = "RGBA"
        x.blend_type = mode
        if isinstance(fac, (int, float)):
            x.inputs[0].default_value = fac
        else:
            nt.links.new(fac, x.inputs[0])
        for idx, v in ((6, a), (7, b)):
            if isinstance(v, (tuple, list)):
                x.inputs[idx].default_value = (*v, 1.0)
            else:
                nt.links.new(v, x.inputs[idx])
        return x.outputs[2]

    col = mix(alb.outputs[0], tint, 1.0, "MULTIPLY")
    col = mix(col, sep.outputs[0], 0.55, "MULTIPLY")       # AO
    rn = nt.nodes.new("ShaderNodeMath")
    rn.operation = "MULTIPLY"
    rn.inputs[1].default_value = rmul
    nt.links.new(rou.outputs[0], rn.inputs[0])
    rough = rn.outputs[0]
    pos = nt.nodes.new("ShaderNodeNewGeometry")
    xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(pos.outputs["Position"], xyz.inputs[0])
    if moss:
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 1.7
        nz.inputs["Detail"].default_value = 8
        nt.links.new(pos.outputs["Position"], nz.inputs["Vector"])
        g = nt.nodes.new("ShaderNodeMath")          # 아래쪽일수록 이끼
        g.operation = "SUBTRACT"
        g.inputs[0].default_value = 1.0
        nt.links.new(xyz.outputs["Z"], g.inputs[1])
        g2 = nt.nodes.new("ShaderNodeMath")
        g2.operation = "MULTIPLY"
        g2.inputs[1].default_value = 0.5
        nt.links.new(g.outputs[0], g2.inputs[0])
        g3 = nt.nodes.new("ShaderNodeMath")
        g3.operation = "ADD"
        nt.links.new(g2.outputs[0], g3.inputs[0])
        nt.links.new(nz.outputs[0], g3.inputs[1])
        g3.inputs[1].default_value = 0.0
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.80
        ramp.color_ramp.elements[1].position = 0.95
        nt.links.new(g3.outputs[0], ramp.inputs[0])
        col = mix(col, (0.035, 0.08, 0.018), ramp.outputs[0], "MIX")
        mr = nt.nodes.new("ShaderNodeMix")
        mr.data_type = "FLOAT"
        nt.links.new(ramp.outputs[0], mr.inputs[0])
        nt.links.new(rough, mr.inputs[2])
        mr.inputs[3].default_value = 0.92
        rough = mr.outputs[0]
    if wet:                                           # 젖은 바닥: 웅덩이(거울) 패치
        nz2 = nt.nodes.new("ShaderNodeTexNoise")
        nz2.inputs["Scale"].default_value = 0.55
        nz2.inputs["Detail"].default_value = 4
        nt.links.new(pos.outputs["Position"], nz2.inputs["Vector"])
        r2 = nt.nodes.new("ShaderNodeValToRGB")
        r2.color_ramp.elements[0].position = 0.50
        r2.color_ramp.elements[1].position = 0.56
        nt.links.new(nz2.outputs[0], r2.inputs[0])
        mw = nt.nodes.new("ShaderNodeMix")
        mw.data_type = "FLOAT"
        nt.links.new(r2.outputs[0], mw.inputs[0])
        nt.links.new(rough, mw.inputs[2])
        mw.inputs[3].default_value = 0.035
        rough = mw.outputs[0]
        col = mix(col, (0.0, 0.0, 0.0), r2.outputs[0], "MIX") if False else col
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 1.2
    nt.links.new(nor.outputs[0], nm.inputs["Color"])
    nt.links.new(col, bs.inputs["Base Color"])
    nt.links.new(rough, bs.inputs["Roughness"])
    nt.links.new(nm.outputs[0], bs.inputs["Normal"])
    if metal:
        nt.links.new(sep.outputs[2], bs.inputs["Metallic"])
    return m


def emis_mat(name, color, strength):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1)
    e.inputs["Strength"].default_value = strength
    nt.links.new(e.outputs[0], out.inputs[0])
    return m


# ---------------------------------------------------------------- 형상 누적(재질별 bmesh, 월드좌표)
class Geo:
    def __init__(self):
        self.bm = {k: bmesh.new() for k in MATS}
        self.em = {}

    def _xf(self, bm, verts, c, sc, rx=0.0, rz=0.0):
        mat = Matrix.Translation(c) @ Matrix.Rotation(rz, 4, "Z") @ Matrix.Rotation(rx, 4, "X") @ Matrix.Diagonal((*sc, 1.0))
        bmesh.ops.transform(bm, matrix=mat, verts=verts)

    def box(self, k, c, s, rx=0.0, rz=0.0):
        bm = self.bm[k]
        r = bmesh.ops.create_cube(bm, size=1.0)
        self._xf(bm, r["verts"], Vector(c), s, rx, rz)

    def cyl(self, k, c, r1, r2, h, seg=14):
        bm = self.bm[k]
        r = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h)
        self._xf(bm, r["verts"], Vector(c), (1, 1, 1))

    def ebm(self, name):
        if name not in self.em:
            self.em[name] = bmesh.new()
        return self.em[name]

    def ico(self, name, c, s):
        bm = self.ebm(name)
        r = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        self._xf(bm, r["verts"], Vector(c), s)

    def poly(self, name, pts3):
        bm = self.ebm(name)
        vs = [bm.verts.new(p) for p in pts3]
        bm.faces.new(vs)

    def arch(self, k, axis, fixed, a, b, springz, th=0.55, depth=0.7, n=10):
        """뾰족(고딕) 아치 띠. axis 'x': y=fixed 에서 x 로 a..b, axis 'y': x=fixed 에서 y 로 a..b."""
        lo, hi = min(a, b), max(a, b)
        R = hi - lo
        st = []
        for i in range(n + 1):
            t = math.pi - (math.pi / 3) * i / n          # 왼쪽 호: 180°→120°
            st.append((hi, t))
        for i in range(n + 1):
            t = math.pi / 3 - (math.pi / 3) * i / n      # 오른쪽 호: 60°→0°
            st.append((lo, t))
        bm = self.bm[k]
        rows = []

        def w(u, z, dd):
            return (u, fixed + dd, z) if axis == "y" else (fixed + dd, u, z)  # placeholder, remapped below

        for cu, t in st:
            ring = []
            for rr, dd in ((R - th / 2, -depth / 2), (R + th / 2, -depth / 2), (R + th / 2, depth / 2), (R - th / 2, depth / 2)):
                u = cu + rr * math.cos(t)
                z = springz + rr * math.sin(t)
                if axis == "x":
                    p = (u, fixed + dd, z)
                else:
                    p = (fixed + dd, u, z)
                ring.append(bm.verts.new(p))
            rows.append(ring)
        for r0, r1 in zip(rows[:-1], rows[1:]):
            for j in range(4):
                bm.faces.new((r0[j], r0[(j + 1) % 4], r1[(j + 1) % 4], r1[j]))
        bm.faces.new(rows[0])
        bm.faces.new(rows[-1][::-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])

    def window(self, name, plane, fixed, cu, w, z0, z1, flip=1.0):
        """랜싯 창 발광 면. plane 'x': x=fixed 평면(중심 y=cu), 'y': y=fixed 평면(중심 x=cu)."""
        R = w
        pts = [(-w / 2, z0), (w / 2, z0), (w / 2, z1)]
        for i in range(1, 9):
            t = math.pi / 3 * (1 - i / 8.0)
            pts.append((-w / 2 + R * math.cos(t), z1 + R * math.sin(t)))
        for i in range(0, 9):
            t = math.pi - math.pi / 3 * (i / 8.0) * 1.0
            t = math.pi - math.pi / 3 * (1 - i / 8.0)
            pts.append((w / 2 + R * math.cos(t), z1 + R * math.sin(t)))
        pts.append((-w / 2, z1))
        p3 = []
        for u, z in pts:
            p3.append((fixed, cu + u, z) if plane == "x" else (cu + u, fixed, z))
        self.poly(name, p3)

    def finish(self, mats, emats):
        objs = []
        for k, bm in self.bm.items():
            if not bm.verts:
                continue
            tile = MATS[k][1]
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
            uvl = bm.loops.layers.uv.new("UVMap")
            for f in bm.faces:
                nrm = f.normal
                ax = max(range(3), key=lambda i: abs(nrm[i]))
                for lp in f.loops:
                    p = lp.vert.co
                    uvc = {0: (p.y, p.z), 1: (p.x, p.z), 2: (p.x, p.y)}[ax]
                    lp[uvl].uv = (uvc[0] / tile, uvc[1] / tile)
            me = bpy.data.meshes.new(k)
            bm.to_mesh(me)
            bm.free()
            o = bpy.data.objects.new(k, me)
            bpy.context.scene.collection.objects.link(o)
            o.data.materials.append(mats[k])
            objs.append(o)
        for name, bm in self.em.items():
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            o = bpy.data.objects.new(name, me)
            bpy.context.scene.collection.objects.link(o)
            o.data.materials.append(emats[name])
            o.visible_shadow = False if name.startswith("flame") else True
            objs.append(o)
        return objs


def aim(obj, tgt):
    obj.rotation_euler = (Vector(tgt) - obj.location).to_track_quat("-Z", "Y").to_euler()


def flicker(light_obj, base, seed, step=2):
    rnd = random.Random(seed)
    v = 1.0
    for f in range(1, NFR + 2, step):
        v = 0.55 * v + 0.45 * (0.7 + 0.55 * rnd.random())
        light_obj.data.energy = base * v
        light_obj.data.keyframe_insert("energy", frame=f)


# ---------------------------------------------------------------- 씬
def build(mode, samples):
    random.seed(7)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    mats = {k: mk_mat(k) for k in MATS}
    emats = {
        "win": emis_mat("win", MOON, 2.2),
        "winback": emis_mat("winback", (0.62, 0.75, 1.0), 5.0),
        "flame": emis_mat("flame", CANDLE_2200K, 14.0),
        "flameb": emis_mat("flameb", CANDLE_2200K, 14.0),
        "wax": emis_mat("wax", (0.9, 0.8, 0.6), 0.5),
        "dust": emis_mat("dust", (1.0, 0.85, 0.65), 3.0),
    }
    emats["flame"].name = "flame"
    g = Geo()
    Y0, DY, NP = -2.0, 6.0, 8
    ys = [Y0 - DY * i for i in range(NP)]
    X = 4.0
    SPR = 8.0
    WALLX = 6.5
    YB = -64.0
    # 바닥·천장·벽 (좌우 장벽 + 안쪽 뒷벽)
    g.box("floor", (0, -26, -0.25), (14.0, 84.0, 0.5))
    g.box("stone", (0, -26, 20.25), (14.0, 84.0, 0.5))
    for sx in (-1, 1):
        g.box("stone", (sx * (WALLX + 0.5), -26, 10), (1.0, 84.0, 20.0))
    g.box("stone", (0, YB - 0.5, 10), (14.0, 1.0, 20.0))
    # 기둥 8쌍 + 가로 아치 + 세로 아케이드
    for i, y in enumerate(ys):
        for sx in (-1, 1):
            x = sx * X
            g.box("stone", (x, y, 0.35), (1.6, 1.6, 0.7))
            g.cyl("stone", (x, y, 4.35), 0.62, 0.55, 7.3, 16)
            for dx, dy in ((0.62, 0), (-0.62, 0), (0, 0.62), (0, -0.62)):
                g.cyl("stone", (x + dx, y + dy, 4.0), 0.15, 0.15, 6.6, 8)
            g.box("stone", (x, y, SPR + 0.25), (1.5, 1.5, 0.5))
            g.box("stone", (x, y, SPR - 0.1), (1.15, 1.15, 0.25))
        g.arch("stone", "x", y, -X, X, SPR + 0.5, 0.6, 0.8)
    for sx in (-1, 1):
        for i in range(NP - 1):
            g.arch("stone", "y", sx * X, ys[i + 1], ys[i], SPR + 0.5, 0.55, 0.8)
    # 창(발광) + 문설주 + 창 뒤 역광용 스포트
    spots = []
    for i in range(NP - 1):
        ym = (ys[i] + ys[i + 1]) / 2
        for sx in (-1, 1):
            g.window("win", "x", sx * (WALLX - 0.02), ym, 1.9, 3.8, 11.5)
            g.box("stone", (sx * (WALLX - 0.12), ym, 7.6), (0.2, 0.14, 8.0))
            g.box("stone", (sx * (WALLX - 0.12), ym, 8.5), (0.2, 2.0, 0.14))
            spots.append((sx * (WALLX - 0.35), ym, 10.0))
    g.window("winback", "y", YB + 0.02, 0, 6.0, 4.0, 14.0)
    for u in (-1.5, 1.5, 0):
        g.box("stone", (u, YB + 0.12, 9.0), (0.18, 0.2, 10.0))
    g.box("stone", (0, YB + 0.12, 9.0), (6.0, 0.2, 0.16))
    g.box("stone", (0, YB + 0.12, 12.0), (6.0, 0.2, 0.16))
    # 석조 계단 + 제단
    for k in range(4):
        h = 0.25 * (k + 1)
        g.box("stone", (0, -47.0 - 1.6 * k, h / 2), (9.0, 1.6, h))
    g.box("stone", (0, -58.0, 0.5), (9.0, 11.0, 1.0))   # 단 위
    g.box("stone", (0, -56.0, 1.55), (3.4, 1.5, 1.1))
    g.box("stone", (0, -56.0, 2.18), (3.8, 1.8, 0.16))
    # 가죽 카펫 + 의자(그을린 나무)
    g.box("leather", (0, -26.0, 0.012), (1.5, 44.0, 0.024))
    for y in [-8 - 3.6 * j for j in range(8)]:
        for sx in (-1, 1):
            for cx in (1.3 + 0.0, 2.7):
                tilt = random.uniform(-0.05, 0.05)
                px = sx * cx
                if random.random() < 0.2:
                    continue
                g.box("wood", (px, y, 0.45), (1.2, 0.5, 0.1), 0.0, tilt)
                g.box("wood", (px, y - 0.28, 0.9), (1.2, 0.08, 0.8), 0.0, tilt)
                for lx in (-0.5, 0.5):
                    g.box("wood", (px + lx, y, 0.2), (0.08, 0.4, 0.4))
    # 화로 6개 + 제단 촛대 2개 + 제단 초
    flame_lights = []
    for y in (-12.0, -26.0, -40.0):
        for sx in (-1, 1):
            x = sx * 2.5
            g.cyl("iron", (x, y, 0.55), 0.20, 0.50, 0.28, 12)   # 그릇
            g.cyl("iron", (x, y, 0.20), 0.08, 0.08, 0.40, 8)
            g.cyl("iron", (x, y, 0.02), 0.34, 0.34, 0.04, 10)
            g.ico("flame", (x, y, 0.82), (0.17, 0.17, 0.30))
            flame_lights.append(((x, y, 0.95), 650.0))
    for sx in (-1, 1):
        x, y, z0 = sx * 2.8, -56.0, 1.0
        g.cyl("iron", (x, y, z0 + 1.0), 0.07, 0.07, 2.0, 8)
        g.cyl("iron", (x, y, z0 + 0.02), 0.35, 0.35, 0.04, 10)
        g.cyl("iron", (x, y, z0 + 2.05), 0.28, 0.1, 0.12, 10)
        g.ico("flame", (x, y, z0 + 2.35), (0.1, 0.1, 0.2))
        flame_lights.append(((x, y + 0.2, z0 + 2.45), 220.0))
    for cx in (-1.3, -0.6, 0.3, 1.0, 1.5):
        h = random.uniform(0.18, 0.38)
        y = -56.0 + random.uniform(-0.4, 0.4)
        g.cyl("wood", (cx, y, 2.26 + h / 2), 0.045, 0.045, h, 8)
        g.ico("flame", (cx, y, 2.26 + h + 0.07), (0.028, 0.028, 0.06))
    flame_lights.append(((-0.4, -55.6, 2.75), 160.0))
    flame_lights.append(((0.9, -55.6, 2.7), 120.0))
    # 먼지 입자
    dust = Geo()
    for _ in range(450):
        p = (random.uniform(-4.2, 4.2), random.uniform(10, -40), random.uniform(0.3, 10.0))
        s = random.uniform(0.008, 0.022)
        g.ico("dust", p, (s, s, s))
    objs = g.finish(mats, emats)
    dust_obj = [o for o in objs if o.name.startswith("dust")][0]
    # 월드: 어두운 청색 + 볼류메트릭 안개
    w = bpy.data.worlds.new("w")
    sc.world = w
    w.use_nodes = True
    wn = w.node_tree
    for n in list(wn.nodes):
        wn.nodes.remove(n)
    wo = wn.nodes.new("ShaderNodeOutputWorld")
    bgn = wn.nodes.new("ShaderNodeBackground")
    bgn.inputs["Color"].default_value = (0.01, 0.014, 0.03, 1)
    bgn.inputs["Strength"].default_value = 1.0
    vs = wn.nodes.new("ShaderNodeVolumeScatter")
    vs.inputs["Color"].default_value = (0.75, 0.82, 1.0, 1)
    vs.inputs["Density"].default_value = 0.016
    vs.inputs["Anisotropy"].default_value = 0.45
    wn.links.new(bgn.outputs[0], wo.inputs["Surface"])
    wn.links.new(vs.outputs[0], wo.inputs["Volume"])
    # 조명
    for i, p in enumerate(spots):
        ld = bpy.data.lights.new(f"moon{i}", "SPOT")
        ld.energy = 2600.0
        ld.color = MOON
        ld.spot_size = math.radians(38)
        ld.spot_blend = 0.5
        ld.shadow_soft_size = 0.3
        lo = bpy.data.objects.new(f"moon{i}", ld)
        sc.collection.objects.link(lo)
        lo.location = p
        aim(lo, (-p[0] * 0.05, p[1] - 0.5, 0.0))
    bk = bpy.data.lights.new("backwin", "AREA")
    bk.shape = "RECTANGLE"
    bk.size, bk.size_y = 6.0, 12.0
    bk.energy = 1100.0
    bk.color = (0.6, 0.75, 1.0)
    bko = bpy.data.objects.new("backwin", bk)
    sc.collection.objects.link(bko)
    bko.location = (0, YB + 0.5, 9.0)
    aim(bko, (0, -30, 4.0))
    for i, (p, base) in enumerate(flame_lights):
        ld = bpy.data.lights.new(f"fire{i}", "POINT")
        ld.color = CANDLE_2200K
        ld.shadow_soft_size = 0.12
        lo = bpy.data.objects.new(f"fire{i}", ld)
        sc.collection.objects.link(lo)
        lo.location = p
        flicker(lo, base, 100 + i)
    # 먼지 부유(천천히 상승)
    dust_obj.location = (0, 0, 0)
    dust_obj.keyframe_insert("location", frame=1)
    dust_obj.location = (0.25, -0.6, 0.45)
    dust_obj.keyframe_insert("location", frame=NFR)
    # 렌더 설정
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.samples = samples
    cy.use_denoising = True
    cy.max_bounces = 6
    cy.glossy_bounces = 4
    cy.transmission_bounces = 2
    cy.volume_bounces = 1
    cy.sample_clamp_indirect = 8.0
    try:
        cy.volume_step_rate = 1.5
        cy.volume_max_steps = 256
    except Exception:
        pass
    cy.device = "CPU"
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            pr.compute_device_type = t
            pr.get_devices()
            gp = [x for x in pr.devices if x.type == t]
            if gp:
                for x in pr.devices:
                    x.use = (x.type == t)
                cy.device = "GPU"
                print("GPU", t)
                break
    except Exception as e:
        print("gpu err", e)
    try:
        cy.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    sc.render.resolution_percentage = 100
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 1, NFR
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Base Contrast"
    sc.view_settings.exposure = float(os.environ.get("DF_EXPOSURE", "-1.0"))
    sc.render.image_settings.file_format = "PNG"
    sc.render.use_persistent_data = True
    cam = bpy.data.cameras.new("cam")
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    cam.clip_end = 400
    cam.sensor_width = 36
    return sc, co, cam


SHOTS = {  # 이름: (위치, 목표, 렌즈, 초점거리 or None)
    "hero": ((0.0, 3.0, 1.65), (0.0, -52.0, 3.2), 24, None),
    "wide": ((0.0, 7.0, 1.8), (0.0, -52.0, 4.5), 20, None),
    "low": ((-1.0, -9.0, 0.28), (0.0, -50.0, 3.5), 18, None),
    "altar": ((0.0, -38.0, 1.45), (0.0, -56.0, 1.9), 55, 18.0),
    "silh": ((0.0, -24.0, 0.9), (0.0, -64.0, 8.0), 24, None),
}


def set_shot(co, cam, name):
    pos, tgt, lens, foc = SHOTS[name]
    co.location = pos
    aim(co, tgt)
    cam.lens = lens
    if foc:
        cam.dof.use_dof = True
        cam.dof.focus_distance = foc
        cam.dof.aperture_fstop = 2.4
    else:
        cam.dof.use_dof = False


def run(mode, outdir, samples):
    sc, co, cam = build(mode, samples)
    os.makedirs(outdir, exist_ok=True)
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    if mode == "test":
        sc.render.resolution_x, sc.render.resolution_y = 960, 540
        for nm in ("hero", "altar"):
            set_shot(co, cam, nm)
            sc.frame_set(150)
            sc.render.filepath = os.path.join(outdir, f"test_{nm}.png")
            bpy.ops.render.render(write_still=True)
    elif mode == "hero":
        set_shot(co, cam, "hero")
        sc.frame_set(150)
        sc.render.filepath = os.path.join(outdir, "still_hero.png")
        bpy.ops.render.render(write_still=True)
    elif mode == "sheet":
        sc.render.resolution_x, sc.render.resolution_y = 960, 540
        d = os.path.join(outdir, "_sheet")
        os.makedirs(d, exist_ok=True)
        for i, nm in enumerate(("wide", "low", "altar", "silh")):
            set_shot(co, cam, nm)
            sc.frame_set(120)
            sc.render.filepath = os.path.join(d, f"cut_{i}.png")
            bpy.ops.render.render(write_still=True)
    elif mode == "video":
        emp = bpy.data.objects.new("tgt", None)
        sc.collection.objects.link(emp)
        emp.location = (0, -52, 3.4)
        tc = co.constraints.new("TRACK_TO")
        tc.target = emp
        tc.track_axis = "TRACK_NEGATIVE_Z"
        tc.up_axis = "UP_Y"
        cam.lens = 24
        for f in list(range(1, NFR, 25)) + [NFR]:
            t = (f - 1) / (NFR - 1)
            s = t * t * (3 - 2 * t)                         # 느린 ease-in-out 전진
            co.location = (0.22 * math.sin(t * 5.0), 6.0 - 20.0 * s, 1.65 + 0.07 * math.sin(t * 7.0))
            co.keyframe_insert("location", frame=f)
        emp.location = (0, -52, 3.4)
        d = os.path.join(outdir, "_frames")
        os.makedirs(d, exist_ok=True)
        sc.render.filepath = os.path.join(d, "f_")
        bpy.ops.render.render(animation=True)
    print("DF_DONE", mode)


# ---------------------------------------------------------------- 런처
def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def vram():
    r = sh(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader"])
    return r.stdout.strip()


def blender(mode, outdir, samples):
    cmd = [BLENDER, "-b", "-P", os.path.abspath(__file__), "--", mode, outdir, str(samples)]
    print(">>", mode, samples, flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = "\n".join(r.stdout.splitlines()[-6:])
    print(tail)
    if r.returncode or "DF_DONE" not in r.stdout:
        print(r.stderr[-1500:])
        raise SystemExit(f"blender {mode} 실패")


def make_sheet():
    d = os.path.join(OUT, "_sheet")
    labs = ["와이드", "로우앵글", "제단 클로즈업", "역광 실루엣"]
    font = "C\\:/Windows/Fonts/malgun.ttf"
    ins, fl = [], []
    for i in range(4):
        ins += ["-i", os.path.join(d, f"cut_{i}.png")]
        fl.append(f"[{i}:v]drawtext=fontfile='{font}':text='{labs[i]}':x=24:y=h-56:fontsize=34:fontcolor=white:"
                  f"box=1:boxcolor=black@0.45:boxborderw=8[v{i}]")
    fc = ";".join(fl) + ";[v0][v1][v2][v3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[o]"
    out = os.path.join(OUT, "sheet_4way.jpg")
    r = sh(["ffmpeg", "-y", "-loglevel", "error"] + ins + ["-filter_complex", fc, "-map", "[o]", "-q:v", "2", out])
    if r.returncode:
        print("라벨 실패, 무라벨 시트:", r.stderr[-300:])
        fc = "[0][1][2][3]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[o]"
        sh(["ffmpeg", "-y", "-loglevel", "error"] + ins + ["-filter_complex", fc, "-map", "[o]", "-q:v", "2", out])
    return out


def make_video():
    fr = os.path.join(OUT, "_frames")
    wav = os.path.join(OUT, "_ambient.wav")
    fcx = ("[0]lowpass=f=520,highpass=f=35,tremolo=f=0.17:d=0.7,volume=1.4[wl];"
           "[1]lowpass=f=430,highpass=f=35,tremolo=f=0.13:d=0.7,volume=1.4[wr];"
           "[wl][wr]join=inputs=2:channel_layout=stereo[wind];"
           "[2]volume=0.32[a];[3]volume=0.30[b];[4]volume=0.18[c];[5]volume=0.14[d];"
           "[a][b][c][d]amix=inputs=4:normalize=0,tremolo=f=0.09:d=0.4,pan=stereo|c0=c0|c1=c0[drone];"
           "[wind][drone]amix=inputs=2:normalize=0,lowpass=f=1100,"
           "afade=t=in:d=1.8,afade=t=out:st=8.2:d=1.8,loudnorm=I=-22:TP=-3[o]")
    ins = []
    for src in ("anoisesrc=d=10:c=brown:r=44100:a=0.7:seed=11", "anoisesrc=d=10:c=brown:r=44100:a=0.7:seed=29",
                "sine=f=55:d=10:r=44100", "sine=f=55.6:d=10:r=44100", "sine=f=110:d=10:r=44100", "sine=f=164.8:d=10:r=44100"):
        ins += ["-f", "lavfi", "-i", src]
    r = sh(["ffmpeg", "-y", "-loglevel", "error"] + ins + ["-filter_complex", fcx, "-map", "[o]", "-t", "10", wav])
    if r.returncode:
        raise SystemExit("오디오 합성 실패: " + r.stderr[-500:])
    mp4 = os.path.join(OUT, "dark_fantasy_10s.mp4")
    r = sh(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(fr, "f_%04d.png"), "-i", wav,
            "-vf", "vignette=PI/5,noise=alls=5:allf=t", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", mp4])
    if r.returncode:
        raise SystemExit("인코딩 실패: " + r.stderr[-500:])
    shutil.rmtree(fr, ignore_errors=True)
    os.remove(wav)
    return mp4


def launcher(argv):
    mode = argv[0] if argv else "all"
    opt = {"--hs": 320, "--ss": 128, "--vs": 64}
    for k in opt:
        if k in argv:
            opt[k] = int(argv[argv.index(k) + 1])
    os.makedirs(OUT, exist_ok=True)
    print("VRAM 시작:", vram())
    if mode == "test":
        blender("test", OUT, 64)
        return 0
    if mode in ("hero", "all"):
        blender("hero", OUT, opt["--hs"])
    if mode in ("sheet", "all"):
        blender("sheet", OUT, opt["--ss"])
        make_sheet()
        shutil.rmtree(os.path.join(OUT, "_sheet"), ignore_errors=True)
    if mode in ("video", "all"):
        blender("video", OUT, opt["--vs"])
        make_video()
    out = [os.path.join(OUT, n) for n in ("still_hero.png", "sheet_4way.jpg", "dark_fantasy_10s.mp4")]
    out = [p for p in out if os.path.isfile(p)]
    left = sh(["tasklist", "/FI", "IMAGENAME eq blender.exe"]).stdout
    print("blender 잔존:", "있음" if "blender.exe" in left else "없음", "| VRAM 종료:", vram())
    print("OUT", out)
    if "--telegram" in argv:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import telegram_notify as tn
        for p in out:
            tn.send_video(p, "다크 판타지 파일럿 " + os.path.basename(p), force=True)
        tn.send_text("다크 판타지 3D 파일럿 완료 → " + OUT)
    return 0 if out else 1


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        run(a[0], a[1], int(a[2]))
    else:
        sys.exit(launcher(sys.argv[1:] or ["all"]))
