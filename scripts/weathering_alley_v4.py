"""v4: 웅덩이 물 셰이더 3요소(IOR 1.33 + 깊이별 색 흡수 + 흐르는 Noise Bump 잔물결). 이하 v3: 바닥 알베도 대폭 하향 + 웅덩이 Rough .06~.08 + 젖은 콘크리트 경계(Wet Edge). 이하 v2: 이끼 매트화(Rough .85~.95+Sheen+채도↓), 젖은 흙/웅덩이 분리(Rough .05~.15), 콘크리트 채도-25%·접촉AO·청회색 안개.
60m 녹·이끼 콘크리트 파이프 골목 스틸 (Cycles+OptiX, 인스턴싱, VRAM<=8GB 목표). mp4 없음.
실행: blender.exe -b -P scripts/weathering_alley_v1.py -- --out D:/shorts_preview/weathering_alley_v1 [--test]
"""
import bpy, bmesh, sys, os, math, random
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[argv.index("--out") + 1] if "--out" in argv else "D:/shorts_preview/weathering_alley_v4"
TEST = "--test" in argv
ROOT = "D:/shorts-maker/assets"
SAMPLES = 16 if TEST else 125
RES = (480, 270) if TEST else (1920, 1080)
os.makedirs(OUT, exist_ok=True); random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
L = 62.0  # 골목 길이
HALF = 3.5  # 폭 7m

TEX = {
    "concrete": {"c": f"{ROOT}/cc0_euv_pbr/concrete_floor_painted/diff_2k.jpg", "r": f"{ROOT}/cc0_euv_pbr/concrete_floor_painted/rough_2k.jpg", "n": f"{ROOT}/cc0_euv_pbr/concrete_floor_painted/nor_gl_2k.jpg"},
    "stone": {k: f"{ROOT}/cc0_dark_fantasy_pbr/cracked_stone/{v}_2k.jpg" for k, v in (("c", "albedo"), ("r", "roughness"), ("n", "normal_gl"))},
    "iron": {k: f"{ROOT}/cc0_dark_fantasy_pbr/rusted_iron/{v}_2k.jpg" for k, v in (("c", "albedo"), ("r", "roughness"), ("n", "normal_gl"))},
    "ground": {k: f"{ROOT}/cc0_dark_fantasy_pbr/dark_ground/{v}_2k.jpg" for k, v in (("c", "albedo"), ("r", "roughness"), ("n", "normal_gl"))},
}


def N(nt, t, **kw):
    n = nt.nodes.new(t)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def ramp(nt, fac, a, b, ca=(0, 0, 0, 1), cb=(1, 1, 1, 1)):
    r = N(nt, "ShaderNodeValToRGB"); r.color_ramp.elements[0].position = a; r.color_ramp.elements[1].position = b
    r.color_ramp.elements[0].color = ca; r.color_ramp.elements[1].color = cb
    nt.links.new(fac, r.inputs["Fac"]); return r.outputs["Color"]


def noise(nt, scale, detail=6, stretch=(1, 1, 1), rough=0.55, off=0.0):
    tc = N(nt, "ShaderNodeTexCoord"); mp = N(nt, "ShaderNodeMapping")
    for i in range(3):
        mp.inputs["Scale"].default_value[i] = stretch[i]; mp.inputs["Location"].default_value[i] = off * (i + 1)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale; nz.inputs["Detail"].default_value = detail
    nz.inputs["Roughness"].default_value = rough
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"]); return nz.outputs["Fac"]


def mixc(nt, fac, a, b, col=True):
    m = N(nt, "ShaderNodeMix"); m.data_type = 'RGBA' if col else 'FLOAT'
    if col:
        for s, v in (("A", a), ("B", b)):
            if isinstance(v, (tuple, list)): m.inputs[s].default_value = v
            else: nt.links.new(v, m.inputs[s])
        res = m.outputs["Result"]
    else:
        ia, ib = m.inputs[2], m.inputs[3]
        for s, v in ((ia, a), (ib, b)):
            if isinstance(v, (int, float)): s.default_value = v
            else: nt.links.new(v, s)
        res = m.outputs[0]
    if isinstance(fac, (int, float)): m.inputs["Factor"].default_value = fac
    else: nt.links.new(fac, m.inputs["Factor"])
    return res


