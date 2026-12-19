"""여의도 히어로 씬 v2 — v1 의 Gorani 임시 박스·장난감 차량·절차 가로수를 실사 수준으로 교체.

실행(로컬 전용):
  blender -b --factory-startup --python scripts/three3d_yeouido_hero_v2.py -- --out <dir> [--stills] [--video] [--preview]
  --cams <json>   카메라 덮어쓰기 {"A":[x,y,z,tx,ty,tz,lens,shift_y],"B":[...],"V":[...]}
  --only A|B      해당 스틸만

v2 변경(요약): ① Gorani 건물 전부를 외곽선·높이 그대로 실사 커튼월로 재구성(`yeouido_hero_v2_kit.facade_from_mesh`)
② Three IFC 를 챔퍼 모서리·3단 셋백·사선 크리스털 크라운·깊은 창틀로 재제작 ③ Poly Haven CC0 수목(잎 알파)·가로등 + 절차 실차(차종 4 + 택시)·신호등
④ 카메라 lens 28~35 mm + shift_y.
규칙: 국내 지형·등고선 원본(`local_gorani/*.blend`)은 읽기만 하고 절대 커밋하지 않는다. 1 m = 1 BU.
"""
import json
import math
import os
import random
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if "--" not in sys.argv:
    sys.argv.append("--")
if "--full" not in sys.argv:
    sys.argv.append("--full")
T0 = time.time()

SRC = open(os.path.join(SCRIPT_DIR, "three3d_parc1_target1.py"), encoding="utf8").read()
_i_ground = SRC.index("# 주변·지면")
_i_check = SRC.index("# ───────────────── §1 마감 점검")
_i_sky = SRC.index("# ───────────────── 하늘·조명")
_i_cam = SRC.index("# ───────────────── 카메라")
exec(compile(SRC[:_i_ground], "parc1_part_building", "exec"), globals())      # 건물 부품·GN·BLD_* (주변·지면 이전)
exec(compile(SRC[_i_check:_i_cam], "parc1_part_check_sky", "exec"), globals())  # 마감 점검 + 절차적 하늘 + 태양

import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402

exec(compile(open(os.path.join(SCRIPT_DIR, "yeouido_hero_v2_kit.py"), encoding="utf8").read(), "hero_v2_kit", "exec"), globals())

GORANI = "D:/tools/3d-studio/local_gorani/yeouido_gorani.blend"
PH_TREES = f"{ASSETS}/models/nature/polyhaven_trees"
PH_STREET = f"{ASSETS}/models/street/polyhaven_street"
PREVIEW = "--preview" in ARGV
DO_STILLS = "--stills" in ARGV
DO_VIDEO = "--video" in ARGV
ONLY = arg("--only")
VF = 96                                   # 4 s @ 24 fps
if PREVIEW:
    RES = (540, 960)
    SAMPLES = int(arg("--samples", "24"))
else:
    RES = (1080, 1920)
    SAMPLES = int(arg("--samples", "96"))

# 타워 배치(Gorani 건물 레지스트리 발자국 최소면적 사각형 → 실측 위치·방위). 방위 = 장변(W) 축 각도.
PARC_C, PARC_ANG = (65.1, 84.0), 128.1
IFC_C, IFC_ANG = (3.8, -65.3), 124.2
IFC_W, IFC_D, IFC_FLOORS, IFC_PITCH, IFC_LOBBY = 56.0, 38.0, 55, 5.0, 9.0      # 9 + 55×5 = 284 m

# ───────────────── Gorani 배경 append ─────────────────
KEEP = ["roads", "sidewalk", "curb", "marking_white", "marking_yellow", "buildings", "parapet", "block", "terrain",
        "green", "water", "trees", "road_centerlines"]
with bpy.data.libraries.load(GORANI, link=False) as (_src, _dst):
    _dst.objects = [n for n in _src.objects if n in KEEP]
GO = {}
for _o in _dst.objects:
    if _o is None:
        continue
    scene.collection.objects.link(_o)
    GO[_o.name] = _o
GO["road_centerlines"].hide_render = True
GO["road_centerlines"].hide_viewport = True
dgx = bpy.context.evaluated_depsgraph_get()
_bvh = {}
for _n in ("roads", "sidewalk", "block", "terrain"):
    _bvh[_n] = BVHTree.FromObject(GO[_n], dgx)


def ground_z(x, y, order=("roads", "sidewalk", "block", "terrain")):
    for n in order:
        hit = _bvh[n].ray_cast(Vector((x, y, 400.0)), Vector((0, 0, -1)))
        if hit[0] is not None and hit[0].z > 8.0:      # 지하차도(-5 m) 면은 건너뜀
            return hit[0].z
    return 12.7


def islands(bm):
    seen, out = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        st, vs = [v], []
        seen.add(v.index)
        while st:
            a = st.pop()
            vs.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b.index not in seen:
                    seen.add(b.index)
                    st.append(b)
        out.append(vs)
    return out


