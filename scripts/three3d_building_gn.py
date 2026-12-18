"""건물 1동 Geometry Nodes 부품 조립 + Cycles/OptiX 렌더 (#building_gn).

실행(스튜디오 Blender):
  blender -b --factory-startup --python scripts/three3d_building_gn.py -- --out <dir> [--still] [--frames 120] [--samples 64]

기존 청사진·라이브 매크로 코드는 건드리지 않는 독립 스크립트다.
부품(GN 그룹): GN_Facade(창틀+유리+실외기+상가), GN_Plinth(기단), GN_Railing(난간), GN_Rooftop(옥탑).
재질: 유리 반사 / 빗물 자국 / 창마다 다른 밝기(Object Info Random).
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return ARGV[ARGV.index(name) + 1] if name in ARGV else default


OUT = arg("--out", os.path.abspath("building_out"))
FRAMES = int(arg("--frames", "120"))
SAMPLES = int(arg("--samples", "64"))
STILL_ONLY = "--still" in ARGV
RES = (1080, 1920)

W, D, H = 24.0, 14.0, 38.0          # 건물 폭·깊이·높이(m)
COLS, ROWS = 6, 10                   # 창 열·층
PITCH_X, PITCH_Z = W / COLS, 3.4
GROUND_H = 4.6                       # 1층 상가 높이

# ───────────────────────── 장면 초기화 ─────────────────────────
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
os.makedirs(OUT, exist_ok=True)


# ───────────────────────── 재질 ─────────────────────────
def mat_new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes.clear()
    return m


def N(m, t, x=0, y=0, **kw):
    n = m.node_tree.nodes.new(t)
    n.location = (x, y)
    for k, v in kw.items():
        setattr(n, k, v)
    return n


def _sock(coll, key):
    if isinstance(key, int):
        return coll[key]
    for sk in coll:
        if sk.identifier == key and sk.enabled:
            return sk
    return coll[key]


def L(m, a, ao, b, bi):
    m.node_tree.links.new(_sock(a.outputs, ao), _sock(b.inputs, bi))


def rain_mask(m, x, y, scale=6.0, stretch=22.0, coord=None):
    """세로로 길게 늘어진 빗물 자국 마스크(0~1). 오브젝트 좌표 기준."""
    tc = coord or N(m, "ShaderNodeTexCoord", x - 900, y)
    mp = N(m, "ShaderNodeMapping", x - 700, y)
    mp.inputs["Scale"].default_value = (scale, scale, scale / stretch)  # Z 방향으로 늘림
    L(m, tc, "Object", mp, "Vector")
    nz = N(m, "ShaderNodeTexNoise", x - 500, y)
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.6
    L(m, mp, 0, nz, "Vector")
    ramp = N(m, "ShaderNodeValToRGB", x - 250, y)
    ramp.color_ramp.elements[0].position = 0.52
    ramp.color_ramp.elements[1].position = 0.68
    L(m, nz, "Fac", ramp, "Fac")
    return ramp


def make_concrete():
    m = mat_new("MAT_Concrete")
    out = N(m, "ShaderNodeOutputMaterial", 900, 0)
    bsdf = N(m, "ShaderNodeBsdfPrincipled", 600, 0)
    L(m, bsdf, 0, out, "Surface")
    # 기본 색 + 얼룩
    base = N(m, "ShaderNodeRGB", -100, 200)
    base.outputs[0].default_value = (0.26, 0.27, 0.28, 1)
    dirt = N(m, "ShaderNodeRGB", -100, 50)
    dirt.outputs[0].default_value = (0.10, 0.10, 0.10, 1)
    ramp = rain_mask(m, 200, -200)
    mix = N(m, "ShaderNodeMix", 400, 100, data_type="RGBA")
    L(m, ramp, "Color", mix, "Factor_Float")
    L(m, base, 0, mix, "A_Color")
    L(m, dirt, 0, mix, "B_Color")
    # 미세 요철
    tc = N(m, "ShaderNodeTexCoord", 0, -500)
    nz = N(m, "ShaderNodeTexNoise", 200, -500)
    nz.inputs["Scale"].default_value = 90
    nz.inputs["Detail"].default_value = 10
    L(m, tc, "Object", nz, "Vector")
    bump = N(m, "ShaderNodeBump", 400, -450)
    bump.inputs["Strength"].default_value = 0.25
    L(m, nz, "Fac", bump, "Height")
    L(m, bump, 0, bsdf, "Normal")
    L(m, mix, 2, bsdf, "Base Color")
    # 젖은 자국은 거칠기 낮춤
    rmap = N(m, "ShaderNodeMapRange", 400, -200)
    rmap.inputs["To Min"].default_value = 0.85
    rmap.inputs["To Max"].default_value = 0.35
    L(m, ramp, "Color", rmap, "Value")
    L(m, rmap, 0, bsdf, "Roughness")
    return m


def make_glass():
    m = mat_new("MAT_Glass")
    out = N(m, "ShaderNodeOutputMaterial", 1300, 0)
    # 창마다 다른 밝기: Object Info Random 으로 켜짐/꺼짐/밝기 결정
    oi = N(m, "ShaderNodeObjectInfo", -200, 300)
    lit = N(m, "ShaderNodeMapRange", 0, 300)
    lit.inputs["From Min"].default_value = 0.0
    lit.inputs["From Max"].default_value = 1.0
    lit.inputs["To Min"].default_value = -1.2
    lit.inputs["To Max"].default_value = 1.0
    L(m, oi, "Random", lit, "Value")
    lit_ramp = N(m, "ShaderNodeValToRGB", 200, 300)  # 0 이하는 꺼짐
    lit_ramp.color_ramp.elements[0].position = 0.45
    lit_ramp.color_ramp.elements[1].position = 0.60
    L(m, oi, "Random", lit_ramp, "Fac")
    # 따뜻한/차가운 색 변주
    warm = N(m, "ShaderNodeMix", 400, 450, data_type="RGBA")
    _sock(warm.inputs, "A_Color").default_value = (1.0, 0.62, 0.28, 1)
    _sock(warm.inputs, "B_Color").default_value = (1.0, 0.88, 0.62, 1)
    rr = N(m, "ShaderNodeMath", 200, 450, operation="MULTIPLY")
    rr.inputs[1].default_value = 7.31
    L(m, oi, "Random", rr, 0)
    fr = N(m, "ShaderNodeMath", 300, 450, operation="FRACT")
    L(m, rr, 0, fr, 0)
    L(m, fr, 0, warm, "Factor_Float")
    bright = N(m, "ShaderNodeMath", 400, 300, operation="MULTIPLY")
    bright.inputs[1].default_value = 2.2
    L(m, lit_ramp, "Color", bright, 0)
    # 빗물 자국 → 유리 거칠기
    ramp = rain_mask(m, 500, -250, scale=10, stretch=14)
    rough = N(m, "ShaderNodeMapRange", 700, -200)
    rough.inputs["To Min"].default_value = 0.03
    rough.inputs["To Max"].default_value = 0.30
    L(m, ramp, "Color", rough, "Value")
    glass = N(m, "ShaderNodeBsdfPrincipled", 800, 0)
    glass.inputs["Base Color"].default_value = (0.01, 0.025, 0.04, 1)
    glass.inputs["Metallic"].default_value = 0.0
    glass.inputs["Specular IOR Level"].default_value = 0.9
    glass.inputs["Alpha"].default_value = 1.0
    L(m, rough, 0, glass, "Roughness")
    L(m, warm, 2, glass, "Emission Color")
    L(m, bright, 0, glass, "Emission Strength")
    L(m, glass, 0, out, "Surface")
    return m


def make_simple(name, color, rough=0.5, metal=0.0):
    m = mat_new(name)
    out = N(m, "ShaderNodeOutputMaterial", 400, 0)
    b = N(m, "ShaderNodeBsdfPrincipled", 100, 0)
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    L(m, b, 0, out, "Surface")
    return m


M_CONC = make_concrete()
M_GLASS = make_glass()
M_FRAME = make_simple("MAT_Frame", (0.05, 0.055, 0.06), 0.35, 0.8)
M_PLINTH = make_simple("MAT_Plinth", (0.17, 0.165, 0.16), 0.7)
M_RAIL = make_simple("MAT_Rail", (0.07, 0.07, 0.075), 0.4, 0.9)
M_AC = make_simple("MAT_AC", (0.62, 0.64, 0.64), 0.45, 0.3)
M_ROOF = make_simple("MAT_Roof", (0.30, 0.30, 0.30), 0.8)
M_TANK = make_simple("MAT_Tank", (0.20, 0.30, 0.34), 0.5, 0.6)
M_ASPHALT = make_simple("MAT_Asphalt", (0.02, 0.02, 0.024), 0.22)
M_SHOP = make_simple("MAT_Shop", (0.02, 0.025, 0.03), 0.08, 0.0)
M_NEIGH = make_simple("MAT_Neigh", (0.12, 0.12, 0.13), 0.6)

# ───────────────────────── 부품 메시(bmesh) ─────────────────────────


def part_object(name, build):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.hide_render = True
    ob.hide_viewport = True
    return ob


def box(bm, cx, cy, cz, sx, sy, sz, mat_idx):
    res = bmesh.ops.create_cube(bm, size=1.0)
    verts = res["verts"]
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=verts)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=verts)
    faces = {f for v in verts for f in v.link_faces}
    for f in faces:
        f.material_index = mat_idx


def build_window(bm):
    # 창 한 칸(폭 3.0 × 높이 2.1, 앞면 y=0 기준 -Y 방향이 바깥)
    w, h, t = 3.0, 2.1, 0.14
    fr = 0.09
    # 창틀 4면 + 중간 멀리언 (재질 0)
    box(bm, 0, 0, h / 2 - fr / 2, w, t, fr, 0)
    box(bm, 0, 0, -h / 2 + fr / 2, w, t, fr, 0)
    box(bm, -w / 2 + fr / 2, 0, 0, fr, t, h, 0)
    box(bm, w / 2 - fr / 2, 0, 0, fr, t, h, 0)
    box(bm, 0, 0, 0, 0.07, t, h, 0)
    # 유리 (재질 1)
    box(bm, 0, 0.02, 0, w - 2 * fr, 0.03, h - 2 * fr, 1)
    # 창대(바깥으로 돌출) (재질 0)
    box(bm, 0, -0.17, -h / 2 - 0.04, w + 0.3, 0.30, 0.09, 0)
    # 상인방(그림자 선)
    box(bm, 0, -0.10, h / 2 + 0.07, w + 0.2, 0.22, 0.14, 0)


def build_ac(bm):
    # 실외기: 본체 + 팬 원형 + 그릴 (재질 0=본체)
    box(bm, 0, -0.30, 0, 0.85, 0.55, 0.65, 0)
    box(bm, 0, -0.58, 0, 0.62, 0.04, 0.46, 0)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.24, radius2=0.24,
                          depth=0.05, matrix=__import__("mathutils").Matrix.Translation((0, -0.62, 0)) @
                          __import__("mathutils").Matrix.Rotation(math.radians(90), 4, "X"))
    # 받침 브래킷
    box(bm, 0, -0.25, -0.38, 0.9, 0.45, 0.06, 0)


def build_post(bm):
    box(bm, 0, 0, 0.5, 0.06, 0.06, 1.0, 0)


def build_tank(bm):
    bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=1.4, radius2=1.4, depth=2.4,
                          matrix=__import__("mathutils").Matrix.Translation((0, 0, 1.2)))
    # 다리
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, sx * 1.0, sy * 1.0, -0.4, 0.1, 0.1, 0.8, 0)


P_WINDOW = part_object("PART_Window", build_window)
P_AC = part_object("PART_AC", build_ac)
P_POST = part_object("PART_Post", build_post)
P_TANK = part_object("PART_Tank", build_tank)
for ob, mats in ((P_WINDOW, (M_FRAME, M_GLASS)), (P_AC, (M_AC,)), (P_POST, (M_RAIL,)), (P_TANK, (M_TANK,))):
    for m in mats:
        ob.data.materials.append(m)

# ───────────────────────── Geometry Nodes 헬퍼 ─────────────────────────


class G:
    def __init__(self, name):
        self.t = bpy.data.node_groups.new(name, "GeometryNodeTree")
        self.t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        self.t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.i = self.t.nodes.new("NodeGroupInput")
        self.o = self.t.nodes.new("NodeGroupOutput")
        self.o.location = (1800, 0)
        self.x = 0

    def n(self, typ, **kw):
        node = self.t.nodes.new(typ)
        node.location = (self.x, 0)
        self.x += 220
        for k, v in kw.items():
            setattr(node, k, v)
        return node

    def link(self, a, ao, b, bi):
        self.t.links.new(_sock(a.outputs, ao), _sock(b.inputs, bi))

    def val(self, node, name, v):
        node.inputs[name].default_value = v


def cube(g, size, center, mat):
    c = g.n("GeometryNodeMeshCube")
    g.val(c, "Size", size)
    tr = g.n("GeometryNodeTransform")
    g.val(tr, "Translation", center)
    g.link(c, 0, tr, "Geometry")
    sm = g.n("GeometryNodeSetMaterial")
    sm.inputs["Material"].default_value = mat
    g.link(tr, 0, sm, "Geometry")
    return sm


def join(g, items):
    j = g.n("GeometryNodeJoinGeometry")
    for it in items:
        g.link(it, 0, j, "Geometry")
    return j


def obj_info(g, ob):
    oi = g.n("GeometryNodeObjectInfo")
    oi.transform_space = "RELATIVE"
    oi.inputs["Object"].default_value = ob
    return oi


def instance_on(g, pts, part, scale=(1, 1, 1), rot=(0, 0, 0), offset=None):
    oi = obj_info(g, part)
    ip = g.n("GeometryNodeInstanceOnPoints")
    g.link(pts, 0, ip, "Points")
    g.link(oi, "Geometry", ip, "Instance")
    g.val(ip, "Scale", scale)
    g.val(ip, "Rotation", rot)
    return ip


# ── GN_Facade: 창틀+유리 격자, 실외기 랜덤, 상가 유리 ──
def build_facade_group(cols=COLS, width=W, depth=D, name="GN_Facade"):
    g = G(name)
    # 창 위치 점: 격자(XZ 평면, 건물 정면 y = -D/2)
    grid = g.n("GeometryNodeMeshGrid")
    g.val(grid, "Size X", PITCH_X * (cols - 1))
    g.val(grid, "Size Y", PITCH_Z * (ROWS - 2))
    g.val(grid, "Vertices X", cols)
    g.val(grid, "Vertices Y", ROWS - 1)
    pts_mesh = g.n("GeometryNodeTransform")
    g.val(pts_mesh, "Rotation", (math.radians(90), 0, 0))
    g.val(pts_mesh, "Translation", (0, -depth / 2 - 0.02, GROUND_H + PITCH_Z * (ROWS - 2) / 2 + 1.2))
    g.link(grid, 0, pts_mesh, "Geometry")
    pts = g.n("GeometryNodeMeshToPoints")
    g.link(pts_mesh, 0, pts, "Mesh")
    win = instance_on(g, pts, P_WINDOW)
    # 실외기: 점 일부만 남김(확률 22%)
    rnd = g.n("FunctionNodeRandomValue", data_type="FLOAT")
    g.val(rnd, "Min", 0.0)
    g.val(rnd, "Max", 1.0)
    g.val(rnd, "Seed", 7)
    cmp_ = g.n("FunctionNodeCompare", data_type="FLOAT", operation="GREATER_THAN")
    g.val(cmp_, "B", 0.22)
    g.link(rnd, 0, cmp_, "A")
    dele = g.n("GeometryNodeDeleteGeometry", domain="POINT")
    g.link(pts, 0, dele, "Geometry")
    g.link(cmp_, 0, dele, "Selection")
    ac_off = g.n("GeometryNodeTransform")
    g.val(ac_off, "Translation", (0.75, -0.25, -1.45))   # 창 옆 아래 바깥
    g.link(dele, 0, ac_off, "Geometry")
    ac = instance_on(g, ac_off, P_AC)
    # 상가(1층) 유리 띠 + 기둥 간격
    shop = cube(g, (width - 1.2, 0.2, GROUND_H - 0.8), (0, -depth / 2 - 0.01, 0.6 + (GROUND_H - 0.8) / 2 + 0.2), M_SHOP)
    # 층 구분 슬래브 띠(콘크리트 느낌 라인)
    bands = []
    for r in range(1, ROWS):
        z = GROUND_H + (r - 1) * PITCH_Z - 0.35 + (0.0 if r > 1 else 0.0)
        bands.append(cube(g, (width + 0.3, 0.45, 0.28), (0, -depth / 2 - 0.05, z), M_CONC))
    j = join(g, [win, ac, shop] + bands)
    g.link(j, 0, g.o, "Geometry")
    return g.t


# ── GN_Plinth: 기단 ──
def build_plinth_group():
    g = G("GN_Plinth")
    a = cube(g, (W + 2.0, D + 2.0, 1.1), (0, 0, 0.55), M_PLINTH)
    b = cube(g, (W + 1.0, D + 1.0, 0.35), (0, 0, 1.28), M_PLINTH)
    steps = cube(g, (6.0, 2.4, 0.35), (0, -D / 2 - 1.9, 0.18), M_PLINTH)
    j = join(g, [a, b, steps])
    g.link(j, 0, g.o, "Geometry")
    return g.t


# ── GN_Railing: 난간(기둥+상하 레일) ──
def build_railing_group():
    g = G("GN_Railing")
    rect = g.n("GeometryNodeCurvePrimitiveQuadrilateral")
    g.val(rect, "Width", W - 0.4)
    g.val(rect, "Height", D - 0.4)
    rs = g.n("GeometryNodeResampleCurve")
    rs.inputs["Mode"].default_value = "Length"
    g.val(rs, "Length", 0.75)
    g.link(rect, 0, rs, "Curve")
    pts2 = g.n("GeometryNodeCurveToPoints")
    pts2.mode = "EVALUATED"
    g.link(rs, 0, pts2, "Curve")
    posts = instance_on(g, pts2, P_POST)
    # 위/아래 레일: 곡선→메시 (원형 프로파일)
    circ = g.n("GeometryNodeCurvePrimitiveCircle")
    g.val(circ, "Resolution", 8)
    g.val(circ, "Radius", 0.035)
    rails = []
    for z in (0.5, 1.0):
        tr = g.n("GeometryNodeTransform")
        g.val(tr, "Translation", (0, 0, z))
        g.link(rect, 0, tr, "Geometry")
        c2m = g.n("GeometryNodeCurveToMesh")
        g.link(tr, 0, c2m, "Curve")
        g.link(circ, 0, c2m, "Profile Curve")
        sm = g.n("GeometryNodeSetMaterial")
        sm.inputs["Material"].default_value = M_RAIL
        g.link(c2m, 0, sm, "Geometry")
        rails.append(sm)
    # 옥상 슬래브 + 파라펫 하단 벽
    slab = cube(g, (W + 0.4, D + 0.4, 0.4), (0, 0, -0.2), M_CONC)
    j = join(g, [posts, slab] + rails)
    up = g.n("GeometryNodeTransform")
    g.val(up, "Translation", (0, 0, H))
    g.link(j, 0, up, "Geometry")
    g.link(up, 0, g.o, "Geometry")
    return g.t


# ── GN_Rooftop: 옥탑(계단실+물탱크+환기구) ──
def build_roof_group():
    g = G("GN_Rooftop")
    stair = cube(g, (6.2, 5.0, 3.1), (-W / 2 + 5.0, 0.5, 1.55), M_ROOF)
    door = cube(g, (1.2, 0.1, 2.1), (-W / 2 + 5.0, -2.0, 1.05), M_FRAME)
    cap = cube(g, (6.6, 5.4, 0.25), (-W / 2 + 5.0, 0.5, 3.2), M_CONC)
    pt = g.n("GeometryNodeMeshLine")
    g.val(pt, "Count", 1)
    ptt = g.n("GeometryNodeTransform")
    g.val(ptt, "Translation", (W / 2 - 5.0, 1.5, 0.0))
    g.link(pt, 0, ptt, "Geometry")
    tank_pts = g.n("GeometryNodeMeshToPoints")
    g.link(ptt, 0, tank_pts, "Mesh")
    tank = instance_on(g, tank_pts, P_TANK)
    # 환기구 박스 3개
    vents = [cube(g, (1.4, 1.0, 0.9), (x, -2.8, 0.45), M_AC) for x in (-1.0, 1.5, 4.0)]
    j = join(g, [stair, door, cap, tank] + vents)
    up = g.n("GeometryNodeTransform")
    g.val(up, "Translation", (0, 0, H))
    g.link(j, 0, up, "Geometry")
    g.link(up, 0, g.o, "Geometry")
    return g.t


def gn_object(name, group, loc=(0, 0, 0), rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.location = loc
    ob.rotation_euler = rot
    md = ob.modifiers.new("GN", "NODES")
    md.node_group = group
    return ob


# 건물 본체(콘크리트 매스)
bpy.ops.mesh.primitive_cube_add(size=1)
body = bpy.context.active_object
body.name = "Building_Body"
body.scale = (W, D, H)
body.location = (0, 0, H / 2)
body.data.materials.append(M_CONC)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
# 큐브 UV 대신 Object 좌표 쓰므로 스케일 적용 후 Object 좌표는 로컬(= -0.5..0.5 → 적용 후 실제 m)

facade_fb = build_facade_group(COLS, W, D, "GN_Facade")
facade_side = build_facade_group(3, D, W, "GN_Facade_Side")
for k, (grp, ang) in enumerate(((facade_fb, 0), (facade_side, 90), (facade_fb, 180), (facade_side, 270))):
    gn_object(f"Facade_{k}", grp, rot=(0, 0, math.radians(ang)))

gn_object("Plinth", build_plinth_group())
gn_object("Railing", build_railing_group())
gn_object("Rooftop", build_roof_group())

# ───────────────────────── 주변(반사 소재용) · 바닥 · 하늘 ─────────────────────────
bpy.ops.mesh.primitive_plane_add(size=400)
ground = bpy.context.active_object
ground.name = "Street_Wet"
ground.data.materials.append(M_ASPHALT)


def neighbor(x, y, w, d, h):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, h / 2))
    o = bpy.context.active_object
    o.scale = (w, d, h)
    o.data.materials.append(M_NEIGH)
    o.name = "Neighbor"


neighbor(-40, -9, 22, 16, 55)
neighbor(40, -9, 22, 16, 30)
neighbor(-5, -110, 60, 14, 70)

world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wn.clear()
tcw = wn.new("ShaderNodeTexCoord")
sep = wn.new("ShaderNodeSeparateXYZ")
world.node_tree.links.new(tcw.outputs["Object"], sep.inputs[0])
rmp = wn.new("ShaderNodeValToRGB")
rmp.color_ramp.elements[0].position = 0.0      # 지평선
rmp.color_ramp.elements[0].color = (0.85, 0.40, 0.30, 1)
rmp.color_ramp.elements[1].position = 1.0     # 천정
rmp.color_ramp.elements[1].color = (0.03, 0.08, 0.26, 1)
mr = wn.new("ShaderNodeMapRange")
mr.inputs["From Min"].default_value = -0.02
mr.inputs["From Max"].default_value = 0.65
mr.inputs["To Min"].default_value = 0.0
mr.inputs["To Max"].default_value = 1.0
world.node_tree.links.new(sep.outputs["Z"], mr.inputs["Value"])
world.node_tree.links.new(mr.outputs[0], rmp.inputs["Fac"])
bg = wn.new("ShaderNodeBackground")
bg.inputs["Strength"].default_value = 0.9
wo = wn.new("ShaderNodeOutputWorld")
world.node_tree.links.new(rmp.outputs[0], bg.inputs["Color"])
world.node_tree.links.new(bg.outputs[0], wo.inputs["Surface"])
sun_d = bpy.data.lights.new("Sun", "SUN")
sun_d.energy = 2.2
sun_d.color = (1.0, 0.72, 0.45)
sun_d.angle = math.radians(2)
sun = bpy.data.objects.new("Sun", sun_d)
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(78), 0, math.radians(-40))   # 낮은 각도 역광 기운 측광

# ───────────────────────── 카메라 ─────────────────────────
cam_d = bpy.data.cameras.new("Cam")
cam_d.lens = 34
cam_d.sensor_fit = "VERTICAL"
cam_d.sensor_width = 36
cam = bpy.data.objects.new("Cam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam
target = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(target)
target.location = (0, 0, 17)
tc = cam.constraints.new("TRACK_TO")
tc.target = target
tc.track_axis = "TRACK_NEGATIVE_Z"
tc.up_axis = "UP_Y"
scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24


def cam_pos(f):
    t = (f - 1) / max(FRAMES - 1, 1)
    ang = math.radians(-14 + 14 * t)           # 천천히 도는 3/4 앵글
    dist = 78 - 10 * t                            # 천천히 다가옴
    z = 2.5 + 3.5 * t                            # 올려다보는 시선에서 시작
    return (math.sin(ang) * dist, -math.cos(ang) * dist, z)


for f in (1, FRAMES):
    cam.location = cam_pos(f)
    cam.keyframe_insert("location", frame=f)
for fc in cam.animation_data.action.fcurves if hasattr(cam.animation_data.action, "fcurves") else []:
    for kp in fc.keyframe_points:
        kp.interpolation = "LINEAR"

# ───────────────────────── 렌더 설정(Cycles + OptiX) ─────────────────────────
scene.render.engine = "CYCLES"
cy = scene.cycles
cy.device = "GPU"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
cy.samples = SAMPLES
cy.use_denoising = True
cy.denoiser = "OPTIX"
cy.use_adaptive_sampling = True
cy.max_bounces = 8
cy.glossy_bounces = 6
cy.transmission_bounces = 4
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"

report = {"devices": [(d.name, d.type, d.use) for d in prefs.devices]}


def render_frame(f, path):
    scene.frame_set(f)
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)


if STILL_ONLY:
    render_frame(1, os.path.join(OUT, "building_still.png"))
else:
    fr_dir = os.path.join(OUT, "frames")
    os.makedirs(fr_dir, exist_ok=True)
    for f in range(int(arg("--start", "1")), FRAMES + 1):
        render_frame(f, os.path.join(fr_dir, f"f{f:04d}.png"))

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "building.blend"))
print("BUILDING_GN_DONE", report)