def weather(name, key, size, tint=(1, 1, 1, 1), moss=0.0, stain=0.0, rust=0.0, grime=0.7, metal=False, puddle=0.0):
    """CC0 PBR(월드 좌표 박스 투영) + 절차적 때/물때/녹/이끼 마스크. 깨끗한 단색 금지."""
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = N(nt, "ShaderNodeTexCoord"); mp = N(nt, "ShaderNodeMapping")
    for i in range(3): mp.inputs["Scale"].default_value[i] = 1.0 / size
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def img(path, cs):
        n = N(nt, "ShaderNodeTexImage"); n.image = bpy.data.images.load(path); n.image.colorspace_settings.name = cs
        n.projection = 'BOX'; n.projection_blend = 0.3; nt.links.new(mp.outputs["Vector"], n.inputs["Vector"]); return n
    T = TEX[key]
    col = mixc(nt, 1.0, img(T["c"], "sRGB").outputs["Color"], tint)
    # multiply tint
    mm = N(nt, "ShaderNodeMix"); mm.data_type = 'RGBA'; mm.blend_type = 'MULTIPLY'; mm.inputs["Factor"].default_value = 1.0
    nt.links.new(img(T["c"], "sRGB").outputs["Color"], mm.inputs["A"]); mm.inputs["B"].default_value = tint; col = mm.outputs["Result"]
    rough = img(T["r"], "Non-Color").outputs["Color"]
    nm = N(nt, "ShaderNodeNormalMap"); nt.links.new(img(T["n"], "Non-Color").outputs["Color"], nm.inputs["Color"]); nm.inputs["Strength"].default_value = 1.0
    ao = N(nt, "ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = 1.2; ao.samples = 8
    geo = N(nt, "ShaderNodeNewGeometry"); sep = N(nt, "ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    wc = N(nt, "ShaderNodeTexCoord"); sw = N(nt, "ShaderNodeSeparateXYZ"); nt.links.new(wc.outputs["Generated"] if False else wc.outputs["Object"], sw.inputs["Vector"])
    # 1) 틈새 어둠 + 바닥 근처 때
    low = ramp(nt, sw.outputs["Z"], 0.0, 3.5, (1, 1, 1, 1), (0, 0, 0, 1))  # 낮을수록 1
    crev = ramp(nt, ao.outputs["AO"], 0.15, 0.85, (1, 1, 1, 1), (0, 0, 0, 1))  # 틈새=1
    blotch = ramp(nt, noise(nt, 1.6, 8), 0.35, 0.7)
    dirt = mixc(nt, 0.5, low, crev, col=False)
    dirtmask = ramp(nt, mixc(nt, 0.5, dirt, blotch, col=False), 0.25, 0.8)
    dark = mixc(nt, dirtmask, col, (0.015, 0.014, 0.012, 1)) if grime else col
    col = mixc(nt, grime * 0.8, col, dark)
    # 2) 수직 빗물 줄무늬
    if stain:
        st = ramp(nt, noise(nt, 6.0, 6, stretch=(1.0, 1.0, 0.07)), 0.5, 0.62)
        st = mixc(nt, 0.6, st, blotch, col=False)
        col = mixc(nt, st if stain >= 1 else mixc(nt, stain, 0.0, st, col=False), col, (0.03, 0.03, 0.026, 1))
        # 위 식은 마스크가 1일 때 B 선택 -> col 자리바꿈 방지 위해 아래서 재정의
    # 3) 녹
    if rust:
        rm = ramp(nt, noise(nt, 3.2, 10, off=2.1), 0.5 - rust * 0.25, 0.68)
        rm = mixc(nt, 0.5, rm, crev, col=False)
        rustc = mixc(nt, ramp(nt, noise(nt, 18, 6, off=1.3), 0.3, 0.7), (0.30, 0.09, 0.025, 1), (0.52, 0.2, 0.06, 1))
        col = mixc(nt, rm, col, rustc)
        rough = mixc(nt, rm, rough, 0.85, col=False)
    # 4) 이끼 (위쪽 면·틈새·낮은 곳 우선)
    mossm = None
    if moss:
        up = ramp(nt, sep.outputs["Z"], -0.2, 0.8)
        mm_ = mixc(nt, 0.45, low, crev, col=False)
        mm_ = mixc(nt, 0.35, mm_, up, col=False)
        mossm = ramp(nt, mixc(nt, 0.55, mm_, noise(nt, 2.4, 9, off=5.0), col=False), 0.62 - moss * 0.22, 0.78 - moss * 0.12)
        mc = mixc(nt, ramp(nt, noise(nt, 40, 5), 0.3, 0.7), (0.045, 0.085, 0.03, 1), (0.12, 0.17, 0.065, 1))
        col = mixc(nt, mossm, col, mc)
        rough = mixc(nt, mossm, rough, mixc(nt, noise(nt, 55, 4, off=3.3), 0.85, 0.95, col=False), col=False)
    # v2: 전체 채도 -25% + 접촉 AO(어두운 틈) + 습한 청회색 틴트
    hs = N(nt, "ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.75 if not rust else 0.85
    nt.links.new(col, hs.inputs["Color"]); col = hs.outputs["Color"]
    cao = N(nt, "ShaderNodeAmbientOcclusion"); cao.inputs["Distance"].default_value = 0.35; cao.samples = 8
    nt.links.new(col, cao.inputs["Color"]); col = mixc(nt, 0.55, col, cao.outputs["Color"])
    col = mixc(nt, 0.0 if (rust or moss >= 0.9) else 0.12, col, (0.30, 0.36, 0.40, 1))
    if moss and not puddle and "Sheen Weight" in b.inputs and mossm is not None:   # v3: 바닥은 시인 제외(흰 번짐 원인)
        nt.links.new(mixc(nt, mossm, 0.0, 0.6, col=False), b.inputs["Sheen Weight"]); b.inputs["Sheen Roughness"].default_value = 0.5
        b.inputs["Specular IOR Level"].default_value = 0.2
    nt.links.new(col, b.inputs["Base Color"]); nt.links.new(rough, b.inputs["Roughness"])
    bump = N(nt, "ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.35
    hv = noise(nt, 70, 6) if mossm is None else mixc(nt, mossm, noise(nt, 90, 6), noise(nt, 70, 4), col=False)
    nt.links.new(hv, bump.inputs["Height"]); nt.links.new(nm.outputs["Normal"], bump.inputs["Normal"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    if metal:
        # 녹 아닌 곳만 금속성
        nt.links.new(mixc(nt, rm if rust else 0.0, 0.85, 0.0, col=False), b.inputs["Metallic"])
    if puddle:  # v2: 마른 흙 -> 젖은 흙(어둡고 Rough .35) -> 웅덩이(Rough .05~.15 거울) 3단 분리, 경계는 Noise 블렌딩
        edge = noise(nt, 6.0, 8, off=4.4)
        wetm = ramp(nt, mixc(nt, 0.35, noise(nt, 0.55, 3, off=9.0), edge, col=False), 0.44, 0.54)
        pm = ramp(nt, mixc(nt, 0.18, noise(nt, 0.55, 3, off=9.0), edge, col=False), 0.60, 0.63)
        dm_ = N(nt, "ShaderNodeMix"); dm_.data_type = 'RGBA'; dm_.blend_type = 'MULTIPLY'; dm_.inputs["Factor"].default_value = 1.0
        nt.links.new(col, dm_.inputs["A"]); dm_.inputs["B"].default_value = (0.42, 0.44, 0.46, 1)
        wedge = ramp(nt, mixc(nt, 0.35, noise(nt, 0.55, 3, off=9.0), edge, col=False), 0.30, 0.46)
        col_w = mixc(nt, wedge, col, dm_.outputs["Result"])
        wetc = mixc(nt, wetm, col_w, (0.010, 0.011, 0.012, 1))
        # v3 Wet Edge: 젖은 구역 바깥 띠(wetm 0.28~0.42) = 어둡게 스며든 경계, Rough .22
        wetc = mixc(nt, pm, wetc, (0.020, 0.028, 0.034, 1))
        wr = mixc(nt, wetm, rough, 0.45, col=False)
        wr = mixc(nt, wedge, rough, wr, col=False)
        wr = mixc(nt, pm, wr, 0.07, col=False)
        # v4 물 3요소: (1) 깊이별 색 흡수 (2) IOR 1.33 (3) 흐르는 Noise Bump 잔물결
        depth = ramp(nt, mixc(nt, 0.18, noise(nt, 0.55, 3, off=9.0), edge, col=False), 0.62, 0.74)
        wetc = mixc(nt, pm, wetc, mixc(nt, depth, (0.045, 0.060, 0.060, 1), (0.003, 0.016, 0.020, 1)))  # 얕음=밝은 청록, 깊음=어두운 청록
        nt.links.new(mixc(nt, pm, 1.45, 1.33, col=False), b.inputs["IOR"])
        rip = noise(nt, 38.0, 4, stretch=(1.0, 7.0, 1.0), rough=0.5, off=2.3)   # 길게 늘인 노이즈 = 흐름 방향 잔물결
        bump2 = N(nt, "ShaderNodeBump"); bump2.inputs["Distance"].default_value = 0.01
        nt.links.new(rip, bump2.inputs["Height"]); nt.links.new(bump.outputs["Normal"], bump2.inputs["Normal"])
        sm = N(nt, "ShaderNodeMath"); sm.operation = 'MULTIPLY'; sm.inputs[1].default_value = 0.35
        nt.links.new(pm, sm.inputs[0]); nt.links.new(sm.outputs["Value"], bump2.inputs["Strength"])  # 웅덩이 안에서만
        nt.links.new(bump2.outputs["Normal"], b.inputs["Normal"])
        nt.links.new(wr, b.inputs["Roughness"]); nt.links.new(wetc, b.inputs["Base Color"])
    return m


def simple(name, col, rough=0.4, metal=0.0, spec=0.5):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = col; b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    return m


def apply_mat(o, m):
    o.data.materials.clear(); o.data.materials.append(m)


def box(loc, size, m, name="box"):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.name = name
    o.scale = size; bpy.ops.object.transform_apply(scale=True); apply_mat(o, m); return o


def cyl(a, b_, r, m, v=24, name="cyl"):
    a, b_ = Vector(a), Vector(b_); d = b_ - a
    bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d.length, location=(a + b_) / 2)
    o = bpy.context.object; o.name = name; o.rotation_euler = d.to_track_quat('Z', 'Y').to_euler()
    bpy.ops.object.transform_apply(rotation=True); apply_mat(o, m); return o


def array(o, count, off, relative=False):
    md = o.modifiers.new("arr", 'ARRAY'); md.count = count
    if relative:
        md.use_relative_offset = True; md.relative_offset_displace = off
    else:
        md.use_relative_offset = False; md.use_constant_offset = True; md.constant_offset_displace = off
    return o


def bevel(o, w=0.03):
    md = o.modifiers.new("bev", 'BEVEL'); md.width = w; md.segments = 2


# ---------- 재질 ----------
M_wall = weather("wall", "concrete", 3.0, (0.55, 0.56, 0.54, 1), moss=1.0, stain=1.0, rust=0.0, grime=0.9)
M_conc = weather("concrete", "concrete", 2.5, (0.62, 0.63, 0.61, 1), moss=0.9, stain=1.0, rust=0.15, grime=0.9)
M_iron = weather("iron", "iron", 1.2, (0.8, 0.7, 0.62, 1), moss=0.7, stain=0.6, rust=1.0, grime=0.8, metal=True)
M_steel = weather("steel", "iron", 1.0, (0.55, 0.55, 0.55, 1), moss=0.2, stain=0.5, rust=0.75, grime=0.7, metal=True)
M_floor = weather("floor", "ground", 2.0, (0.11, 0.11, 0.11, 1), moss=0.5, stain=0.0, rust=0.0, grime=0.7, puddle=1.0)
M_glass = simple("glass", (0.012, 0.016, 0.018, 1), rough=0.08, metal=0.0)
M_moss = weather("mossclump", "ground", 1.0, (0.16, 0.24, 0.10, 1), moss=1.0, grime=0.2)
M_vine = simple("vine", (0.07, 0.12, 0.045, 1), rough=0.9)
M_cable = simple("cable", (0.012, 0.012, 0.012, 1), rough=0.5)

# ---------- 지오메트리 ----------
# 바닥
fl = box((0, L / 2, -0.15), (HALF * 2 + 0.2, L + 4, 0.3), M_floor, "floor")
# 양쪽 벽 (건물 외벽)
for s in (-1, 1):
    box((s * (HALF + 1.5), L / 2 - 0.5, 7), (3, L + 3, 14), M_wall, f"wall{s}")
    # 기둥형 필라스터 Array
    p = box((s * (HALF - 0.2), 2.5, 7), (0.5, 0.9, 14), M_conc, f"pilaster{s}"); array(p, 13, (0, 5, 0)); bevel(p, 0.04)
    # 창문 (2중 Array: 길이방향 x 층방향)
    w = box((s * (HALF - 0.02), 5, 3.5), (0.06, 1.3, 1.9), M_glass, f"win{s}"); array(w, 12, (0, 5, 0)); array(w, 3, (0, 0, 3.4))
    sl = box((s * (HALF - 0.12), 5, 2.45), (0.3, 1.8, 0.14), M_conc, f"sill{s}"); array(sl, 12, (0, 5, 0)); array(sl, 3, (0, 0, 3.4))
    # 가로 메인 파이프 3줄 + 플랜지 링
    for z, r, mat in ((0.9, 0.42, M_iron), (2.1, 0.2, M_iron), (5.8, 0.3, M_steel)):
        cyl((s * (HALF - 0.55), -1, z), (s * (HALF - 0.55), L, z), r, mat, v=32, name=f"pipe{s}_{z}")
        fr = cyl((s * (HALF - 0.55), 1, z), (s * (HALF - 0.55), 1.25, z), r * 1.3, mat, v=32, name=f"flange{s}_{z}"); array(fr, 20, (0, 3.1, 0))
        br = box((s * (HALF - 0.28), 2, z * 0.5), (0.14, 0.22, z), M_steel, f"bracket{s}_{z}"); array(br, 15, (0, 4.1, 0))
    # 수직 배수관
    vp = cyl((s * (HALF - 0.25), 3, 0), (s * (HALF - 0.25), 3, 13.5), 0.11, M_steel, v=16, name=f"vpipe{s}"); array(vp, 7, (0, 8.5, 0))
# 콘크리트 아치 Array (반원 리브)
bm = bmesh.new(); n = 20; ro, ri, dp = 3.75, 3.1, 1.0
for i in range(n + 1):
    a = math.pi * i / n; c, s_ = math.cos(a), math.sin(a)
    for y in (0, dp):
        bm.verts.new((c * ro, y, s_ * ro)); bm.verts.new((c * ri, y, s_ * ri))
bm.verts.ensure_lookup_table()
for i in range(n):
    v = lambda k, j: bm.verts[(i + k) * 4 + j]
    bm.faces.new((v(0, 0), v(1, 0), v(1, 2), v(0, 2))); bm.faces.new((v(0, 1), v(0, 3), v(1, 3), v(1, 1)))
    bm.faces.new((v(0, 0), v(0, 2), v(0, 3), v(0, 1)) if False else (v(0, 0), v(0, 1), v(1, 1), v(1, 0)))
    bm.faces.new((v(0, 2), v(1, 2), v(1, 3), v(0, 3)))
bm.faces.new((bm.verts[0], bm.verts[1], bm.verts[3], bm.verts[2]))
e = n * 4; bm.faces.new((bm.verts[e], bm.verts[e + 2], bm.verts[e + 3], bm.verts[e + 1]))
me = bpy.data.meshes.new("arch"); bm.to_mesh(me); bm.free(); bmesh.ops if False else None
arch = bpy.data.objects.new("arch", me); sc.collection.objects.link(arch); arch.location = (0, 6, 9.2)
me.polygons.foreach_set("use_smooth", [False] * len(me.polygons)); apply_mat(arch, M_conc); array(arch, 6, (0, 10, 0)); bevel(arch, 0.02)
# 강철 트러스 (가로 지지대, Array)
parts = []
z0, z1 = 6.2, 7.3
parts.append(cyl((-HALF - 0.3, 0, z1), (HALF + 0.3, 0, z1), 0.07, M_steel, 12))
parts.append(cyl((-HALF - 0.3, 0, z0), (HALF + 0.3, 0, z0), 0.07, M_steel, 12))
xs = [-HALF - 0.3 + i * (2 * HALF + 0.6) / 10 for i in range(11)]
for i in range(10):
    a = (xs[i], 0, z0 if i % 2 == 0 else z1); b2 = (xs[i + 1], 0, z1 if i % 2 == 0 else z0)
    parts.append(cyl(a, b2, 0.04, M_steel, 8))
for x in xs: parts.append(cyl((x, 0, z0), (x, 0, z1), 0.035, M_steel, 8))
bpy.ops.object.select_all(action='DESELECT')
for p_ in parts: p_.select_set(True)
bpy.context.view_layer.objects.active = parts[0]; bpy.ops.object.join(); tr = bpy.context.object; tr.name = "truss"
tr.location = (0, 11, 0); array(tr, 6, (0, 10, 0))
# 케이블 (곡선 베벨, Array)
cv = bpy.data.curves.new("cable", 'CURVE'); cv.dimensions = '3D'; cv.bevel_depth = 0.035; cv.bevel_resolution = 3
sp = cv.splines.new('BEZIER'); sp.bezier_points.add(2)
for pnt, co in zip(sp.bezier_points, ((-HALF, 0, 9.6), (0, 0, 8.4), (HALF, 0, 9.6))):
    pnt.co = co; pnt.handle_left_type = pnt.handle_right_type = 'AUTO'
for yy, zz in ((3, 0), (8.5, 0.8), (14, -0.3)):
    c = bpy.data.objects.new("cable", cv); sc.collection.objects.link(c); c.location = (0, yy, zz); apply_mat(c, M_cable); array(c, 4, (0, 15.5, 0))
# 이끼 덩어리 (링크드 듀플리케이트: 메시 1개 공유)
bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=0.5); base = bpy.context.object; base.name = "moss_base"
disp = bpy.data.textures.new("mossdisp", 'CLOUDS'); disp.noise_scale = 0.25
md = base.modifiers.new("d", 'DISPLACE'); md.texture = disp; md.strength = 0.22
bpy.ops.object.modifier_apply(modifier="d"); apply_mat(base, M_moss); base.hide_render = True; base.hide_viewport = True
mdata = base.data
cnt = 0
for _ in range(110):
    s = random.choice((-1, 1)); y = random.uniform(0, L)
    kind = random.random()
    if kind < 0.5:  # 벽 밑·바닥 가장자리
        loc = (s * (HALF - random.uniform(0.0, 0.7)), y, random.uniform(0.0, 0.25)); sca = (random.uniform(0.6, 1.6), random.uniform(0.8, 2.0), random.uniform(0.3, 0.7))
    elif kind < 0.75:  # 파이프 위
        loc = (s * (HALF - 0.55), y, random.choice((1.35, 2.3, 6.1))); sca = (0.5, random.uniform(0.8, 2.2), 0.28)
    else:  # 벽면 덩굴 덩어리
        loc = (s * (HALF - 0.1), y, random.uniform(3, 13)); sca = (0.25, random.uniform(0.8, 1.6), random.uniform(1.2, 3.2))
    o = bpy.data.objects.new(f"moss{cnt}", mdata); sc.collection.objects.link(o); cnt += 1
    o.location = loc; o.scale = sca; o.rotation_euler = (random.uniform(0, 3), random.uniform(0, 3), random.uniform(0, 6)); o.data.materials.clear() if False else None
# 늘어진 덩굴 (공유 원뿔)
bpy.ops.mesh.primitive_cone_add(vertices=6, radius1=0.035, radius2=0.004, depth=1.0); vb = bpy.context.object; vb.name = "vine_base"
apply_mat(vb, M_vine); vb.hide_render = True; vb.hide_viewport = True; vdata = vb.data
for _ in range(150):
    s = random.choice((-1, 1)); ln = random.uniform(1.5, 6.0); zt = random.choice((13.8, 9.0, 6.6, 12.0))
    o = bpy.data.objects.new("vine", vdata); sc.collection.objects.link(o)
    o.scale = (1, 1, ln); o.location = (s * (HALF - random.uniform(0.05, 0.4)), random.uniform(0, L), zt - ln / 2)
    o.rotation_euler = (random.uniform(-0.08, 0.08), random.uniform(-0.08, 0.08), 0)
    o.data.materials  # shared

# ---------- 볼륨 헤이즈 ----------
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, L / 2 + 2, 10)); hz = bpy.context.object; hz.name = "haze"
hz.scale = (HALF * 2 - 0.1, L + 4, 20); bpy.ops.object.transform_apply(scale=True)
hm = bpy.data.materials.new("haze"); hm.use_nodes = True; nt = hm.node_tree
for n_ in list(nt.nodes): nt.nodes.remove(n_)
pv = N(nt, "ShaderNodeVolumeScatter"); pv.inputs["Color"].default_value = (0.55, 0.68, 0.80, 1); pv.inputs["Density"].default_value = 0.014; pv.inputs["Anisotropy"].default_value = 0.45
nz = N(nt, "ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 0.18
tcn = N(nt, "ShaderNodeTexCoord"); nt.links.new(tcn.outputs["Object"], nz.inputs["Vector"])
mo = N(nt, "ShaderNodeMath"); mo.operation = 'MULTIPLY'; nt.links.new(nz.outputs["Fac"], mo.inputs[0]); mo.inputs[1].default_value = 0.0065
nt.links.new(mo.outputs["Value"], pv.inputs["Density"])
out = N(nt, "ShaderNodeOutputMaterial"); nt.links.new(pv.outputs["Volume"], out.inputs["Volume"]); pv.inputs["Density"].default_value = 0.011
hz.data.materials.append(hm); hz.visible_shadow = False
hz.display_type = 'WIRE'

# ---------- 조명 ----------
sun = bpy.data.lights.new("sun", 'SUN'); sun.energy = 4.2; sun.angle = math.radians(0.6); sun.color = (0.92, 0.88, 0.80)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so)
# 골목 안쪽(+Y) 위·측면에서 카메라 쪽으로 쏟아짐: 복도 축과 ~25° 어긋난 방향
so.rotation_euler = (math.radians(36), 0, math.radians(38))
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; wn = w.node_tree
sky = N(wn, "ShaderNodeTexSky"); sky.sky_type = 'MULTIPLE_SCATTERING' if hasattr(sky, "sky_type") else None
try:
    sky.sky_type = 'NISHITA'; sky.sun_elevation = math.radians(30); sky.sun_rotation = math.radians(160); sky.sun_disc = False
except Exception: pass
bg = wn.nodes["Background"]; bg.inputs["Strength"].default_value = 0.5; wn.links.new(sky.outputs["Color"], bg.inputs["Color"])

# ---------- 카메라 ----------
cam = bpy.data.cameras.new("cam"); cam.lens = 28; cam.sensor_width = 36
co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
co.location = (0.55, -0.5, 1.55); tgt = Vector((-0.2, 62, 4.2))
co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
cam.dof.use_dof = True; cam.dof.focus_distance = 22; cam.dof.aperture_fstop = 11

# ---------- 렌더 설정 ----------
sc.render.engine = 'CYCLES'; cy = sc.cycles
cy.samples = SAMPLES; cy.use_denoising = True; cy.max_bounces = 6; cy.volume_bounces = 2
cy.use_adaptive_sampling = True
try: cy.denoiser = 'OPENIMAGEDENOISE'; cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
except Exception as e: print("denoise", e)
cy.device = 'CPU'
try:
    pr = bpy.context.preferences.addons["cycles"].preferences
    for t in ("OPTIX", "CUDA"):
        pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
        if gp:
            for x in pr.devices: x.use = (x.type == t)
            cy.device = 'GPU'; print("GPU", t); break
except Exception as e: print("gpu err", e)
sc.view_settings.view_transform = 'AgX'
looks = [i.identifier for i in sc.view_settings.bl_rna.properties["look"].enum_items]
print("LOOKS", looks)
for lk in looks:
    if "Medium High" in lk: sc.view_settings.look = lk
if "Medium High" not in sc.view_settings.look:
    print("VS props", [p.identifier for p in sc.view_settings.bl_rna.properties])
    # 5.x 에는 AgX Look 이 없어 곡선(S자)으로 Medium High Contrast 근사
    try:
        sc.view_settings.use_curve_mapping = True; cm_ = sc.view_settings.curve_mapping; c_ = cm_.curves[3]
        c_.points[0].location = (0.0, 0.0); c_.points[1].location = (1.0, 1.0)
        c_.points.new(0.25, 0.17); c_.points.new(0.75, 0.83); cm_.update()
    except Exception as e: print("curve err", e)
    sc.view_settings.exposure = 0.0
sc.render.resolution_x, sc.render.resolution_y = RES; sc.render.resolution_percentage = 100

# 1) 와이어/클레이 (재질 오버라이드 + Wireframe 노드)
cm = bpy.data.materials.new("clay"); cm.use_nodes = True; nt = cm.node_tree
for n_ in list(nt.nodes): nt.nodes.remove(n_)
df = N(nt, "ShaderNodeBsdfDiffuse"); df.inputs["Color"].default_value = (0.62, 0.6, 0.57, 1)
wf = N(nt, "ShaderNodeWireframe"); wf.inputs["Size"].default_value = 1.2; wf.use_pixel_size = True
dk = N(nt, "ShaderNodeEmission"); dk.inputs["Color"].default_value = (0.02, 0.02, 0.02, 1)
mx = N(nt, "ShaderNodeMixShader"); nt.links.new(wf.outputs["Fac"], mx.inputs["Fac"]); nt.links.new(df.outputs["BSDF"], mx.inputs[1]); nt.links.new(dk.outputs["Emission"], mx.inputs[2])
oc = N(nt, "ShaderNodeOutputMaterial"); nt.links.new(mx.outputs["Shader"], oc.inputs["Surface"])
vl = sc.view_layers[0]; vl.material_override = cm; hz.hide_render = True
cy.samples = 24 if not TEST else 8
sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92
sc.render.filepath = os.path.join(OUT, "alley_wire_clay_v4.jpg"); bpy.ops.render.render(write_still=True)

# 2) 히어로 스틸
vl.material_override = None; hz.hide_render = False; cy.samples = SAMPLES
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = os.path.join(OUT, "alley_hero_v4.png"); bpy.ops.render.render(write_still=True)
print("DONE")