def cut_near(obname, centers, r):
    """Gorani 건물/파라펫 중 centers 반경 r 안에 중심이 있는 섬 제거(내가 새로 짓는 건물 자리)."""
    ob = GO[obname]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    kill, n = [], 0
    for vs in islands(bm):
        cx = sum(v.co.x for v in vs) / len(vs)
        cy = sum(v.co.y for v in vs) / len(vs)
        if any(math.hypot(cx - c[0], cy - c[1]) < r for c in centers):
            kill += vs
            n += 1
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    return n


removed = {n: cut_near(n, [PARC_C, IFC_C], 10.0) for n in ("buildings", "parapet")}
print("REMOVED_ISLANDS", removed)

# ───────────────── 배경 재질 (건물 아님: 도로·보도·연석·지면·유리 박스 컨텍스트) ─────────────────
M_GRASS = make_simple("MAT_Grass", (0.035, 0.085, 0.025), 0.95)
M_WATER = make_simple("MAT_Water", (0.02, 0.07, 0.11), 0.05, 0.0)
M_WHITE = make_simple("MAT_LaneWhite", (0.62, 0.62, 0.6), 0.55)
M_YELLOW = make_simple("MAT_LaneYellow", (0.65, 0.42, 0.02), 0.55)
M_CTXPARAPET = make_simple("MAT_CtxParapet", (0.2, 0.21, 0.23), 0.5, 0.2)


for nm, mt in (("roads", M_ASPHALT), ("sidewalk", M_SIDEWALK), ("curb", M_GRANITE), ("block", M_PLAZA), ("terrain", M_PLAZA),
               ("green", M_GRASS), ("water", M_WATER), ("marking_white", M_WHITE), ("marking_yellow", M_YELLOW),
               ("parapet", M_CTXPARAPET)):
    GO[nm].data.materials.clear()
    GO[nm].data.materials.append(mt)
for nm in ("marking_white", "marking_yellow"):
    GO[nm].location.z += 0.03
GO["trees"].hide_render = True     # 공 모양 덩어리 → 아래에서 Poly Haven 수목 인스턴스로 교체

# ───────────────── 파사드: Gorani 임시 박스 → 실사 커튼월 (외곽선·높이 그대로) ─────────────────
M_MULL = make_simple("MAT_V2_Mullion", (0.46, 0.48, 0.51), 0.32, 0.92)
M_SPAN2 = make_simple("MAT_V2_Spandrel", (0.055, 0.065, 0.075), 0.22, 0.75)
M_ROOF2 = make_simple("MAT_V2_Roof", (0.22, 0.225, 0.23), 0.8)
M_GLOW2 = make_simple("MAT_V2_LobbyGlow", (0.9, 0.7, 0.45), 0.6, 0.0, emit=(1.0, 0.74, 0.46), emit_s=4.0)
GLASS_TINTS = [(0.30, 0.46, 0.60), (0.34, 0.47, 0.46), (0.46, 0.52, 0.58), (0.24, 0.36, 0.52), (0.38, 0.50, 0.55)]


def glass_variant(i, tint):
    g = make_glass()
    g.name = f"MAT_V2_Glass{i}"
    for n_ in g.node_tree.nodes:
        if n_.type == "BSDF_PRINCIPLED":
            n_.inputs["Base Color"].default_value = (*tint, 1)
        elif n_.type == "MIX_SHADER":
            n_.inputs["Fac"].default_value = 0.42
    return g


FACADE_MATS = []     # variant → 슬롯 11개
for _i, _t in enumerate(GLASS_TINTS):
    FACADE_MATS.append([glass_variant(_i, _t), M_MULL, M_SPAN2, M_LOBBY_GLASS, M_GRANITE, M_CORE, M_LOBBY_WALL, M_PLINTH, M_COLUMN, M_ROOF2, M_GLOW2])
FAC_BM = [bmesh.new() for _ in GLASS_TINTS]
T2_C = (22.0, 47.0)                                   # 파크원 타워2(Gorani 발자국 51×61 m) — 실제 높이 271 m 로 교체(Gorani 는 구형 188 m)
n_isl, n_wall = facade_from_mesh(GO["buildings"], FAC_BM, GLASS_TINTS, height_override={T2_C: 271.0})
print("FACADE islands", n_isl, "walls", n_wall)
FAC_OBJS = []
for _i, _bm in enumerate(FAC_BM):
    _me = bpy.data.meshes.new(f"FAC_V2_{_i}")
    _bm.to_mesh(_me)
    _bm.free()
    for _m in FACADE_MATS[_i]:
        _me.materials.append(_m)
    _ob = bpy.data.objects.new(f"FAC_V2_{_i}", _me)
    scene.collection.objects.link(_ob)
    FAC_OBJS.append(_ob)
GO["buildings"].hide_render = True
GO["buildings"].hide_viewport = True
GO["parapet"].hide_render = True
GO["parapet"].hide_viewport = True

