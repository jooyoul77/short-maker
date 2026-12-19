"""여의도 히어로 씬 v1 — Gorani 여의도 배경 위에 파크원 타워1(69층 333 m) + Three IFC(284 m) 실측 배치.

실행(로컬 전용):
  blender -b --factory-startup --python scripts/three3d_yeouido_hero_v1.py -- --out <dir> [--stills] [--video] [--preview]
  --cams <json>   카메라 덮어쓰기 {"A":[x,y,z,tx,ty,tz,lens],"B":[...],"V":[...]}
  --only A|B      해당 스틸만

규칙: 국내 지형·등고선 원본(`local_gorani/*.blend`)은 읽기만 하고 절대 커밋하지 않는다. 이 스크립트는 그 파일을 열어 메시를 append 만 한다.
타워1 은 `three3d_parc1_target1.py` 의 소스를 --full 로 재사용(건물 부분·마감 점검·하늘만 잘라 실행). 1 m = 1 BU.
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

GORANI = "D:/tools/3d-studio/local_gorani/yeouido_gorani.blend"
KENNEY_CAR = f"{ASSETS}/models/vehicles/kenney_car-kit/Models/GLB format"
KENNEY_ROAD = f"{ASSETS}/models/roads/kenney_city-kit-roads/Models/GLB format"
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


def make_ctx_building():
    """컨텍스트 고층: 푸른 회색 유리 + 4 m 층 띠(Object Z) 로 리본 창 느낌."""
    m = mat_new("MAT_CtxTower")
    out = N(m, "ShaderNodeOutputMaterial", 900, 0)
    b = N(m, "ShaderNodeBsdfPrincipled", 600, 0)
    L(m, b, 0, out, "Surface")
    tc = N(m, "ShaderNodeTexCoord", -600, 0)
    mp = N(m, "ShaderNodeMapping", -400, 0)
    L(m, tc, "Object", mp, "Vector")
    wv = N(m, "ShaderNodeTexWave", -150, 0)
    wv.bands_direction = "Z"
    wv.wave_profile = "SAW"
    wv.inputs["Scale"].default_value = 0.22
    wv.inputs["Distortion"].default_value = 0.0
    L(m, mp, 0, wv, "Vector")
    cr = N(m, "ShaderNodeValToRGB", 150, 0)
    cr.color_ramp.elements[0].position = 0.80
    cr.color_ramp.elements[0].color = (0.10, 0.16, 0.22, 1)
    cr.color_ramp.elements[1].position = 0.86
    cr.color_ramp.elements[1].color = (0.46, 0.52, 0.57, 1)
    L(m, wv, "Fac", cr, "Fac")
    L(m, cr, "Color", b, "Base Color")
    b.inputs["Metallic"].default_value = 0.85
    b.inputs["Roughness"].default_value = 0.12
    return m


M_CTX = make_ctx_building()
for nm, mt in (("roads", M_ASPHALT), ("sidewalk", M_SIDEWALK), ("curb", M_GRANITE), ("block", M_PLAZA), ("terrain", M_PLAZA),
               ("green", M_GRASS), ("water", M_WATER), ("marking_white", M_WHITE), ("marking_yellow", M_YELLOW),
               ("buildings", M_CTX), ("parapet", M_CTXPARAPET)):
    GO[nm].data.materials.clear()
    GO[nm].data.materials.append(mt)
for nm in ("marking_white", "marking_yellow"):
    GO[nm].location.z += 0.03
GO["trees"].hide_render = True     # 공 모양 덩어리 → 아래에서 실물형 가로수 인스턴스로 교체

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
M_IFC_SPAN = make_simple("MAT_IFC_Spandrel", (0.10, 0.12, 0.14), 0.25, 0.7)
M_IFC_MULL = make_simple("MAT_IFC_Mullion", (0.55, 0.57, 0.6), 0.3, 0.9)


def build_ifc():
    Wd, Dd, FL, PI, LB = IFC_W, IFC_D, IFC_FLOORS, IFC_PITCH, IFC_LOBBY
    Ht = LB + FL * PI
    mats = [M_GLASS, M_IFC_MULL, M_IFC_SPAN, M_LOBBY_GLASS, M_GRANITE, M_CORE, M_LOBBY_WALL, M_PLINTH, M_COLUMN]
    me = bpy.data.meshes.new("BLD_IFC3")
    bm = bmesh.new()
    box(bm, 0, 0, (LB + Ht) / 2, Wd - 0.4, Dd - 0.4, Ht - LB, 0)                       # 유리 샤프트
    box(bm, 0, 0, (LB + Ht) / 2, Wd - 2.0, Dd - 2.0, Ht - LB, 5)                        # §6 내부 차단 큐브(1 m 안쪽)
    for f in range(FL):
        z = LB + f * PI + 0.5
        for sy in (-1, 1):
            box(bm, 0, sy * (Dd / 2 - 0.05), z, Wd + 0.3, 0.42, 1.0, 2)                 # 스팬드럴 띠(전·후)
        for sx in (-1, 1):
            box(bm, sx * (Wd / 2 - 0.05), 0, z, 0.42, Dd + 0.3, 1.0, 2)                 # 좌·우
    nx, ny = int(Wd / 3.0), int(Dd / 3.0)
    for k in range(nx + 1):
        x = -Wd / 2 + k * Wd / nx
        for sy in (-1, 1):
            box(bm, x, sy * (Dd / 2 + 0.1), (LB + Ht) / 2, 0.20, 0.55, Ht - LB, 1)      # 외부 수직 멀리언
    for k in range(ny + 1):
        y = -Dd / 2 + k * Dd / ny
        for sx in (-1, 1):
            box(bm, sx * (Wd / 2 + 0.1), y, (LB + Ht) / 2, 0.55, 0.20, Ht - LB, 1)
    # 1층 로비: 어두운 투명 유리 + 내부 벽 + 기둥 + 캐노피 + 기단
    box(bm, 0, 0, 0.45, Wd + 3.0, Dd + 3.0, 0.9, 7)
    box(bm, 0, 0, 0.9 + (LB - 0.9) / 2, Wd - 2.4, Dd - 2.4, LB - 0.9, 3)
    box(bm, 0, 0, 0.9 + (LB - 0.9) / 2, Wd - 16.0, Dd - 14.0, LB - 0.9, 6)
    for k in range(int(Wd / 6.0) + 1):
        for sy in (-1, 1):
            box(bm, -Wd / 2 + 0.6 + k * (Wd - 1.2) / int(Wd / 6.0), sy * (Dd / 2 - 0.3), LB / 2, 0.8, 0.8, LB, 8)
    for k in range(int(Dd / 6.0) + 1):
        for sx in (-1, 1):
            box(bm, sx * (Wd / 2 - 0.3), -Dd / 2 + 0.6 + k * (Dd - 1.2) / int(Dd / 6.0), LB / 2, 0.8, 0.8, LB, 8)
    box(bm, 0, 0, LB + 0.3, Wd + 1.2, Dd + 1.2, 0.6, 7)
    # 크라운: 3단 셋백 + 프레임
    box(bm, 0, 0, Ht + 2.0, Wd - 6, Dd - 6, 4.0, 2)
    box(bm, 0, 0, Ht + 6.0, Wd - 18, Dd - 14, 4.0, 1)
    box(bm, 0, 0, Ht + 10.0, Wd - 30, Dd - 24, 4.0, 2)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new("BLD_IFC3", me)
    scene.collection.objects.link(ob)
    return ob, Ht + 12.0


IFC3, IFC_TOP = build_ifc()
TOWER2 = bpy.data.objects.new("TOWER_ThreeIFC", None)
scene.collection.objects.link(TOWER2)
IFC3.parent = TOWER2
Z2 = ground_z(*IFC_C, order=("sidewalk", "block", "terrain", "roads"))
TOWER2.location = (IFC_C[0], IFC_C[1], Z2)
TOWER2.rotation_euler = (0, 0, math.radians(IFC_ANG))
curb_ring("IFC3", 0, 0, 0, 0, IFC_W + 3.0 + 12, IFC_D + 3.0 + 12, TOWER2)

# ───────────────── CC0 에셋: Kenney 차량·가로등·신호등, 가로수(카탈로그에 수목 에셋 없음 → 절차 수관) ─────────────────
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


def tint_car(objs, kind):
    """차체 색을 한국 도로 분포(흰·검·은·회색)로: 텍스처 채도 0 → 곱하기."""
    val = {"white": 1.25, "black": 0.10, "silver": 0.70, "gray": 0.38}[kind]
    for o in objs:
        if o.type != "MESH":
            continue
        for sl in o.material_slots:
            m = sl.material
            if not m or not m.use_nodes or m.get("tinted"):
                continue
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if not bsdf or not bsdf.inputs["Base Color"].links:
                continue
            src = bsdf.inputs["Base Color"].links[0].from_socket
            hs = nt.nodes.new("ShaderNodeHueSaturation")
            hs.inputs["Saturation"].default_value = 0.0
            hs.inputs["Value"].default_value = val
            nt.links.new(src, hs.inputs["Color"])
            nt.links.new(hs.outputs["Color"], bsdf.inputs["Base Color"])
            m["tinted"] = 1


CAR_MODELS = [("sedan", 4.8), ("suv", 4.9), ("taxi", 4.8), ("sedan", 4.8), ("van", 5.2), ("suv-luxury", 5.0), ("hatchback-sports", 4.4),
              ("delivery", 6.2)]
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
YAW_FIX = float(arg("--car-yaw", "180"))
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
    mname, ln = CAR_MODELS[i % len(CAR_MODELS)]
    root, objs, dim = import_glb(f"{KENNEY_CAR}/{mname}.glb", target_len=ln)
    USED[f"vehicle:{mname}"] = "Kenney Car Kit (CC0)"
    if mname not in ("taxi",):
        tint_car(objs, ["white", "black", "silver", "gray", "white", "black"][i % 6])
    CARS.append(dict(root=root, road=rn, off=off, s0=s0, spd=spd, la=root["long_axis"]))
    if off > 0:
        CARS[-1]["rev"] = True        # 반대 방향 차로

LAMPS = []


def place_lamps(road, off, spacing, model, height, s_start=0.0, flip=False, max_n=40):
    pts = offset_path(ROADS[road], off)
    s, n = s_start, 0
    L_ = poly_len(pts)
    while s < L_ and n < max_n:
        x, y, a = path_at(pts, s)
        root, objs, dim = import_glb(f"{KENNEY_ROAD}/{model}.glb", target_h=height)
        root.location = (x, y, ground_z(x, y, ("sidewalk", "roads", "block", "terrain")))
        root.rotation_euler = (0, 0, a + (math.pi if flip else 0.0) + math.radians(float(arg("--lamp-yaw", "0"))))
        LAMPS.append(root)
        s += spacing
        n += 1
    USED[f"street:{model}"] = "Kenney City Kit Roads (CC0)"


place_lamps("yeoui_NW", -19.0, 34.0, "light-curved", 9.0, 6.0)
place_lamps("yeoui_NW", 19.0, 34.0, "light-curved", 9.0, 18.0, flip=True)
for x, y, a in [(-26.0, 66.0, 0.0)]:
    pass

# ── 가로수: Gorani 가로수 위치(실측) → 줄기 + 불규칙 수관 덩어리 인스턴스 ──
M_BARK = make_simple("MAT_Bark2", (0.06, 0.045, 0.035), 0.9)
M_LEAFS = [make_simple(f"MAT_Leaf{i}", c, 0.7) for i, c in enumerate([(0.045, 0.11, 0.03), (0.06, 0.13, 0.035), (0.035, 0.09, 0.03)])]


def make_tree_mesh(seed, h=8.5):
    rnd = random.Random(seed)
    me = bpy.data.meshes.new(f"TreeV{seed}")
    bm = bmesh.new()
    cyl(bm, 0, 0, h * 0.28, 0.20, h * 0.56, 0, 8)
    for _ in range(3):                                       # 가지
        a = rnd.uniform(0, 6.28)
        r_ = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.09, radius2=0.05, depth=h * 0.35,
                                   matrix=Matrix.Translation((math.cos(a) * h * 0.1, math.sin(a) * h * 0.1, h * 0.62)) @
                                   Matrix.Rotation(rnd.uniform(0.3, 0.6), 4, (-math.sin(a), math.cos(a), 0)))
    for _ in range(70):                                      # 수관 = 비균등 스케일 + 노이즈 이동 덩어리
        a = rnd.uniform(0, 6.28)
        rr = rnd.uniform(0.0, 0.36) * h * (1.0 if rnd.random() > 0.3 else 0.5)
        cz = h * rnd.uniform(0.58, 1.05)
        rad = rnd.uniform(0.55, 1.15)
        mat = Matrix.Translation((math.cos(a) * rr, math.sin(a) * rr, cz)) @ Matrix.Diagonal((rad, rad * rnd.uniform(0.8, 1.1), rad * 0.8, 1.0))
        res = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0, matrix=mat)
        mi = rnd.randrange(3) + 1
        for v in res["verts"]:
            v.co += Vector((rnd.uniform(-0.07, 0.07), rnd.uniform(-0.07, 0.07), rnd.uniform(-0.06, 0.06)))
        for f in {f for v in res["verts"] for f in v.link_faces}:
            f.material_index = mi
            f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.materials.append(M_BARK)
    for m in M_LEAFS:
        me.materials.append(m)
    return me


TREE_MESHES = [make_tree_mesh(s) for s in range(4)]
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
for k, (cx, cy) in enumerate(TREE_POS):
    ob = bpy.data.objects.new("Tree", TREE_MESHES[k % len(TREE_MESHES)])
    scene.collection.objects.link(ob)
    s = random.uniform(0.9, 1.25)
    ob.location = (cx, cy, ground_z(cx, cy, ("sidewalk", "green", "block", "terrain")) if False else ground_z(cx, cy, ("sidewalk", "block", "terrain", "roads")))
    ob.rotation_euler = (0, 0, random.uniform(0, 6.28))
    ob.scale = (s, s, s)
USED["trees"] = f"procedural canopy ×{len(TREE_POS)} at Gorani tree positions (no tree asset in catalog)"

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

CAMS = {
    "A": [-140.0, 10.0, 1.7, 30.0, 10.0, 95.0, 15.0],        # 협곡 전체 (덮어쓰기: --cams)
    "B": [38.0, 150.0, 1.7, 54.0, 84.0, 28.0, 20.0],         # 가로수·차량·로비 근접
    "V": [38.0, 150.0, 1.7, 55.0, 110.0, 16.0, 18.0, 66.0, 84.0, 175.0],   # 영상: 위치 + 시작 타겟 + 렌즈 + 끝 타겟
}
if arg("--cams"):
    CAMS.update(json.load(open(arg("--cams"), encoding="utf8")))


EXTRA = []     # 스틸 A 전용 전경 차량(화면 좌표로 노면에 배치)
A_EXTRA = [("sedan", 4.8, 0.26, 0.90, 0.60, 0.86, "white"), ("suv", 4.9, 0.78, 0.86, 0.98, 0.83, "black"),
           ("taxi", 4.8, 0.55, 0.80, 0.70, 0.79, None)]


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
    for mname, ln, u, v, u2, v2, tint in A_EXTRA:
        p1, p2 = screen_ground(u, v), screen_ground(u2, v2)
        if p1 is None or p2 is None:
            continue
        root, objs, dim = import_glb(f"{KENNEY_CAR}/{mname}.glb", target_len=ln)
        if tint:
            tint_car(objs, tint)
        root.location = p1
        a = math.atan2(p2.y - p1.y, p2.x - p1.x)
        root.rotation_euler = (0, 0, a - (math.pi / 2 if root["long_axis"] == "Y" else 0.0) + math.radians(YAW_FIX))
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
        base = a - (math.pi / 2 if c["la"] == "Y" else 0.0)
        c["root"].rotation_euler = (0, 0, base + math.radians(YAW_FIX))


def rel_z(x, y, z):
    return z + ground_z(x, y) if z < 60 else z


def set_still(name):
    x, y, z, tx, ty, tz, lens = CAMS[name][:7]
    cam.location = (x, y, rel_z(x, y, z))
    tgt.location = (tx, ty, tz)
    cam_d.lens = lens
    print("CAM", name, tuple(round(v, 1) for v in cam.location), "ground", round(ground_z(x, y), 2))


def set_video(frame):
    v = CAMS["V"]
    t = (frame - 1) / (VF - 1)
    q = min(max((t - 0.12) / 0.88, 0.0), 1.0)
    e = q * q * (3 - 2 * q)
    cam.location = (v[0] + 3.0 * t, v[1] + 2.0 * t, rel_z(v[0], v[1], v[2]))
    tgt.location = (v[3] + (v[7] - v[3]) * e, v[4] + (v[8] - v[4]) * e, v[5] + (v[9] - v[5]) * e)
    cam_d.lens = v[6]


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

times = {}
os.makedirs(OUT, exist_ok=True)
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
           "removed_gorani_islands": removed, "cars": len(CARS), "car_pos_last_frame": CAR_POS, "lamps": len(LAMPS), "trees": len(TREE_POS),
           "devices": [(d.name, d.type, d.use) for d in prefs.devices], "cams": CAMS},
          open(os.path.join(OUT, "run_info.json"), "w"), indent=1, default=str)
if "--save-blend" in ARGV:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "hero.blend"))
print("HERO_DONE", json.dumps(times))
