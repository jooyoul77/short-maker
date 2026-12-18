"""파크원 타워1 — 타겟 1호기 (1층 코너·로비 기단 ~ 딥레드 X-브레이스 메가프레임) 실사 제작.

규격: 3D_BUILDING_SPEC.md (법선/이중정점/Apply Scale 점검 포함). Geometry Nodes 부품 조립 + Cycles/OptiX.
실행: blender -b --factory-startup --python scripts/three3d_parc1_target1.py -- --out <dir> [--samples 128] [--frames 72] [--still-only]
기존 clay_v1/v2·night_v1·day_pbr_v1·building_gn 은 건드리지 않는 독립 스크립트. 지형/Gorani 데이터 미사용.
"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

ARGV = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index(n) + 1] if n in ARGV else d


OUT = arg("--out", os.path.abspath("parc1_out"))
SAMPLES = int(arg("--samples", "128"))
FRAMES = int(arg("--frames", "72"))
STILL_ONLY = "--still-only" in ARGV
RES = (1080, 1920)
ASSETS = "D:/tools/3d-studio/assets"

# ── 규격 수치 (3D_BUILDING_SPEC §1~§7) ──
FULL = "--full" in ARGV               # 실제 69층(333 m) 풀스케일 모드. 1 m = 1 BU
if FULL:
    W, D = 50.0, 44.0
    FLOORS = 68                       # 로비층 + 68개 일반층 = 69층
    PITCH_Z = 4.6
    LOBBY_H = 8.2
    WIN_W, WIN_H = 2.6, 3.9           # 1 : 1.5
    CORNER_MARGIN = 3.0
    RECESS, WALL_T = 0.35, 0.40
    FIN_W, FIN_OUT = 0.18, 0.16
    MEGA_COL = 2.4
    CELL_FLOORS = 17                  # X-브레이스 한 칸 = 17개 층 (4칸 = 68층)
    SK = 2.6                          # 철골 단면 배율
    CROWN_H = 12.0                    # 크라운 (지붕 321 m + 12 m = 333 m)
    COLS = {"F": 12, "S": 10}
else:
    W, D = 24.0, 14.0
    FLOORS = 12
    PITCH_Z = 3.3
    LOBBY_H = 4.6
    WIN_W, WIN_H = 1.9, 2.85          # 1 : 1.5
    CORNER_MARGIN = 2.0               # 모서리 ~ 첫 창 가장자리
    RECESS, WALL_T = 0.20, 0.25
    FIN_W, FIN_OUT = 0.12, 0.10
    MEGA_COL = 0.9                    # 딥레드 메가 기둥 폭
    CELL_FLOORS = 4                   # X-브레이스 한 칸 = 4개 층
    SK = 1.0
    CROWN_H = 0.0
    COLS = {"F": 6, "S": 3}           # 정면(W) 열수 / 측면(D) 열수
H = LOBBY_H + FLOORS * PITCH_Z        # 풀: 321.0 (+크라운 12 = 333)
CELL_H = CELL_FLOORS * PITCH_Z
LOBBY_SETBACK = 0.6                   # 로비 유리면 후퇴(내부 큐브 1.0 m 보다 앞)
CUBE_INSET = 1.0
PLINTH_H, PLINTH_OUT = 0.9, 0.15
PODIUM = 1.6                          # 기단 대지 확장(m)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
os.makedirs(OUT, exist_ok=True)

# ───────────────── 재질 ─────────────────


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


def tex_path(folder, aid, kind):
    return f"{ASSETS}/materials/{folder}/acg_{aid}_2K-JPG/{aid}_2K-JPG_{kind}.jpg"


def pbr(name, folder, aid, scale=0.25, tint=None, tint_f=0.85, rough_mul=1.0, metal=None, contrast=False,
        solid=None, solid_gain=2.2, weather=None):
    """ambientCG CC0 PBR. Box 투영 + Object 좌표(스케일 크게, §4). tint = 곱하기 색.
    solid = 텍스처 명암만 쓰고 색은 이 값으로 고정(딥레드). weather=(얼룩, 빗물줄기) 0~1 세월감 필터."""
    m = mat_new(name)
    out = N(m, "ShaderNodeOutputMaterial", 1300, 0)
    b = N(m, "ShaderNodeBsdfPrincipled", 1000, 0)
    L(m, b, 0, out, "Surface")
    tc = N(m, "ShaderNodeTexCoord", -900, 0)
    mp = N(m, "ShaderNodeMapping", -700, 0)
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    L(m, tc, "Object", mp, "Vector")

    def img(kind, y, cs="sRGB"):
        p = tex_path(folder, aid, kind)
        if not os.path.exists(p):
            return None
        t = N(m, "ShaderNodeTexImage", -400, y)
        t.image = bpy.data.images.load(p)
        t.image.colorspace_settings.name = cs
        t.projection = "BOX"
        t.projection_blend = 0.2
        L(m, mp, 0, t, "Vector")
        return t

    def mixc(blend, fac, a_node=None, a_out=None, a_col=None, b_node=None, b_out=None, b_col=None, x=0, y=300):
        mx = N(m, "ShaderNodeMix", x, y, data_type="RGBA", blend_type=blend)
        mx.inputs["Factor"].default_value = fac
        if a_node is not None:
            L(m, a_node, a_out, mx, "A_Color")
        else:
            _sock(mx.inputs, "A_Color").default_value = (*a_col, 1)
        if b_node is not None:
            L(m, b_node, b_out, mx, "B_Color")
        else:
            _sock(mx.inputs, "B_Color").default_value = (*b_col, 1)
        return mx

    col = img("Color", 300)
    cur = (col, "Color") if col else None
    if col and solid:
        bw = N(m, "ShaderNodeRGBToBW", -250, 300)
        L(m, col, "Color", bw, 0)
        gn = N(m, "ShaderNodeMath", -100, 300, operation="MULTIPLY")
        gn.inputs[1].default_value = solid_gain
        L(m, bw, 0, gn, 0)
        mx = mixc("MULTIPLY", 1.0, a_col=solid, b_node=gn, b_out=0, x=50)
        cur = (mx, 2)
    elif col and tint:
        mx = mixc("MULTIPLY", tint_f, a_node=col, a_out="Color", b_col=tint, x=100)
        cur = (mx, 2)
    wfac = None
    if weather:
        stain, streak = weather
        # 얼룩: 저주파 노이즈 / 빗물줄기: 세로로 길게 늘인 노이즈 (오브젝트 Z = 수직)
        n1 = N(m, "ShaderNodeTexNoise", -500, 800)
        n1.inputs["Scale"].default_value = 0.35
        n1.inputs["Detail"].default_value = 8.0
        L(m, tc, "Object", n1, "Vector")
        r1 = N(m, "ShaderNodeValToRGB", -300, 800)
        r1.color_ramp.elements[0].position = 0.38
        r1.color_ramp.elements[1].position = 0.72
        L(m, n1, "Fac", r1, "Fac")
        mp2 = N(m, "ShaderNodeMapping", -700, 1000)
        mp2.inputs["Scale"].default_value = (2.2, 2.2, 0.12)
        L(m, tc, "Object", mp2, "Vector")
        n2 = N(m, "ShaderNodeTexNoise", -500, 1000)
        n2.inputs["Scale"].default_value = 1.6
        n2.inputs["Detail"].default_value = 5.0
        L(m, mp2, 0, n2, "Vector")
        r2 = N(m, "ShaderNodeValToRGB", -300, 1000)
        r2.color_ramp.elements[0].position = 0.45
        r2.color_ramp.elements[1].position = 0.70
        L(m, n2, "Fac", r2, "Fac")
        s1 = N(m, "ShaderNodeMath", -100, 800, operation="MULTIPLY")
        s1.inputs[1].default_value = stain
        L(m, r1, 0, s1, 0)
        s2 = N(m, "ShaderNodeMath", -100, 1000, operation="MULTIPLY")
        s2.inputs[1].default_value = streak
        L(m, r2, 0, s2, 0)
        ad = N(m, "ShaderNodeMath", 100, 900, operation="ADD", use_clamp=True)
        L(m, s1, 0, ad, 0)
        L(m, s2, 0, ad, 1)
        wfac = ad
        if cur:
            mw = N(m, "ShaderNodeMix", 400, 500, data_type="RGBA", blend_type="MULTIPLY")
            L(m, wfac, 0, mw, "Factor")
            L(m, cur[0], cur[1], mw, "A_Color")
            _sock(mw.inputs, "B_Color").default_value = (0.30, 0.28, 0.25, 1)   # 물때·먼지 갈색 회색
            cur = (mw, 2)
    if cur:
        L(m, cur[0], cur[1], b, "Base Color")
    ro = img("Roughness", 0, "Non-Color")
    if ro:
        rs = (ro, "Color")
        if rough_mul != 1.0:
            mu = N(m, "ShaderNodeMath", 300, 0, operation="MULTIPLY")
            mu.inputs[1].default_value = rough_mul
            L(m, ro, "Color", mu, 0)
            rs = (mu, 0)
        if wfac is not None:
            ra = N(m, "ShaderNodeMath", 500, 0, operation="ADD", use_clamp=True)
            L(m, rs[0], rs[1], ra, 0)
            wm = N(m, "ShaderNodeMath", 400, 150, operation="MULTIPLY")
            wm.inputs[1].default_value = 0.35
            L(m, wfac, 0, wm, 0)
            L(m, wm, 0, ra, 1)
            rs = (ra, 0)
        L(m, rs[0], rs[1], b, "Roughness")
    me = img("Metalness", -200, "Non-Color")
    if metal is not None:
        b.inputs["Metallic"].default_value = metal
    elif me:
        L(m, me, "Color", b, "Metallic")
    nm = img("NormalGL", -450, "Non-Color")
    if nm:
        nn = N(m, "ShaderNodeNormalMap", 300, -450)
        if solid:
            nn.inputs["Strength"].default_value = 0.35      # 도장면 반짝 얼룩 억제
        L(m, nm, "Color", nn, "Color")
        L(m, nn, 0, b, "Normal")
    return m


def make_glass():
    """§5: Metallic(1.0, rough 0.05) + Transparent → Mix 0.5, Noise(Object, 0.2)→Bump(0.3)→Normal. Transmission 미사용."""
    m = mat_new("MAT_CurtainGlass")
    out = N(m, "ShaderNodeOutputMaterial", 900, 0)
    mix = N(m, "ShaderNodeMixShader", 700, 0)
    mix.inputs["Fac"].default_value = 0.5
    met = N(m, "ShaderNodeBsdfPrincipled", 300, 150)
    met.inputs["Base Color"].default_value = (0.35, 0.50, 0.58, 1)
    met.inputs["Metallic"].default_value = 1.0
    met.inputs["Roughness"].default_value = 0.05
    tr = N(m, "ShaderNodeBsdfTransparent", 300, -200)
    tr.inputs["Color"].default_value = (1, 1, 1, 1)
    tc = N(m, "ShaderNodeTexCoord", -300, 0)
    nz = N(m, "ShaderNodeTexNoise", -100, 0)
    nz.inputs["Scale"].default_value = 0.2
    nz.inputs["Detail"].default_value = 4.0
    L(m, tc, "Object", nz, "Vector")
    bm = N(m, "ShaderNodeBump", 100, 0)
    bm.inputs["Strength"].default_value = 0.3
    L(m, nz, "Fac", bm, "Height")
    L(m, bm, 0, met, "Normal")
    L(m, met, 0, mix, 1)
    L(m, tr, 0, mix, 2)
    L(m, mix, 0, out, "Surface")
    return m


def make_simple(name, color, rough=0.5, metal=0.0, emit=None, emit_s=0.0):
    m = mat_new(name)
    out = N(m, "ShaderNodeOutputMaterial", 400, 0)
    b = N(m, "ShaderNodeBsdfPrincipled", 100, 0)
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = emit_s
    L(m, b, 0, out, "Surface")
    return m


DEEP_RED = (0.147, 0.007, 0.014)       # 파크원 딥레드 #6B1420 (sRGB 107,20,32 → 리니어)
M_WALL = make_simple("MAT_Spandrel_CleanPanel", (0.075, 0.09, 0.10), 0.28, 0.65)   # 타일 격자 제거: 매끈한 커튼월 스팬드럴
M_RED = pbr("MAT_MegaRed_PaintedMetal004", "metal_painted", "PaintedMetal004", scale=0.35,
            solid=DEEP_RED, solid_gain=1.5, metal=0.35, weather=(0.35, 0.5))
M_PLINTH = pbr("MAT_Plinth_Concrete036", "concrete_asphalt", "Concrete036", scale=0.12,
               tint=(0.50, 0.50, 0.51), tint_f=0.85, rough_mul=1.15, weather=(0.75, 0.9))
M_CORE = pbr("MAT_Core_Concrete046", "concrete_asphalt", "Concrete046", scale=0.1,
             tint=(0.25, 0.25, 0.27), tint_f=0.9, weather=(0.6, 0.8))
M_COLUMN = pbr("MAT_Column_ConcreteAged", "concrete_asphalt", "Concrete036", scale=0.16,
               tint=(0.46, 0.45, 0.44), tint_f=0.9, rough_mul=1.25, weather=(0.9, 1.0))
M_GRANITE = pbr("MAT_Granite_Curb", "stone_dark", "Marble016", scale=0.45,
                tint=(0.17, 0.17, 0.18), tint_f=0.92, rough_mul=1.3, weather=(0.4, 0.3))
M_ASPHALT = pbr("MAT_Asphalt033", "road", "Asphalt033", scale=0.3, tint=(0.55, 0.55, 0.58), tint_f=0.9,
                weather=(0.5, 0.0))
M_PLAZA = pbr("MAT_Plaza_Tiles138", "tiles", "Tiles138", scale=0.2, tint=(0.42, 0.42, 0.44), tint_f=0.9,
              weather=(0.5, 0.3))
M_SIDEWALK = pbr("MAT_Sidewalk_Concrete034", "concrete_asphalt", "Concrete034", scale=0.15,
                 tint=(0.16, 0.16, 0.17), tint_f=1.0, weather=(0.7, 0.2))
M_GUTTER = make_simple("MAT_Gutter", (0.012, 0.012, 0.014), 0.8)
M_GLASS = make_glass()
M_FRAME = make_simple("MAT_Frame", (0.05, 0.055, 0.06), 0.35, 0.8)
M_RAIL = make_simple("MAT_Rail", (0.07, 0.07, 0.075), 0.4, 0.9)
M_AC = make_simple("MAT_AC", (0.62, 0.64, 0.64), 0.45, 0.3)
M_ROOF = make_simple("MAT_Roof", (0.30, 0.30, 0.30), 0.8)
M_TANK = make_simple("MAT_Tank", (0.20, 0.30, 0.34), 0.5, 0.6)
M_NEIGH = make_simple("MAT_Neigh", (0.16, 0.17, 0.19), 0.35, 0.3)
M_LOBBY_WASH = make_simple("MAT_LobbyWash", (0.9, 0.7, 0.45), 0.6, 0.0, emit=(1.0, 0.72, 0.42), emit_s=1.2)
M_LOBBY_WALL = make_simple("MAT_LobbyWall", (0.025, 0.027, 0.032), 0.5)
M_LOBBY_FLOOR = make_simple("MAT_LobbyFloor", (0.02, 0.02, 0.024), 0.08, 0.0)


def make_lobby_glass():
    """로비 전용: 어둡고 투명한 유리(반사 25 % + 투과 75 %) → 내부 기둥·조명이 비친다. §5 구조(Mix+Bump) 그대로, 색·금속성만 다름."""
    m = make_glass()
    m.name = "MAT_LobbyGlass"
    nd = m.node_tree.nodes
    for n in nd:
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Base Color"].default_value = (0.015, 0.025, 0.032, 1)
            n.inputs["Metallic"].default_value = 0.0
            n.inputs["Roughness"].default_value = 0.04
        elif n.type == "MIX_SHADER":
            n.inputs["Fac"].default_value = 0.25
    return m


M_LOBBY_GLASS = make_lobby_glass()
# 로비 내부 발광은 유리 믹스와 분리된 별도 레이어(§5)
M_LOBBY_GLOW = make_simple("MAT_LobbyGlow", (0.9, 0.7, 0.45), 0.6, 0.0, emit=(1.0, 0.74, 0.46), emit_s=11.0)

# ───────────────── 부품(bmesh) ─────────────────
PARTS = []


def box(bm, cx, cy, cz, sx, sy, sz, mi=0, rot_y=0.0):
    r = bmesh.ops.create_cube(bm, size=1.0)
    v = r["verts"]
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=v)
    if rot_y:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(rot_y, 3, "Y"), verts=v)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=v)
    for f in {f for x in v for f in x.link_faces}:
        f.material_index = mi


def cyl(bm, cx, cy, cz, r, h, mi=0, seg=24):
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h,
                                matrix=Matrix.Translation((cx, cy, cz)))
    for f in {f for x in res["verts"] for f in x.link_faces}:
        f.material_index = mi


def part(name, build, mats):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.hide_render = True
    ob.hide_viewport = True
    PARTS.append(ob)
    return ob


def col_centers(face_w, cols):
    """모서리 여백(창 가장자리 2.0 m) 지킨 창 중심 X 위치."""
    first = -face_w / 2 + CORNER_MARGIN + WIN_W / 2
    if cols == 1:
        return [0.0]
    step = (face_w - 2 * (CORNER_MARGIN + WIN_W / 2)) / (cols - 1)
    return [first + i * step for i in range(cols)]


def floor_module(face_w, cols, mode):
    """한 층 모듈. 바깥면 y=0, 안쪽 +Y. 층 하단 z=0. mode: win | panel(상단 변주/기계층)."""
    xs = col_centers(face_w, cols)

    def build(bm):
        wallL, wallR = -face_w / 2 + MEGA_COL, face_w / 2 - MEGA_COL
        yc = WALL_T / 2
        # spandrel 하부 + 상부(창 아래 0.45·위 0 → 창이 윗슬래브까지 닿지 않게 0.0 높이 생략)
        sp_h = PITCH_Z - WIN_H
        if mode == "panel":
            box(bm, 0, yc, PITCH_Z / 2, wallR - wallL, WALL_T, PITCH_Z, 0)
            # 패널 교차(상단 변주): 얕은 사선 리브
            for sx in (-1, 1):
                box(bm, 0, -0.04, PITCH_Z / 2, min((wallR - wallL) * 0.52, 3.4), 0.08, 0.14, 2, rot_y=sx * math.radians(38))
        else:
            box(bm, 0, yc, sp_h / 2, wallR - wallL, WALL_T, sp_h, 0)
            # 피어(창 사이 벽체)
            edges = [wallL] + [(a + b) / 2 for a, b in zip(xs[:-1], xs[1:])] + [wallR]
            lo = wallL
            for i, x in enumerate(xs):
                hi = x - WIN_W / 2
                if hi - lo > 0.01:
                    box(bm, (lo + hi) / 2, yc, sp_h + WIN_H / 2, hi - lo, WALL_T, WIN_H, 0)
                lo = x + WIN_W / 2
            if wallR - lo > 0.01:
                box(bm, (lo + wallR) / 2, yc, sp_h + WIN_H / 2, wallR - lo, WALL_T, WIN_H, 0)
            # 윗면 가로띠(창 위 0.0 → 슬래브 라인) 와 유리/창틀
            for x in xs:
                # 유리: recess 0.20 안쪽 (재질 1)
                box(bm, x, RECESS, sp_h + WIN_H / 2, WIN_W - 0.12, 0.03, WIN_H - 0.12, 1)
                # 창틀 4면 (재질 2)
                box(bm, x, RECESS - 0.03, sp_h + 0.03, WIN_W, 0.09, 0.06, 2)
                box(bm, x, RECESS - 0.03, sp_h + WIN_H - 0.03, WIN_W, 0.09, 0.06, 2)
                box(bm, x - WIN_W / 2 + 0.03, RECESS - 0.03, sp_h + WIN_H / 2, 0.06, 0.09, WIN_H, 2)
                box(bm, x + WIN_W / 2 - 0.03, RECESS - 0.03, sp_h + WIN_H / 2, 0.06, 0.09, WIN_H, 2)
            # 멀리언 핀: 폭 0.12, 바깥 돌출 0.10 (피어 중심)
            for ex in edges[1:-1]:
                box(bm, ex, -FIN_OUT / 2, PITCH_Z / 2, FIN_W, FIN_OUT, PITCH_Z, 2)
        # 층 슬래브 라인(바깥 돌출 0.04)
        box(bm, 0, -0.02, 0.06, wallR - wallL, 0.04, 0.12, 2)
    return part(f"PART_Floor_{mode}_{cols}", build, [M_WALL, M_GLASS, M_FRAME])


def part_xbrace(bay_w, cell_h):
    ang = math.atan2(cell_h, bay_w)
    ln = math.hypot(bay_w, cell_h) - 0.4 * SK

    def build(bm):
        for sgn in (1, -1):
            box(bm, 0, -0.30 * SK, 0, ln, 0.60 * SK, 0.55 * SK, 0, rot_y=sgn * ang)
        box(bm, 0, -0.35 * SK, 0, 0.9 * SK, 0.70 * SK, 0.9 * SK, 0)       # 교차 노드(gusset)
    return part(f"PART_X_{bay_w:.0f}", build, [M_RED])


def part_beam(face_w):
    def build(bm):
        box(bm, 0, -0.30 * SK, 0, face_w, 0.60 * SK, 0.8 * SK, 0)
    return part(f"PART_Belt_{face_w:.0f}", build, [M_RED])


CORNER_EXT = 0.60 * SK                      # 정면/후면 철골이 모서리 빈 사각(0.6x0.6)을 채워 두 면이 맞물리게 함


def part_corner_col(h):
    """정/후면 끝 기둥: 바깥으로 CORNER_EXT 연장 → 모서리 끝선이 측면 기둥 바깥면과 정확히 일치."""
    def build(bm):
        box(bm, -CORNER_EXT / 2, -0.15 * SK, h / 2, MEGA_COL + CORNER_EXT, MEGA_COL + 0.3 * SK, h, 0)
    return part(f"PART_CornerCol_{h:.0f}", build, [M_RED])


def part_column(h, mi_pos=0):
    def build(bm):
        box(bm, 0, -0.15 * SK, h / 2, MEGA_COL, MEGA_COL + 0.3 * SK, h, 0)
    return part(f"PART_Col_{h:.0f}", build, [M_RED])


LOBBY_DEPTH_END = 5.0                 # 로비 내부 깊이(외벽 기준 y). 로비 코어 큐브는 이 안쪽부터


def part_lobby(face_w):
    """하단 변주: 어두운 투명 로비 유리 + 멀리언 + 내부 기둥/천장 조명(깊이감), 화강암 기단 띠."""
    def build(bm):
        y = LOBBY_SETBACK
        gw = face_w - 2 * MEGA_COL
        # 기단 띠: 크림 판 대신 어두운 화강암(재질 1), 유리면에서 0.15 돌출
        box(bm, 0, y - PLINTH_OUT / 2 + 0.05, PLINTH_H / 2, gw, PLINTH_OUT + 0.1, PLINTH_H, 1)
        gh = LOBBY_H - PLINTH_H - 0.7
        box(bm, 0, y, PLINTH_H + gh / 2, gw, 0.04, gh, 2)                  # 로비 유리 (재질 2)
        n = max(2, int(gw / 2.4))
        for i in range(n + 1):                                              # 멀리언
            box(bm, -gw / 2 + gw * i / n, y - 0.05, PLINTH_H + gh / 2, 0.12, 0.14, gh, 3)
        box(bm, 0, y - 0.15, LOBBY_H - 0.35, gw, 0.45, 0.7, 4)             # 처마보(캐노피 빔)
        box(bm, 0, y + 0.02, PLINTH_H + 0.05, gw, 0.18, 0.1, 3)            # 하부 레일
        # ── 내부 (코너 4.5 m 는 인접 면과 겹치므로 비움) ──
        ix = gw - 2 * (LOBBY_DEPTH_END - y) + 2.0
        dep = LOBBY_DEPTH_END - y
        cy = (y + LOBBY_DEPTH_END) / 2
        box(bm, 0, cy, PLINTH_H + 0.02, gw - 1.0, dep, 0.04, 7)            # 윤기 나는 어두운 바닥
        box(bm, 0, cy, LOBBY_H - 0.9, gw - 1.0, dep, 0.3, 6)               # 천장판
        for k in range(3):                                                  # 천장 조명띠 (재질 5, 발광)
            box(bm, 0, y + 0.9 + k * 1.35, LOBBY_H - 1.07, gw - 1.6, 0.22, 0.04, 5)
        box(bm, 0, LOBBY_DEPTH_END - 0.05, PLINTH_H + gh / 2 - 0.3, ix, 0.04, gh - 1.0, 9)   # 안쪽 벽 은은한 워시(기둥 실루엣용)
        nc = max(2, int(ix / 4.5))
        for i in range(nc + 1):                                             # 내부 기둥
            cyl(bm, -ix / 2 + ix * i / nc, 2.9, (PLINTH_H + LOBBY_H - 0.9) / 2, 0.34,
                LOBBY_H - 0.9 - PLINTH_H, 8, 24)
    return part(f"PART_Lobby_{face_w:.0f}", build,
                [M_PLINTH, M_GRANITE, M_LOBBY_GLASS, M_FRAME, M_PLINTH, M_LOBBY_GLOW, M_LOBBY_WALL, M_LOBBY_FLOOR,
                 M_COLUMN, M_LOBBY_WASH])


def part_lobby_col():
    def build(bm):
        cyl(bm, 0, 0.0, LOBBY_H / 2, 0.32, LOBBY_H, 0, 32)
    return part("PART_LobbyCol", build, [M_COLUMN])


def part_ac():
    def build(bm):
        box(bm, 0, 0, 0.5, 1.2, 0.8, 1.0, 0)
        box(bm, 0, -0.41, 0.5, 0.9, 0.03, 0.7, 0)
        cyl(bm, 0, -0.45, 0.5, 0.3, 0.04, 0)
        box(bm, 0, 0, 0.04, 1.3, 0.9, 0.08, 0)
    return part("PART_AC", build, [M_AC])


def part_post():
    def build(bm):
        box(bm, 0, 0, 0.5, 0.06, 0.06, 1.0, 0)
    return part("PART_Post", build, [M_RAIL])


def part_tank():
    def build(bm):
        cyl(bm, 0, 0, 1.4, 1.4, 2.4, 0, 32)
        for sx in (-1, 1):
            for sy in (-1, 1):
                box(bm, sx * 1.0, sy * 1.0, 0.1, 0.1, 0.1, 0.8, 0)
    return part("PART_Tank", build, [M_TANK])


def part_antenna():
    def build(bm):
        cyl(bm, 0, 0, 3.0, 0.07, 6.0, 0, 12)
        cyl(bm, 0, 0, 0.3, 0.18, 0.6, 0, 12)
    return part("PART_Antenna", build, [M_RAIL])


# ───────────────── Geometry Nodes 헬퍼 ─────────────────


class G:
    def __init__(self, name):
        self.t = bpy.data.node_groups.new(name, "GeometryNodeTree")
        self.t.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        self.t.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        self.i = self.t.nodes.new("NodeGroupInput")
        self.o = self.t.nodes.new("NodeGroupOutput")
        self.o.location = (2600, 0)
        self.x = 0
        self.items = []

    def n(self, typ, **kw):
        node = self.t.nodes.new(typ)
        node.location = (self.x, (len(self.t.nodes) % 5) * -200)
        self.x += 160
        for k, v in kw.items():
            setattr(node, k, v)
        return node

    def link(self, a, ao, b, bi):
        self.t.links.new(_sock(a.outputs, ao), _sock(b.inputs, bi))

    def val(self, node, name, v):
        node.inputs[name].default_value = v

    def line(self, count, start, offset):
        """Array 역할: Mesh Line(count, offset) → 점."""
        ml = self.n("GeometryNodeMeshLine")
        ml.mode = "OFFSET"
        self.val(ml, "Count", count)
        self.val(ml, "Start Location", start)
        self.val(ml, "Offset", offset)
        mp = self.n("GeometryNodeMeshToPoints")
        self.link(ml, 0, mp, "Mesh")
        return mp

    def grid_pts(self, nx, ny, sx, sy, center, rot=(0, 0, 0)):
        gr = self.n("GeometryNodeMeshGrid")
        self.val(gr, "Size X", sx)
        self.val(gr, "Size Y", sy)
        self.val(gr, "Vertices X", nx)
        self.val(gr, "Vertices Y", ny)
        tr = self.n("GeometryNodeTransform")
        self.val(tr, "Rotation", rot)
        self.val(tr, "Translation", center)
        self.link(gr, 0, tr, "Geometry")
        mp = self.n("GeometryNodeMeshToPoints")
        self.link(tr, 0, mp, "Mesh")
        return mp

    def inst(self, pts, ob, rot=(0, 0, 0), scale=(1, 1, 1)):
        oi = self.n("GeometryNodeObjectInfo")
        oi.transform_space = "ORIGINAL"   # 면 오브젝트 회전에 부품이 같이 돌아가야 측·후면이 바르게 선다
        self.val(oi, "Object", ob)
        ip = self.n("GeometryNodeInstanceOnPoints")
        self.link(pts, 0, ip, "Points")
        self.link(oi, "Geometry", ip, "Instance")
        self.val(ip, "Rotation", rot)
        self.val(ip, "Scale", scale)
        self.items.append(ip)
        return ip

    def cube(self, size, center, mat):
        c = self.n("GeometryNodeMeshCube")
        self.val(c, "Size", size)
        tr = self.n("GeometryNodeTransform")
        self.val(tr, "Translation", center)
        self.link(c, 0, tr, "Geometry")
        sm = self.n("GeometryNodeSetMaterial")
        self.val(sm, "Material", mat)
        self.link(tr, 0, sm, "Geometry")
        self.items.append(sm)
        return sm

    def finish(self):
        j = self.n("GeometryNodeJoinGeometry")
        for it in self.items:
            self.link(it, 0, j, "Geometry")
        rl = self.n("GeometryNodeRealizeInstances")
        self.link(j, 0, rl, "Geometry")
        self.link(rl, 0, self.o, "Geometry")
        return self.t


def gn_object(name, group, rot_z=0.0):
    ob = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    scene.collection.objects.link(ob)
    ob.rotation_euler = (0, 0, math.radians(rot_z))
    md = ob.modifiers.new("GN", "NODES")
    md.node_group = group
    return ob


# ── 면별 GN: 정면(-Y 기준, 거리 dist) ──
def face_group(tag, face_w, dist):
    cols = COLS[tag]
    g = G(f"GN_Face_{tag}")
    z0 = LOBBY_H
    f_win = floor_module(face_w, cols, "win")
    f_pan = floor_module(face_w, cols, "panel")
    # 층 모듈 Array + 하단/중간/상단 변주 (§3): 0~5 창, 6 기계층 패널, 7~9 창, 10~11 상단 패널
    if FULL:   # 17층마다 기계층 패널, 최상 2개 층 패널
        pan = {16, 33, 50, 66, 67}
        runs, cur = [], None
        for fl in range(FLOORS):
            kind = "p" if fl in pan else "w"
            if cur and cur[0] == kind:
                cur[2] += 1
            else:
                cur = [kind, fl, 1]
                runs.append(cur)
        layers = [(st, cnt, f_pan if k == "p" else f_win) for k, st, cnt in runs]
    else:
        layers = ((0, 6, f_win), (6, 1, f_pan), (7, 3, f_win), (10, 2, f_pan))
    for start, cnt, prt in layers:
        pts = g.line(cnt, (0, -dist / 2, z0 + start * PITCH_Z), (0, 0, PITCH_Z))
        g.inst(pts, prt)
    # 로비(하단 변주) + 일부 기둥 생략(3번째 생략)
    lob = part_lobby(face_w)
    pts = g.line(1, (0, -dist / 2, 0), (0, 0, 1))
    g.inst(pts, lob)
    lc = part_lobby_col()
    nlc = 5 if tag == "F" else 3
    xs = [-face_w / 2 + MEGA_COL + (face_w - 2 * MEGA_COL) * i / (nlc - 1) for i in range(nlc)]
    xs = [x for i, x in enumerate(xs) if not (i == 2 and tag == "F")]
    for x in xs[1:-1] if tag == "S" else xs[1:-1]:
        pts = g.line(1, (x, -dist / 2 + LOBBY_SETBACK - 0.45, 0), (0, 0, 1))
        g.inst(pts, lc)
    # 메가프레임: 기둥 3개(양끝+중앙) · 벨트 · X-브레이스 (셀 3개 = 12층)
    col_p = part_column(H)
    if tag == "F":
        cc = part_corner_col(H)
        for x, sgn in ((-face_w / 2 + MEGA_COL / 2, 1), (face_w / 2 - MEGA_COL / 2, -1)):
            pts = g.line(1, (x, -dist / 2, 0), (0, 0, 1))
            g.inst(pts, cc, scale=(sgn, 1, 1))       # 우측 기둥은 X 반전 → 바깥쪽 연장
    else:
        for x in (-face_w / 2 + MEGA_COL / 2, face_w / 2 - MEGA_COL / 2):
            pts = g.line(1, (x, -dist / 2, 0), (0, 0, 1))
            g.inst(pts, col_p)
    nbay = 2
    bay_w = (face_w - MEGA_COL) / nbay
    pts = g.line(1, (0, -dist / 2, LOBBY_H), (0, 0, 1))
    g.inst(pts, part_column(CELL_H * 3, 0), rot=(0, 0, 0)) if False else None
    mid = part_column(FLOORS * PITCH_Z)
    pts = g.line(1, (0, -dist / 2, LOBBY_H), (0, 0, 1))
    g.inst(pts, mid)
    belt = part_beam(face_w + 2 * CORNER_EXT if tag == "F" else face_w)
    pts = g.line(FLOORS // CELL_FLOORS + 1, (0, -dist / 2, LOBBY_H), (0, 0, CELL_H))
    g.inst(pts, belt)
    xp = part_xbrace(bay_w - MEGA_COL / 2, CELL_H - 0.8 * SK)
    for b in range(nbay):
        cx = -face_w / 2 + MEGA_COL / 2 + bay_w / 2 + b * bay_w + (MEGA_COL / 2 if b else 0) - (MEGA_COL / 4)
        pts = g.line(FLOORS // CELL_FLOORS, (cx, -dist / 2, LOBBY_H + CELL_H / 2), (0, 0, CELL_H))
        g.inst(pts, xp)
    return g.finish()


# ── 기단·난간·옥탑·내부 차단 큐브 ──
def plinth_group():
    g = G("GN_Plinth")
    g.cube((W + 2 * PODIUM, D + 2 * PODIUM, PLINTH_H), (0, 0, PLINTH_H / 2 - 0.0), M_PLINTH)   # 기단 슬래브
    g.cube((6.0, 2.6, 0.45), (-W / 2 + 4.0, -D / 2 - PODIUM - 1.1, 0.225), M_PLINTH)           # 코너 앞 계단
    g.cube((6.0, 2.6, 0.2), (-W / 2 + 4.0, -D / 2 - PODIUM - 1.1, 0.1), M_PLINTH)
    return g.finish()


def railing_group():
    g = G("GN_Railing")
    rect = g.n("GeometryNodeCurvePrimitiveQuadrilateral")
    g.val(rect, "Width", W + 2 * PODIUM - 0.4)
    g.val(rect, "Height", D + 2 * PODIUM - 0.4)
    rs = g.n("GeometryNodeResampleCurve")
    rs.inputs["Mode"].default_value = "Length"
    g.val(rs, "Length", 0.9)
    g.link(rect, 0, rs, "Curve")
    cp = g.n("GeometryNodeCurveToPoints")
    cp.mode = "EVALUATED"
    g.link(rs, 0, cp, "Curve")
    tr0 = g.n("GeometryNodeTransform")
    g.val(tr0, "Translation", (0, 0, PLINTH_H))
    g.link(cp, "Points", tr0, "Geometry")
    g.inst(tr0, part_post())
    circ = g.n("GeometryNodeCurvePrimitiveCircle")
    g.val(circ, "Resolution", 8)
    g.val(circ, "Radius", 0.03)
    for z in (PLINTH_H + 0.5, PLINTH_H + 1.0):
        tr = g.n("GeometryNodeTransform")
        g.val(tr, "Translation", (0, 0, z))
        g.link(rect, 0, tr, "Geometry")
        c2m = g.n("GeometryNodeCurveToMesh")
        g.link(tr, 0, c2m, "Curve")
        g.link(circ, 0, c2m, "Profile Curve")
        sm = g.n("GeometryNodeSetMaterial")
        g.val(sm, "Material", M_RAIL)
        g.link(c2m, 0, sm, "Geometry")
        g.items.append(sm)
    return g.finish()


def roof_group():
    g = G("GN_Rooftop")
    # 옥상 슬래브 + 파라펫(Inset 0.6 → 0.5 오목): 바깥 띠 폭 0.6, 높이 0.5
    T, PH = 0.6, 0.5
    g.cube((W, D, 0.3), (0, 0, H - 0.15 + 0.0), M_ROOF)                              # 옥상면(오목 바닥)
    g.cube((W, T, PH), (0, -D / 2 + T / 2, H + PH / 2 - 0.3), M_PLINTH)
    g.cube((W, T, PH), (0, D / 2 - T / 2, H + PH / 2 - 0.3), M_PLINTH)
    g.cube((T, D - 2 * T, PH), (-W / 2 + T / 2, 0, H + PH / 2 - 0.3), M_PLINTH)
    g.cube((T, D - 2 * T, PH), (W / 2 - T / 2, 0, H + PH / 2 - 0.3), M_PLINTH)
    if FULL:   # 크라운: 2단 셋백 + 딥레드 프레임 링 (321 → 333 m)
        g.cube((W - 6.0, D - 6.0, 7.0), (0, 0, H + 3.5), M_FRAME)
        g.cube((W - 22.0, D - 22.0, CROWN_H - 7.0), (0, 0, H + 7.0 + (CROWN_H - 7.0) / 2), M_FRAME)
        g.cube((W - 4.0, D - 4.0, 1.0), (0, 0, H + 7.0), M_RED)
        g.cube((W - 20.0, D - 20.0, 0.8), (0, 0, H + CROWN_H - 0.4), M_RED)
        return g.finish()
    g.cube((5.0, 4.0, 2.8), (-W / 2 + 5.0, 1.5, H + 1.4 - 0.0), M_CORE)             # 기계실
    pts = g.line(3, (W / 2 - 8.0, -2.0, H), (2.6, 0, 0))                             # 실외기 3
    g.inst(pts, part_ac())
    pts = g.line(1, (W / 2 - 4.5, 2.2, H), (0, 0, 1))                                # 물탱크
    g.inst(pts, part_tank())
    pts = g.line(1, (-W / 2 + 2.5, -2.5, H), (0, 0, 1))                              # 안테나 6 m
    g.inst(pts, part_antenna())
    return g.finish()


def make_obj_mesh(name, w, d, h, loc, mat, bevel=0.0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    box(bm, 0, 0, 0, w, d, h, 0)
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect="EDGES")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    ob.location = loc
    return ob


# 면(4) : 정면 -Y, 우 +X, 후 +Y, 좌 -X
face_F = face_group("F", W, D)
face_S = face_group("S", D, W)
BLD = [gn_object("BLD_Face_Front", face_F, 0), gn_object("BLD_Face_Right", face_S, 90),
       gn_object("BLD_Face_Back", face_F, 180), gn_object("BLD_Face_Left", face_S, 270)]
BLD += [gn_object("BLD_Plinth", plinth_group()), gn_object("BLD_Railing", railing_group()),
        gn_object("BLD_Rooftop", roof_group())]
# 내부 차단 큐브 §6 : 외곽에서 1.0 m 안쪽, 건물 전체 높이
# 로비 구간은 안쪽(LOBBY_DEPTH_END)으로 물려 내부 깊이를 만들고, 그 위는 규격대로 1.0 m 안쪽 큐브
CUBE = make_obj_mesh("BLD_InnerBlockCube", W - 2 * CUBE_INSET, D - 2 * CUBE_INSET, H - LOBBY_H,
                     (0, 0, LOBBY_H + (H - LOBBY_H) / 2), M_CORE)
CUBE_LOBBY = make_obj_mesh("BLD_LobbyCore", W - 2 * LOBBY_DEPTH_END, D - 2 * LOBBY_DEPTH_END, LOBBY_H,
                           (0, 0, LOBBY_H / 2), M_LOBBY_WALL)
# 상부 매스(메가프레임 뒤 벽체 지지): 외곽 0.25 안쪽 얇은 코어 대신 큐브만 사용

# 주변·지면: 도로(아스팔트) < 화강암 연석(두께·모따기) < 보도 < 광장. 연석 안쪽 접지 틈에 어두운 거터 띠(접촉 AO)
ROAD_Z = -0.14                          # 도로 노면
SW_, SD_ = W + 2 * PODIUM + 22, D + 2 * PODIUM + 22     # 보도 크기
CURB_W, CURB_TOP = 0.30, 0.05
ground = make_obj_mesh("Street", 3000 if FULL else 400, 3000 if FULL else 400, 0.4, (0, 0, ROAD_Z - 0.2), M_ASPHALT)
side = make_obj_mesh("Sidewalk", SW_, SD_, 0.4, (0, 0, 0.02 - 0.2), M_SIDEWALK)
plaza = make_obj_mesh("Plaza", W + 2 * PODIUM + 16, D + 2 * PODIUM + 16, 0.1, (0, 0, -0.01), M_PLAZA)
curb_h = CURB_TOP - ROAD_Z
for nm, (w_, d_, x_, y_) in {
        "N": (SW_ + 2 * CURB_W, CURB_W, 0, SD_ / 2 + CURB_W / 2), "S": (SW_ + 2 * CURB_W, CURB_W, 0, -SD_ / 2 - CURB_W / 2),
        "E": (CURB_W, SD_, SW_ / 2 + CURB_W / 2, 0), "W": (CURB_W, SD_, -SW_ / 2 - CURB_W / 2, 0)}.items():
    make_obj_mesh("Curb_" + nm, w_, d_, curb_h, (x_, y_, ROAD_Z + curb_h / 2), M_GRANITE, bevel=0.035)
    gx = 0.55 if nm in "EW" else 0.0
    gy = 0.55 if nm in "NS" else 0.0
    sgx = {"E": 1, "W": -1}.get(nm, 0)
    sgy = {"N": 1, "S": -1}.get(nm, 0)
    make_obj_mesh("Gutter_" + nm, w_ + (0 if nm in "EW" else 1.0) + gx, d_ + gy, 0.02,
                  (x_ + sgx * (CURB_W / 2 + 0.275), y_ + sgy * (CURB_W / 2 + 0.275), ROAD_Z + 0.006), M_GUTTER)
for nm, (x, y, w, d, h) in ({} if FULL else {"N1": (-52, -10, 24, 18, 80), "N2": (50, -16, 22, 18, 46), "N3": (-6, -92, 70, 16, 90),
                            "N4": (70, 40, 26, 22, 60)}).items():
    make_obj_mesh("Neighbor_" + nm, w, d, h, (x, y, h / 2), M_NEIGH)


# ── 풀스케일 스케일 기준 소품: 가로수(약 9 m)·승용차(4.5x1.8x1.5 m)·사람(1.75 m). 건물 아님 ──
if FULL:
    M_BARK = make_simple("MAT_Bark", (0.05, 0.035, 0.025), 0.9)
    M_LEAF = make_simple("MAT_LeafMuted", (0.035, 0.06, 0.03), 0.8)
    M_CAR = [make_simple(f"MAT_Car{i}", c, 0.25, 0.6) for i, c in enumerate(
        [(0.02, 0.02, 0.025), (0.55, 0.55, 0.57), (0.12, 0.02, 0.02), (0.04, 0.06, 0.12)])]
    M_PERSON = make_simple("MAT_Person", (0.04, 0.045, 0.06), 0.7)

    def prop_tree(x, y):
        h = 8.5 + (hash((round(x), round(y))) % 5) * 0.4
        me = bpy.data.meshes.new("Tree")
        bm = bmesh.new()
        cyl(bm, 0, 0, h * 0.3, 0.22, h * 0.6, 0, 10)
        for k, (dx, dy, dz, r) in enumerate([(0, 0, h * 0.72, 2.6), (1.1, 0.6, h * 0.62, 1.9), (-1.0, -0.5, h * 0.85, 1.8)]):
            res = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r, matrix=Matrix.Translation((dx, dy, dz)))
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = 1
        for f in bm.faces:
            f.smooth = True
        bm.to_mesh(me)
        bm.free()
        me.materials.append(M_BARK)
        me.materials.append(M_LEAF)
        ob = bpy.data.objects.new("Prop_Tree", me)
        scene.collection.objects.link(ob)
        ob.location = (x, y, 0.02)

    def prop_car(x, y, rot, mi):
        me = bpy.data.meshes.new("Car")
        bm = bmesh.new()
        box(bm, 0, 0, 0.55, 4.5, 1.8, 0.75, 0)
        box(bm, -0.2, 0, 1.2, 2.5, 1.6, 0.6, 0)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(M_CAR[mi % len(M_CAR)])
        ob = bpy.data.objects.new("Prop_Car", me)
        scene.collection.objects.link(ob)
        ob.location = (x, y, ROAD_Z)
        ob.rotation_euler = (0, 0, math.radians(rot))

    def prop_person(x, y):
        me = bpy.data.meshes.new("Person")
        bm = bmesh.new()
        cyl(bm, 0, 0, 0.85, 0.2, 1.5, 0, 12)
        res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.12, matrix=Matrix.Translation((0, 0, 1.63)))
        bm.to_mesh(me)
        bm.free()
        me.materials.append(M_PERSON)
        ob = bpy.data.objects.new("Prop_Person", me)
        scene.collection.objects.link(ob)
        ob.location = (x, y, 0.02)

    tx_edge, ty_edge = -SW_ / 2 + 2.5, -SD_ / 2 + 2.5
    for i in range(-3, 4):
        prop_tree(tx_edge, i * 10.0 + 5)
        if i > -3:
            prop_tree(i * 10.0 - 5, ty_edge)
    for i, (cx, cy, rot) in enumerate([(-SW_ / 2 - 9, -30, 90), (-SW_ / 2 - 9, 5, 90), (-SW_ / 2 - 13, 40, 270),
                                       (-80, -SD_ / 2 - 9, 0), (10, -SD_ / 2 - 9, 0), (-35, -SD_ / 2 - 14, 180)]):
        prop_car(cx, cy, rot, i)
    for px, py in [(-W / 2 - 5.5, -D / 2 - 6.5), (-W / 2 - 7.0, -D / 2 - 7.5), (-W / 2 + 1.5, -D / 2 - 9.0), (-W / 2 - 12.0, -D / 2 - 3.0)]:
        prop_person(px, py)

# ───────────────── §1 마감 점검 (realize → bmesh 법선/이중정점/스케일) ─────────────────
dg = bpy.context.evaluated_depsgraph_get()
dg.update()
check = {"parts": {}, "totals": {}}
tot_faces = tot_out = tot_dups = 0
bad_scale = []
bake_log = {}
for ob in [o for o in scene.objects if o.name.startswith("BLD_") or o.name.startswith("Neighbor_")]:
    if ob.scale[:] != (1.0, 1.0, 1.0):
        bad_scale.append(ob.name)
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)          # Shift+N
    n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)   # Merge by Distance
    dups = n0 - len(bm.verts)
    if ob.name.startswith("BLD_") and ob.modifiers:
        # 정리 결과를 실제 모델에 반영: GN 모디파이어를 제거하고 정리된 메쓰로 교체(재질 슬롯 유지)
        bm.to_mesh(me)
        ob.modifiers.clear()
        ob.data = me
        wv_ = [ob.matrix_world @ v.co for v in bm.verts]
        xs_ = [v.x for v in wv_]
        ys_ = [v.y for v in wv_]
        bake_log[ob.name] = {"verts_before": n0, "verts_after": len(bm.verts),
                             "bbox_x": [round(min(xs_), 2), round(max(xs_), 2)],
                             "bbox_y": [round(min(ys_), 2), round(max(ys_), 2)]}
    # 바깥향 비율: 연결 섬 단위(대부분 볼록 프리미티브) 무게중심 기준
    bm.faces.ensure_lookup_table()
    seen, ok, tot = set(), 0, 0
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        isl, stack = [], [f0]
        seen.add(f0.index)
        while stack:
            f = stack.pop()
            isl.append(f)
            for e in f.edges:
                for lf in e.link_faces:
                    if lf.index not in seen:
                        seen.add(lf.index)
                        stack.append(lf)
        c = sum((f.calc_center_median() for f in isl), Vector()) / len(isl)
        for f in isl:
            tot += 1
            if (f.calc_center_median() - c).dot(f.normal) > -1e-6:
                ok += 1
    check["parts"][ob.name] = {"faces": tot, "outward": ok, "dup_verts": dups}
    tot_faces += tot
    tot_out += ok
    tot_dups += dups
    bm.free()
    if ob.data is not me:
        bpy.data.meshes.remove(me)
for ob in PARTS + [CUBE, CUBE_LOBBY]:
    if ob.scale[:] != (1.0, 1.0, 1.0):
        bad_scale.append(ob.name)
check["baked"] = bake_log
check["totals"] = {"faces": tot_faces, "outward": tot_out, "outward_pct": round(100.0 * tot_out / max(tot_faces, 1), 2),
                   "doubles_removed_count": tot_dups, "non_unit_scale": bad_scale}
check["window"] = {"w": WIN_W, "h": WIN_H, "ratio": round(WIN_H / WIN_W, 2),
                   "area_ratio_front": round(WIN_W * WIN_H / (PITCH_Z * (col_centers(W, COLS["F"])[1] - col_centers(W, COLS["F"])[0])), 3),
                   "area_ratio_side": round(WIN_W * WIN_H / (PITCH_Z * (col_centers(D, COLS["S"])[1] - col_centers(D, COLS["S"])[0])), 3),
                   "recess": RECESS, "corner_margin": CORNER_MARGIN, "H": H}
print("SPEC_CHECK", json.dumps(check["totals"]))
print("BAKED", json.dumps(check["baked"]))

# ───────────────── 하늘·조명 ─────────────────
world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
wn = world.node_tree.nodes
wn.clear()
env = wn.new("ShaderNodeTexEnvironment")
if not FULL:
    env.image = bpy.data.images.load(f"{ASSETS}/hdri/city_day/ph_wide_street_01_4K.hdr")
mp = wn.new("ShaderNodeMapping")
mp.inputs["Rotation"].default_value = (0, 0, math.radians(float(arg("--hdri-rot", "200"))))
tcw = wn.new("ShaderNodeTexCoord")
bg = wn.new("ShaderNodeBackground")
bg.inputs["Strength"].default_value = 1.0
wo = wn.new("ShaderNodeOutputWorld")
world.node_tree.links.new(tcw.outputs["Generated"], mp.inputs["Vector"])
world.node_tree.links.new(mp.outputs[0], env.inputs["Vector"])
world.node_tree.links.new(env.outputs[0], bg.inputs["Color"])
if FULL:
    # HDRI(나무·주택 비침) 대신 절차적 하늘: 지평선 연한 백색 → 천정 청색 그라데이션 + 은은한 구름 노이즈(방향 기준)
    wl = world.node_tree.links
    sp = wn.new("ShaderNodeSeparateXYZ")
    wl.new(tcw.outputs["Generated"], sp.inputs["Vector"])
    mr = wn.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.05
    mr.inputs["From Max"].default_value = 0.95
    wl.new(sp.outputs["Z"], mr.inputs["Value"])
    ramp = wn.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.62, 0.70, 0.78, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.10, 0.27, 0.58, 1)
    wl.new(mr.outputs[0], ramp.inputs["Fac"])
    nz = wn.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 2.2
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.6
    wl.new(tcw.outputs["Generated"], nz.inputs["Vector"])
    cr = wn.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].position = 0.52
    cr.color_ramp.elements[1].position = 0.78
    wl.new(nz.outputs["Fac"], cr.inputs["Fac"])
    cmul = wn.new("ShaderNodeMath")
    cmul.operation = "MULTIPLY"
    cmul.inputs[1].default_value = 0.55                 # 구름 은은하게
    wl.new(cr.outputs[0], cmul.inputs[0])
    cmix = wn.new("ShaderNodeMix")
    cmix.data_type = "RGBA"
    cmix.inputs["Factor"].default_value = 1.0
    wl.new(cmul.outputs[0], cmix.inputs["Factor"])
    wl.new(ramp.outputs[0], _sock(cmix.inputs, "A_Color"))
    _sock(cmix.inputs, "B_Color").default_value = (0.95, 0.96, 0.98, 1)
    wl.new(_sock(cmix.outputs, 2), bg.inputs["Color"])
world.node_tree.links.new(bg.outputs[0], wo.inputs["Surface"])
sun_d = bpy.data.lights.new("Sun", "SUN")
sun_d.energy = 3.5 if not FULL else 4.0
sun_d.color = (1.0, 0.93, 0.82)
sun_d.angle = math.radians(1.5)
sun = bpy.data.objects.new("Sun", sun_d)
scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(52), 0, math.radians(-38))   # 앞·좌 두 면 모두 받는 측광

# ───────────────── 카메라: 3/4 대각선 모서리 앵글 (정면 1점 투시 금지) ─────────────────
cam_d = bpy.data.cameras.new("Cam")
cam_d.sensor_fit = "VERTICAL"
cam_d.sensor_width = 36
cam_d.clip_end = 3000.0
cam = bpy.data.objects.new("Cam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam
target = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(target)
tc = cam.constraints.new("TRACK_TO")
tc.target = target
tc.track_axis = "TRACK_NEGATIVE_Z"
tc.up_axis = "UP_Y"
CORNER = Vector((-W / 2, -D / 2, 0))
# 두 면이 동시에 보이도록 정면(-Y)축 기준 방위각 az 만큼 -X 쪽으로 돌린 위치
SHOTS = {
    "A": dict(az=40, dist=36, z=1.7, tz=11.0, lens=24),     # 로비·기단·X-브레이스 하부 코너 히어로
    "B": dict(az=46, dist=74, z=9.0, tz=19.0, lens=30),     # 타워 전체 3/4 코너
}
if FULL:
    SHOTS = {
        "A": dict(az=40, dist=float(arg("--a-dist", "190")), z=2.0, tz=float(arg("--a-tz", "105")), lens=float(arg("--a-lens", "16")),
                  off=(12.0, 10.0)),                          # still_A_full_low: 가로수·도로에서 69층 꼭대기까지 올려다보기
        "B": dict(az=38, dist=float(arg("--b-dist", "40")), z=1.7, tz=float(arg("--b-tz", "8")), lens=24, off=(6.0, 4.0)),  # still_B_lobby
    }


def shot_pos(s):
    a = math.radians(s["az"])
    c = CORNER + Vector((-math.sin(a) * s["dist"], -math.cos(a) * s["dist"], 0))
    return Vector((c.x, c.y, s["z"])), Vector((CORNER.x + s.get("off", (4.0, 3.0))[0], CORNER.y + s.get("off", (4.0, 3.0))[1], s["tz"])), s["lens"]


def lerp(a, b, t):
    return a + (b - a) * t


scene.frame_start, scene.frame_end = 1, FRAMES
scene.render.fps = 24


def set_cam(t):
    pa, ta, la = shot_pos(SHOTS["A"])
    pb, tb, lb = shot_pos(SHOTS["B"])
    t = t * t * (3 - 2 * t)
    cam.location = pa.lerp(pb, t)
    target.location = ta.lerp(tb, t)
    cam_d.lens = lerp(la, lb, t)


# ───────────────── 렌더 설정 (Cycles + OptiX) ─────────────────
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
cy.max_bounces = 10
cy.glossy_bounces = 6
cy.transparent_max_bounces = 16
cy.transmission_bounces = 4
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"
report = {"devices": [(d.name, d.type, d.use) for d in prefs.devices], "samples": SAMPLES, "engine": "CYCLES/OPTIX",
          "spec_check": check, "shots": SHOTS}
json.dump(report, open(os.path.join(OUT, "spec_check.json"), "w"), indent=1, default=str)

fr_dir = os.path.join(OUT, "frames")
os.makedirs(fr_dir, exist_ok=True)
frames = [1, FRAMES] if STILL_ONLY else range(int(arg("--start", "1")), FRAMES + 1)
for f in frames:
    scene.frame_set(f)
    set_cam((f - 1) / max(FRAMES - 1, 1))
    scene.render.filepath = os.path.join(fr_dir, f"f{f:04d}.png")
    bpy.ops.render.render(write_still=True)
if "--save-blend" in ARGV:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "parc1_target1.blend"))
print("PARC1_DONE", json.dumps(report["devices"]))