# 시야 밖까지 이어지는 지면(Gorani 범위 밖 수평선 방지)
bm = bmesh.new()
box(bm, 0, 0, 0, 6000, 6000, 1.0, 0)
me = bpy.data.meshes.new("Horizon")
bm.to_mesh(me)
bm.free()
me.materials.append(M_PLAZA)
HORIZ = bpy.data.objects.new("Horizon", me)
scene.collection.objects.link(HORIZ)
HORIZ.location = (0, 0, 11.4)

# ───────────────── 타워1 배치 + 연석 ─────────────────
TOWER1 = bpy.data.objects.new("TOWER_Parc1", None)
scene.collection.objects.link(TOWER1)
for ob in BLD + [CUBE, CUBE_LOBBY]:
    ob.parent = TOWER1
Z1 = ground_z(*PARC_C, order=("sidewalk", "block", "terrain", "roads"))
TOWER1.location = (PARC_C[0], PARC_C[1], Z1)
TOWER1.rotation_euler = (0, 0, math.radians(PARC_ANG))


def curb_ring(name, cx, cy, z, ang, w, d, parent=None):
    """기단 둘레 화강암 연석(폭 0.3, 높이 0.18, 모따기) + 플라자 패드."""
    objs = []
    pad = bpy.data.meshes.new(name + "_pad")
    b = bmesh.new()
    box(b, 0, 0, 0.03, w, d, 0.1, 0)
    b.to_mesh(pad)
    b.free()
    pad.materials.append(M_PLAZA)
    po = bpy.data.objects.new(name + "_Plaza", pad)
    scene.collection.objects.link(po)
    objs.append(po)
    cm = bpy.data.meshes.new(name + "_curb")
    b = bmesh.new()
    t = 0.3
    for (sx, sy, px, py) in ((w + t, t, 0, d / 2 + t / 2), (w + t, t, 0, -d / 2 - t / 2), (t, d, w / 2 + t / 2, 0), (t, d, -w / 2 - t / 2, 0)):
        box(b, px, py, 0.09, sx, sy, 0.18, 0)
    bmesh.ops.bevel(b, geom=list(b.edges), offset=0.03, segments=2, affect="EDGES")
    b.to_mesh(cm)
    b.free()
    cm.materials.append(M_GRANITE)
    co = bpy.data.objects.new(name + "_Curb", cm)
    scene.collection.objects.link(co)
    objs.append(co)
    for o in objs:
        o.parent = parent
    return objs


curb_ring("Parc1", 0, 0, 0, 0, W + 2 * PODIUM + 14, D + 2 * PODIUM + 14, TOWER1)

# ───────────────── Three IFC (284 m) — 커튼월 유리·외부 멀리언·1층 로비·연석 (3D_BUILDING_SPEC) ─────────────────
def oct_poly(w, d, ch):
    """챔퍼 모서리 8각형(CCW). 로컬 x = 장변, y = 단변."""
    hw, hd = w / 2, d / 2
    return [(hw - ch, -hd), (hw, -hd + ch), (hw, hd - ch), (hw - ch, hd), (-hw + ch, hd), (-hw, hd - ch), (-hw, -hd + ch), (-hw + ch, -hd)]


def build_ifc():
    """Three IFC v2: 챔퍼 8각 평면 + 3단 셋백 + 사선 크리스털 크라운 + 깊은 창틀(0.7 m)·층별 스팬드럴·1층 투명 로비."""
    bm = bmesh.new()
    LB, PI = IFC_LOBBY, IFC_PITCH
    z1, z2, Ht = LB + 30 * PI, LB + 43 * PI, LB + IFC_FLOORS * PI
    tiers = [(0.0, z1, IFC_W, IFC_D, 5.0, LB), (z1, z2, IFC_W - 4.4, IFC_D - 4.4, 5.0, 0.0), (z2, Ht, IFC_W - 10.0, IFC_D - 10.0, 5.5, 0.0)]
    for zb, zt, w, d, ch, lob in tiers:
        pts = oct_poly(w, d, ch)
        for i in range(len(pts)):
            p0, p1 = pts[i], pts[(i + 1) % len(pts)]
            ex, ey = p1[0] - p0[0], p1[1] - p0[1]
            ln = math.hypot(ex, ey)
            facade_wall(bm, p0, p1, (ey / ln, -ex / ln), zb, zt, zt, lob, PI, reveal=0.7, mull_step=1.5)
        roof_face(bm, [(x, y, zt) for x, y in pts])
    # 크라운: 두 방향 사선 평면(크리스털 각면). z = Ht + 10 + 0.27 x + 0.13 y
    cw, cd = IFC_W - 18.0, IFC_D - 18.0
    pts = oct_poly(cw, cd, 6.0)
    zc = lambda x, y: Ht + 9.0 + 0.27 * x + 0.13 * y
    for i in range(len(pts)):
        p0, p1 = pts[i], pts[(i + 1) % len(pts)]
        ex, ey = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(ex, ey)
        facade_wall(bm, p0, p1, (ey / ln, -ex / ln), Ht, zc(*p0), zc(*p1), 0.0, PI, reveal=0.6, mull_step=1.5, parapet=False)
    roof_face(bm, [(x, y, zc(x, y)) for x, y in pts], S_GLASS)
    # 셋백 테라스 위 유리 난간 대신 파라펫은 facade_wall 이 처리. 크라운 상단 모서리 프레임(각면 강조)
    for i in range(len(pts)):
        p0, p1 = pts[i], pts[(i + 1) % len(pts)]
        ex, ey = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(ex, ey)
        ang = math.atan2(ey, ex)
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        # 사선 능선 프레임: 두 끝 높이 차를 기울인 박스로
        z_a, z_b = zc(*p0), zc(*p1)
        tilt = math.atan2(z_b - z_a, ln)
        r = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((mx, my, (z_a + z_b) / 2 + 0.25)) @ Matrix.Rotation(ang, 4, "Z") @
                                  Matrix.Rotation(-tilt, 4, "Y") @ Matrix.Diagonal((ln, 0.5, 0.5, 1)))
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = S_MULL
    bm.normal_update()
    me = bpy.data.meshes.new("BLD_IFC3")
    bm.to_mesh(me)
    bm.free()
    for m in FACADE_MATS[2]:
        me.materials.append(m)
    ob = bpy.data.objects.new("BLD_IFC3", me)
    scene.collection.objects.link(ob)
    return ob, Ht + 24.0


IFC3, IFC_TOP = build_ifc()
TOWER2 = bpy.data.objects.new("TOWER_ThreeIFC", None)
scene.collection.objects.link(TOWER2)
IFC3.parent = TOWER2
Z2 = ground_z(*IFC_C, order=("sidewalk", "block", "terrain", "roads"))
TOWER2.location = (IFC_C[0], IFC_C[1], Z2)
TOWER2.rotation_euler = (0, 0, math.radians(IFC_ANG))
curb_ring("IFC3", 0, 0, 0, 0, IFC_W + 3.0 + 12, IFC_D + 3.0 + 12, TOWER2)

# ───────────────── 에셋: Poly Haven CC0 수목(잎 알파)·가로등 + 절차 실차·신호등 ─────────────────
USED = {}
random.seed(7)


def import_glb(path, target_len=None, target_h=None):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new("root_" + os.path.basename(path), None)
    scene.collection.objects.link(root)
    for o in new:
        if o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    dim = mx - mn
    s = 1.0
    if target_len:
        s = target_len / max(dim.x, dim.y)
    elif target_h:
        s = target_h / dim.z
    # 바닥 중심 → 원점, 긴 축 → +X(전방은 YAW 보정에서 처리)
    for o in new:
        if o.parent is root:
            o.location = o.location - Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
    root.scale = (s, s, s)
    if dim.y > dim.x and target_len:
        for o in new:
            if o.parent is root:
                pass
        root["long_axis"] = "Y"
    else:
        root["long_axis"] = "X"
    for o in new:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material:
                    sl.material.use_backface_culling = False
    return root, new, dim * s


CM = make_car_materials()
CAR_KINDS = [("sedan", "white"), ("suv", "black"), ("taxi", "taxi"), ("hatch", "silver"), ("van", "gray"), ("sedan", "black"), ("suv", "white"),
             ("hatch", "navy"), ("sedan", "silver"), ("suv", "gray"), ("sedan", "white"), ("van", "white"), ("hatch", "white"), ("sedan", "gray"),
             ("suv", "black"), ("sedan", "navy")]
CAR_BASE = {}
for _k, _tx in (("sedan", False), ("suv", False), ("hatch", False), ("van", False)):
    CAR_BASE[_k] = make_car_object(_k, "car_" + _k, CM)[0]
CAR_BASE["taxi"] = make_car_object("sedan", "car_taxi", CM, taxi=True)[0]
for _r in CAR_BASE.values():
    for _c in [_r] + list(_r.children):
        _c.hide_render = True
        _c.hide_viewport = True
    USED["vehicle"] = "procedural real-proportion cars (sedan/SUV/hatch/van/taxi) — no downloadable CC0 realistic car found"


CLONE_N = [0]


def clone_car(kind, paint):
    base = CAR_BASE[kind]
    CLONE_N[0] += 1
    root = bpy.data.objects.new(f"car_{kind}_{CLONE_N[0]}", None)
    scene.collection.objects.link(root)
    for ch in base.children:
        o = bpy.data.objects.new(ch.name + "_i", ch.data)
        scene.collection.objects.link(o)
        o.parent = root
        o.matrix_parent_inverse = ch.matrix_parent_inverse.copy()
        if ch.name == base["paint_obj"]:
            o.material_slots[0].link = "OBJECT"
            o.material_slots[0].material = CM["paint_" + paint]
    return root


CARS = []     # dict(root, path_idx, off, s0, speed)


def poly_len(pts):
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def path_at(pts, s):
    """폴리라인 위 호장 s 의 (x, y, 접선각)."""
    s = max(0.0, min(s, poly_len(pts) - 1e-3))
    for i in range(len(pts) - 1):
        dl = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        if s <= dl:
            t = s / dl
            return (pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), pts[i][1] + t * (pts[i + 1][1] - pts[i][1]),
                    math.atan2(pts[i + 1][1] - pts[i][1], pts[i + 1][0] - pts[i][0]))
        s -= dl
    return (*pts[-1], 0.0)


def offset_path(pts, off):
    out = []
    for i, p in enumerate(pts):
        a = path_at(pts, poly_len(pts[: i + 1]) - 0.001 if i else 0.0)[2] if i < len(pts) - 1 or i == 0 else None
        a0 = math.atan2(pts[min(i + 1, len(pts) - 1)][1] - pts[max(i - 1, 0)][1], pts[min(i + 1, len(pts) - 1)][0] - pts[max(i - 1, 0)][0])
        out.append((p[0] - math.sin(a0) * off, p[1] + math.cos(a0) * off))
    return out


def dense(pts, step=2.0):
    n = max(2, int(poly_len(pts) / step))
    L_ = poly_len(pts)
    return [path_at(pts, L_ * i / n)[:2] for i in range(n + 1)]


def chain(*parts):
    out = []
    for pt in parts:
        for p in pt:
            if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 0.5:
                out.append(p)
    return out


_cl = GO["road_centerlines"]
SPL = [[(p.co.x, p.co.y) for p in (sp.bezier_points if sp.type == "BEZIER" else sp.points)] for sp in _cl.data.splines]
ROADS = {
    "yeoui_NW": dense(chain(SPL[3][::-1], SPL[6][::-1], SPL[11][::-1], SPL[18][::-1])),             # 파크원 북서쪽 대로(차선 기준선)
    "yeoui_far": dense(SPL[19]),
    "sw_cross": dense(chain(SPL[9][::-1], SPL[17])),
}
# 차선 오프셋(m): 좌측 +, 우측 −
CAR_PLAN = [("yeoui_NW", -3.6, 70, 11.0), ("yeoui_NW", -7.0, 95, 8.5), ("yeoui_NW", 3.6, 85, 10.0), ("yeoui_NW", 7.0, 120, 9.0),
            ("yeoui_NW", -3.6, 150, 7.0), ("yeoui_NW", 3.6, 5, 11.5), ("yeoui_far", -3.6, 25, 10.0), ("yeoui_far", 3.6, 60, 9.0),
            ("sw_cross", -3.4, 15, 8.0), ("sw_cross", 3.4, 45, 9.0), ("yeoui_NW", -7.0, 60, 9.5), ("yeoui_NW", 7.0, 12, 10.0),
            # 영상·스틸 B 카메라 앞을 지나가는 차량: (x, y, 지점까지 남은 거리 m)
            ("yeoui_NW", -3.6, (44.0, 132.0, -16.0), 9.0), ("yeoui_NW", -7.0, (44.0, 132.0, -34.0), 11.0),
            ("yeoui_NW", 3.6, (44.0, 132.0, -26.0), 10.0), ("yeoui_NW", 7.0, (44.0, 132.0, -50.0), 12.0)]
YAW_FIX = float(arg("--car-yaw", "0"))
def s_near(pts, x, y):
    best, bs, acc = 1e9, 0.0, 0.0
    for i in range(len(pts) - 1):
        dl = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
        d = math.hypot(pts[i][0] - x, pts[i][1] - y)
        if d < best:
            best, bs = d, acc
        acc += dl
    return bs


for i, (rn, off, s0, spd) in enumerate(CAR_PLAN):
    if isinstance(s0, tuple):
        _p = offset_path(ROADS[rn], off)
        _p = _p[::-1] if off > 0 else _p
        s0 = max(2.0, s_near(_p, s0[0], s0[1]) + s0[2])
        CAR_PLAN[i] = (rn, off, s0, spd)
    kd, pc = CAR_KINDS[i % len(CAR_KINDS)]
    root = clone_car("taxi" if kd == "taxi" else kd, "taxi" if kd == "taxi" else pc)
    CARS.append(dict(root=root, road=rn, off=off, s0=s0, spd=spd, la="X"))
    if off > 0:
        CARS[-1]["rev"] = True        # 반대 방향 차로

LAMPS = []


LAMP_BASE = {}


def lamp_instance():
    if not LAMP_BASE:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f"{PH_STREET}/street_lamp_01/street_lamp_01_1k.gltf")
        for o in [o for o in bpy.data.objects if o not in before]:
            LAMP_BASE["o"] = o
            o.hide_render = True
    b = LAMP_BASE["o"]
    o = bpy.data.objects.new("lamp", b.data)
    scene.collection.objects.link(o)
    return o


def place_lamps(road, off, spacing, height, s_start=0.0, flip=False, max_n=40):
    pts = offset_path(ROADS[road], off)
    s, n = s_start, 0
    L_ = poly_len(pts)
    sc_ = height / 3.87
    while s < L_ and n < max_n:
        x, y, a = path_at(pts, s)
        o = lamp_instance()
        o.location = (x, y, ground_z(x, y, ("sidewalk", "roads", "block", "terrain")))
        o.rotation_euler = (0, 0, a + (math.pi if flip else 0.0) + math.radians(float(arg("--lamp-yaw", "90"))))
        o.scale = (sc_, sc_, sc_)
        LAMPS.append(o)
        s += spacing
        n += 1
    USED["street_lamp"] = "Poly Haven street_lamp_01 (CC0)"


place_lamps("yeoui_NW", -19.0, 34.0, 7.2, 6.0)
place_lamps("yeoui_NW", 19.0, 34.0, 7.2, 18.0, flip=True)

# ── 가로수: Poly Haven CC0 수목(잎 알파 텍스처) 4종을 Gorani 가로수 실제 위치에 인스턴스 ──
TREE_DEFS = [("island_tree_01", 9.5), ("tree_small_02", 8.5), ("island_tree_02", 9.0), ("island_tree_03", 10.0)]
TREE_OBJS = []


def load_tree(name, target_h):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=f"{PH_TREES}/{name}/{name}_1k.gltf")
    new = [o for o in bpy.data.objects if o not in before]
    ob = [o for o in new if o.type == "MESH"][0]
    ob.parent = None
    ob.matrix_world = Matrix.Identity(4)
    zs = [v.co.z for v in ob.data.vertices]
    ob.data.transform(Matrix.Translation((0, 0, -min(zs))))
    for o in new:
        if o is not ob:
            bpy.data.objects.remove(o, do_unlink=True)
    for m in ob.data.materials:
        if m and "leaves" in m.name:
            nt = m.node_tree
            bs = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
            ai = nt.nodes.new("ShaderNodeTexImage")
            ai.image = bpy.data.images.load(f"{PH_TREES}/{name}/textures/{name}_leaves_alpha_1k.exr")
            ai.image.colorspace_settings.name = "Non-Color"
            ai.interpolation = "Closest"
            for l_ in list(bs.inputs["Alpha"].links):
                nt.links.remove(l_)
            src = bs.inputs["Base Color"].links[0].from_node if bs.inputs["Base Color"].links else None
            if src is not None and src.type == "TEX_IMAGE":
                ai.location = (src.location.x, src.location.y - 300)
            nt.links.new(ai.outputs["Color"], bs.inputs["Alpha"])
            bs.inputs["Roughness"].default_value = 0.65
            m.surface_render_method = "DITHERED"
    ob.hide_render = True
    return ob, max(v.co.z for v in ob.data.vertices)


TREE_SRC = [load_tree(n_, h_) for n_, h_ in TREE_DEFS]
_bm = bmesh.new()
_bm.from_mesh(GO["trees"].data)
TREE_POS = []
for vs in islands(_bm):
    cx = sum(v.co.x for v in vs) / len(vs)
    cy = sum(v.co.y for v in vs) / len(vs)
    if min((cx - PARC_C[0]) ** 2 + (cy - PARC_C[1]) ** 2, (cx - IFC_C[0]) ** 2 + (cy - IFC_C[1]) ** 2) < 28.0 ** 2:
        continue                                                   # 타워 기단 위에 겹치는 나무 제외
    TREE_POS.append((cx, cy))
_bm.free()
TREE_MAX_DIST = float(arg("--tree-dist", "330"))
TREE_USED = 0


def plant_trees(cx0, cy0):
    global TREE_USED
    for k, (cx, cy) in enumerate(TREE_POS):
        if math.hypot(cx - cx0, cy - cy0) > TREE_MAX_DIST:
            continue
        src, h0 = TREE_SRC[k % len(TREE_SRC)]
        ob = bpy.data.objects.new("Tree", src.data)
        scene.collection.objects.link(ob)
        s_ = TREE_DEFS[k % len(TREE_SRC)][1] * random.uniform(0.85, 1.2) / h0
        ob.location = (cx, cy, ground_z(cx, cy, ("sidewalk", "block", "terrain", "roads")))
        ob.rotation_euler = (0, 0, random.uniform(0, 6.28))
        ob.scale = (s_, s_, s_)
        TREE_USED += 1


USED["trees"] = "Poly Haven island_tree_01/02/03 + tree_small_02 (CC0, leaf alpha) at Gorani tree positions"

# 사람(스케일 기준) — 보행자 시점 근접 컷용
M_PERSON2 = make_simple("MAT_Person2", (0.05, 0.05, 0.07), 0.7)

# ───────────────── 카메라 ─────────────────
cam_d = bpy.data.cameras.new("Cam")
cam_d.sensor_fit = "VERTICAL"
cam_d.sensor_width = 36
cam_d.clip_end = 4000.0
cam = bpy.data.objects.new("Cam", cam_d)
scene.collection.objects.link(cam)
scene.camera = cam
tgt = bpy.data.objects.new("CamTarget", None)
scene.collection.objects.link(tgt)
tc_ = cam.constraints.new("TRACK_TO")
tc_.target = tgt
tc_.track_axis = "TRACK_NEGATIVE_Z"
tc_.up_axis = "UP_Y"

CAMS = {      # A/B = [x, y, 눈높이(지면+m), 타깃x, 타깃y, (미사용 → 수평 시선), lens mm, shift_y]  ※ 수평 시선 + shift_y 로 수직선 보존
    "A": [-140.0, 10.0, 1.7, 30.0, 10.0, 0.0, 30.0, 0.22],
    "B": [38.0, 150.0, 1.7, 54.0, 84.0, 0.0, 28.0, 0.12],
    "V": [38.0, 150.0, 1.7, 55.0, 110.0, 30.0, 0.10, 0.30, 4.0, 3.0],   # x, y, z, 타깃x, 타깃y, lens, shift0, shift1, 돌리 dx, dy
}
if arg("--cams"):
    CAMS.update(json.load(open(arg("--cams"), encoding="utf8")))


EXTRA = []     # 스틸 A 전용 전경 차량(화면 좌표로 노면에 배치)
A_EXTRA = [("sedan", 0.26, 0.90, 0.60, 0.86, "white"), ("suv", 0.78, 0.86, 0.98, 0.83, "black"),
           ("taxi", 0.55, 0.80, 0.70, 0.79, "taxi")]


def screen_ground(u, v):
    fr = [cam.matrix_world @ c for c in cam_d.view_frame(scene=scene)]     # 카메라 앞 평면 4모서리(월드)
    # view_frame 순서: 우상, 우하, 좌하, 좌상
    rt, rb, lb, lt = fr
    pt = lt.lerp(rt, u).lerp(lb.lerp(rb, u), v)
    d = (pt - cam.matrix_world.translation).normalized()
    hit = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), cam.matrix_world.translation, d)
    return hit[1] if hit[0] else None


def place_extra():
    bpy.context.view_layer.update()
    for kd, u, v, u2, v2, paint in A_EXTRA:
        p1, p2 = screen_ground(u, v), screen_ground(u2, v2)
        if p1 is None or p2 is None:
            continue
        root = clone_car(kd, paint)
        root.location = p1
        root.rotation_euler = (0, 0, math.atan2(p2.y - p1.y, p2.x - p1.x) + math.radians(YAW_FIX))
        EXTRA.append(root)


def set_cars(frame):
    t = (frame - 1) / 24.0
    for c in CARS:
        pts = offset_path(ROADS[c["road"]], c["off"])
        if c.get("rev"):
            pts = pts[::-1]
        L_ = poly_len(pts)
        s = (c["s0"] + c["spd"] * t) % max(L_ - 4, 1.0)
        x, y, a = path_at(pts, s)
        c["root"].location = (x, y, ground_z(x, y, ("roads", "sidewalk", "block", "terrain")))
        c["root"].rotation_euler = (0, 0, a + math.radians(YAW_FIX))


def rel_z(x, y, z):
    return z + ground_z(x, y) if z < 60 else z


def set_still(name):
    x, y, z, tx, ty, _tz, lens, sh = CAMS[name][:8]
    cam.location = (x, y, rel_z(x, y, z))
    tgt.location = (tx, ty, cam.location.z)         # 수평 시선(피치 0) → 수직선 보존
    cam_d.lens = lens
    cam_d.shift_y = sh
    print("CAM", name, tuple(round(v, 1) for v in cam.location), "ground", round(ground_z(x, y), 2), "lens", lens, "shift_y", sh)


def set_video(frame):
    v = CAMS["V"]
    t = (frame - 1) / (VF - 1)
    e = t * t * (3 - 2 * t)
    x, y = v[0] + v[8] * t, v[1] + v[9] * t
    cam.location = (x, y, rel_z(v[0], v[1], v[2]))
    tgt.location = (v[3] + v[8] * t, v[4] + v[9] * t, cam.location.z)
    cam_d.lens = v[5]
    cam_d.shift_y = v[6] + (v[7] - v[6]) * e


# ───────────────── 렌더 설정 (Cycles + OptiX) ─────────────────
sun.rotation_euler = (math.radians(48), 0, math.radians(float(arg("--sun-az", "-35"))))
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
cy.glossy_bounces = 5
cy.transparent_max_bounces = 12
cy.transmission_bounces = 4
scene.render.resolution_x, scene.render.resolution_y = RES
scene.render.resolution_percentage = 100
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, VF

# ───────────────── 신호등(교차로) ─────────────────
def _seg_int(a, b, c, d):
    r = (b[0] - a[0], b[1] - a[1])
    q = (d[0] - c[0], d[1] - c[1])
    den = r[0] * q[1] - r[1] * q[0]
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * q[1] - (c[1] - a[1]) * q[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    return (a[0] + t * r[0], a[1] + t * r[1]) if 0 <= t <= 1 and 0 <= u <= 1 else None


def road_cross(r1, r2):
    out = []
    p1, p2 = ROADS[r1], ROADS[r2]
    for i in range(len(p1) - 1):
        for j in range(len(p2) - 1):
            x = _seg_int(p1[i], p1[i + 1], p2[j], p2[j + 1])
            if x:
                out.append((x, math.atan2(p1[i + 1][1] - p1[i][1], p1[i + 1][0] - p1[i][0]), math.atan2(p2[j + 1][1] - p2[j][1], p2[j + 1][0] - p2[j][0])))
    return out


SIGNALS = []


def place_signals(near_xy, r1="yeoui_NW", r2="sw_cross", half1=16.0, stop=11.0):
    xs = road_cross(r1, r2)
    print("CROSSINGS", r1, r2, [(round(x[0][0], 1), round(x[0][1], 1)) for x in xs])
    if not xs:
        return None
    (X, a1, a2) = min(xs, key=lambda c: math.hypot(c[0][0] - near_xy[0], c[0][1] - near_xy[1]))
    t1 = (math.cos(a1), math.sin(a1))
    t2 = (math.cos(a2), math.sin(a2))
    n1 = (-t1[1], t1[0])
    for sx in (-1, 1):
        for sy in (-1, 1):
            px = X[0] + t1[0] * sx * stop + n1[0] * sy * half1
            py = X[1] + t1[1] * sx * stop + n1[1] * sy * half1
            pole = make_traffic_light(f"signal_{sx}_{sy}", CM)
            pole.location = (px, py, ground_z(px, py, ("sidewalk", "block", "roads", "terrain")))
            pole.rotation_euler = (0, 0, math.atan2(-n1[1] * sy, -n1[0] * sy))
            SIGNALS.append(pole)
    USED["traffic_light"] = f"procedural arm-pole signals ×{len(SIGNALS)} at intersection ({X[0]:.0f},{X[1]:.0f})"
    return X


times = {}
os.makedirs(OUT, exist_ok=True)
plant_trees(CAMS['A'][0] + 150.0, CAMS['A'][1])
SIG_X = place_signals((CAMS['A'][0] + 120.0, CAMS['A'][1]))
if DO_STILLS or not DO_VIDEO:
    for nm, fr in (("A", 24), ("B", 48)):
        if ONLY and ONLY != nm:
            continue
        t1 = time.time()
        scene.frame_set(fr)
        set_cars(fr)
        set_still(nm)
        if nm == "A" and not EXTRA:
            place_extra()
        scene.render.filepath = os.path.join(OUT, f"still_{nm}.png")
        bpy.ops.render.render(write_still=True)
        times[f"still_{nm}"] = round(time.time() - t1, 1)
if DO_VIDEO:
    fr_dir = os.path.join(OUT, "frames")
    os.makedirs(fr_dir, exist_ok=True)
    t1 = time.time()
    for f in ([int(v) for v in arg("--vframes").split(",")] if arg("--vframes") else range(1, VF + 1)):
        scene.frame_set(f)
        set_cars(f)
        set_video(f)
        scene.render.filepath = os.path.join(fr_dir, f"f{f:04d}.png")
        bpy.ops.render.render(write_still=True)
    times["video_frames"] = round(time.time() - t1, 1)
CAR_POS = [(round(c["root"].location.x, 1), round(c["root"].location.y, 1)) for c in CARS]
times["total_s"] = round(time.time() - T0, 1)
json.dump({"times": times, "res": RES, "samples": SAMPLES, "assets": USED, "spec_check": check["totals"],
           "tower1": {"center": PARC_C, "ang": PARC_ANG, "z": Z1, "height": H + CROWN_H},
           "ifc3": {"center": IFC_C, "ang": IFC_ANG, "z": Z2, "height": IFC_TOP - 12.0, "W": IFC_W, "D": IFC_D},
           "removed_gorani_islands": removed, "cars": len(CARS) + len(EXTRA), "trees_planted": TREE_USED, "signals": len(SIGNALS), "car_pos_last_frame": CAR_POS, "lamps": len(LAMPS), "trees": len(TREE_POS),
           "devices": [(d.name, d.type, d.use) for d in prefs.devices], "cams": CAMS},
          open(os.path.join(OUT, "run_info.json"), "w"), indent=1, default=str)
if "--save-blend" in ARGV:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "hero.blend"))
print("HERO_DONE", json.dumps(times))
