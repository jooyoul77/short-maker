"""여의도 히어로 씬 v2 — Gorani 여의도 배경 위에 파크원 타워1(69층 333 m) + Three IFC(284 m) 실측 배치.

실행(로컬 전용):
  blender -b --factory-startup --python scripts/three3d_yeouido_hero_v2.py -- --out <dir> [--stills] [--video] [--preview]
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
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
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



# ═════════════════ v2 §A 커튼월 빌더 (3D_BUILDING_SPEC: 하늘 반사 유리·외부 멀리언·층별 스팬드럴·내부 차단 큐브·1층 투명 로비·화강암) ═════════════════
M_IFC_SPAN = make_simple("MAT_IFC_Spandrel", (0.10, 0.12, 0.14), 0.25, 0.7)
M_IFC_MULL = make_simple("MAT_IFC_Mullion", (0.55, 0.57, 0.6), 0.3, 0.9)
M_MULL_DARK = make_simple("MAT_Mullion_Dark", (0.07, 0.075, 0.08), 0.35, 0.85)
M_SPAN_WARM = make_simple("MAT_Spandrel_Warm", (0.16, 0.15, 0.14), 0.3, 0.6)


def glass_variant(name, col):
    m = M_GLASS.copy()
    m.name = name
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["Base Color"].default_value = (*col, 1)
    return m


GLASS_VARS = [M_GLASS, glass_variant("MAT_Glass_Teal", (0.22, 0.42, 0.46)), glass_variant("MAT_Glass_Steel", (0.30, 0.38, 0.50)),
              glass_variant("MAT_Glass_Gray", (0.40, 0.46, 0.50))]


def area(poly):
    return 0.5 * sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))


def clean_poly(poly, min_edge=0.8, ang_tol=0.02):
    pts = list(poly)
    ch = True
    while ch and len(pts) > 3:
        ch = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            d1 = (b[0] - a[0], b[1] - a[1])
            d2 = (c[0] - b[0], c[1] - b[1])
            l1, l2 = math.hypot(*d1), math.hypot(*d2)
            if l1 < min_edge or (l1 > 1e-6 and l2 > 1e-6 and abs(d1[0] * d2[1] - d1[1] * d2[0]) / (l1 * l2) < ang_tol and d1[0] * d2[0] + d1[1] * d2[1] > 0):
                pts.pop(i)
                ch = True
                break
    return pts


def offset_poly(poly, d):
    """CCW 다각형을 안쪽으로 d(m) 이동(마이터)."""
    n = len(poly)
    out = []
    for i in range(n):
        a, b, c = poly[i - 1], poly[i], poly[(i + 1) % n]
        n1 = _onorm(a, b)
        n2 = _onorm(b, c)
        k = 1.0 + n1[0] * n2[0] + n1[1] * n2[1]
        k = max(k, 0.35)
        out.append((b[0] - d * (n1[0] + n2[0]) / k, b[1] - d * (n1[1] + n2[1]) / k))
    return out


def _onorm(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l = math.hypot(dx, dy) or 1.0
    return (dy / l, -dx / l)          # CCW 외곽선의 바깥 법선


def chamfer_rect(w, d, c):
    hw, hd = w / 2, d / 2
    return [(-hw + c, -hd), (hw - c, -hd), (hw, -hd + c), (hw, hd - c), (hw - c, hd), (-hw + c, hd), (-hw, hd - c), (-hw, -hd + c)]


def obox(bm, cx, cy, cz, sx, sy, sz, ang, mi):
    r = bmesh.ops.create_cube(bm, size=1.0)
    v = r["verts"]
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=v)
    bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(ang, 3, "Z"), verts=v)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=v)
    for f in {f for x in v for f in x.link_faces}:
        f.material_index = mi


def prism(bm, poly, za, zb, mi_side, mi_cap=None):
    """다각형 기둥(옆면 + 선택적 윗면). CCW → 바깥 법선."""
    n = len(poly)
    lo = [bm.verts.new((p[0], p[1], za)) for p in poly]
    hi = [bm.verts.new((p[0], p[1], zb)) for p in poly]
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((lo[i], lo[j], hi[j], hi[i]))
        f.material_index = mi_side
    if mi_cap is not None:
        try:
            f = bm.faces.new(hi)
            f.material_index = mi_cap
        except ValueError:
            pass


def curtain_segment(bm, poly, z0, z1, pitch=4.2, mull_w=0.2, mull_d=0.5, span_d=0.42, mull_sp=3.0, lobby=0.0, gi=0, mmat=1, smat=2, roof=True):
    """poly(CCW) 외곽선을 z0..z1 커튼월로 감싼다. lobby>0 이면 1층 투명 로비+기둥+캐노피+연석."""
    zs = z0 + lobby
    n = len(poly)
    prism(bm, poly, zs, z1, gi, smat)                                     # 유리 샤프트
    inner = offset_poly(poly, 1.0)
    if area(inner) > 4:
        prism(bm, inner, zs, z1 - 0.1, 5, 5)                              # §6 내부 차단 큐브(1 m 안쪽)
    nfl = max(1, int((z1 - zs) / pitch))
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 0.8:
            continue
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        nx, ny = _onorm(a, b)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        for f in range(nfl):
            obox(bm, mx + nx * 0.04, my + ny * 0.04, zs + f * pitch + 0.5 + 0.2, L + 0.25, span_d, 1.0, ang, smat)     # 층별 스팬드럴 띠
        nm = max(1, int(round(L / mull_sp)))
        for k in range(nm + 1):
            t = k / nm
            px, py = a[0] + (b[0] - a[0]) * t + nx * (mull_d / 2 - 0.02), a[1] + (b[1] - a[1]) * t + ny * (mull_d / 2 - 0.02)
            obox(bm, px, py, (zs + z1) / 2, mull_w, mull_d, z1 - zs, ang, mmat)                                      # 외부 수직 멀리언
        if roof:
            obox(bm, mx + nx * 0.1, my + ny * 0.1, z1 + 0.6, L + 0.3, 0.45, 1.2, ang, smat)                          # 옥상 파라펫
        if lobby > 0:
            # 로비: 어두운 투명 유리(0.6 m 후퇴) + 기둥 + 캐노피 + 화강암 기단
            lob_in = 0.6
            obox(bm, mx - nx * lob_in, my - ny * lob_in, z0 + 0.9 + (lobby - 0.9) / 2, L, 0.12, lobby - 0.9, ang, 3)
            nc = max(1, int(round(L / 6.0)))
            for k in range(nc + 1):
                t = k / nc
                obox(bm, a[0] + (b[0] - a[0]) * t + nx * 0.3, a[1] + (b[1] - a[1]) * t + ny * 0.3, z0 + lobby / 2, 0.8, 0.8, lobby, ang, 8)
            obox(bm, mx + nx * 0.5, my + ny * 0.5, zs + 0.3, L + 1.6, 1.8, 0.6, ang, 7)
            obox(bm, mx + nx * 0.3, my + ny * 0.3, z0 + 0.45, L + 1.2, 1.6, 0.9, ang, 7)
    if lobby > 0:
        core = offset_poly(poly, max(2.5, min(7.0, 0.22 * math.sqrt(abs(area(poly))))))
        if area(core) > 6:
            prism(bm, core, z0 + 0.9, zs, 6, 6)


def crystal_cap(bm, poly, z, inset, h_lo, h_hi, axis_ang, gi=0, smat=2):
    """IFC 식 크리스털 지붕: 안쪽으로 접히는 사면 + 한쪽이 높은 비스듬한 상단면."""
    inner = offset_poly(poly, inset)
    ux, uy = math.cos(axis_ang), math.sin(axis_ang)
    ps = [p[0] * ux + p[1] * uy for p in poly]
    lo_, hi_ = min(ps), max(ps)
    n = len(poly)
    base = [bm.verts.new((p[0], p[1], z)) for p in poly]
    top = []
    for q in inner:
        t = ((q[0] * ux + q[1] * uy) - lo_) / max(hi_ - lo_, 1e-3)
        top.append(bm.verts.new((q[0], q[1], z + h_lo + (h_hi - h_lo) * t)))
    for i in range(n):
        j = (i + 1) % n
        try:
            f = bm.faces.new((base[i], base[j], top[j], top[i]))
            f.material_index = gi if (i % 2 == 0) else smat
        except ValueError:
            pass
    try:
        f = bm.faces.new(top)
        f.material_index = smat
    except ValueError:
        pass


def finish_building(name, bm, glass_mat):
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in [glass_mat, M_IFC_MULL, M_IFC_SPAN, M_LOBBY_GLASS, M_GRANITE, M_CORE, M_LOBBY_WALL, M_PLINTH, M_COLUMN]:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


# ═════════════════ v2 §B Gorani 건물 전부를 실측 외곽선 그대로 커튼월로 교체 ═════════════════
def roof_groups(bm_island_faces):
    """섬의 위를 향한 면들을 (지붕 높이별) 연결 성분으로 묶어 외곽선 루프 목록으로 반환."""
    by_z = {}
    for f in bm_island_faces:
        if f.normal.z > 0.9:
            by_z.setdefault(round(sum(v.co.z for v in f.verts) / len(f.verts) * 2) / 2, []).append(f)
    out = []
    for z, fs in by_z.items():
        fset = set(fs)
        nxt = {}
        for f in fs:
            for lp in f.loops:
                e = lp.edge
                if sum(1 for ff in e.link_faces if ff in fset) == 1:
                    nxt[(round(lp.vert.co.x, 2), round(lp.vert.co.y, 2))] = (round(lp.link_loop_next.vert.co.x, 2), round(lp.link_loop_next.vert.co.y, 2))
        seen = set()
        for s in list(nxt):
            if s in seen:
                continue
            loop, cur = [], s
            while cur not in seen and cur in nxt:
                seen.add(cur)
                loop.append(cur)
                cur = nxt[cur]
            if cur == s and len(loop) >= 3:
                out.append((z, loop))
    return out


def gather_building_plan(maxr=450.0, min_h=8.0):
    ob = GO["buildings"]
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.faces.ensure_lookup_table()
    plans, kill = [], []
    for vs in islands(bm):
        zs = [v.co.z for v in vs]
        cx = sum(v.co.x for v in vs) / len(vs)
        cy = sum(v.co.y for v in vs) / len(vs)
        if math.hypot(cx, cy) > maxr or max(zs) - min(zs) < min_h:
            continue
        vset = set(vs)
        fs = [f for f in bm.faces if all(v in vset for v in f.verts)] if False else list({f for v in vs for f in v.link_faces})
        loops = []
        for z, lp in roof_groups(fs):
            poly = clean_poly(lp)
            if len(poly) >= 3 and area(poly) > 0:
                loops.append((z, poly))
        if loops:
            plans.append(dict(c=(cx, cy), zmin=min(zs), zmax=max(zs), loops=loops))
            kill += vs
    bmesh.ops.delete(bm, geom=kill, context="VERTS")
    bm.to_mesh(ob.data)
    bm.free()
    return plans


BPLANS = gather_building_plan()
print("BUILDING_PLANS", len(BPLANS), [round(p["zmax"] - p["zmin"]) for p in BPLANS])
# 새 건물이 대체한 자리의 파라펫 섬(지붕 테두리) 제거
_pc = [p["c"] for p in BPLANS]
removed["parapet_replaced"] = cut_near("parapet", _pc, 60.0)
T2_C = min(_pc, key=lambda c: math.hypot(c[0] - 24.8, c[1] - 58.1))          # 파크원 타워2 (Gorani 건물 레지스트리 상 (24.8, 58.1))
T2_H = 245.0                                                              # 타워2 실제 높이(공개 자료 약 245 m, Gorani 등록 188 m 는 구형)
random.seed(11)
NEWB = []
for bi, pl in enumerate(BPLANS):
    is_t2 = pl["c"] == T2_C
    bm = bmesh.new()
    zmin = pl["zmin"]
    pitch = 4.2 if not is_t2 else 4.4
    gi = random.randrange(len(GLASS_VARS)) if not is_t2 else 0
    mm = M_IFC_MULL if random.random() < 0.5 else M_MULL_DARK
    for z, poly in pl["loops"]:
        zt = z
        if is_t2 and z > pl["zmax"] - 1.0:
            zt = zmin + T2_H - 14.0
        H_ = zt - zmin
        tall = H_ > 120
        lobby_h = 6.0 if H_ > 40 else 0.0
        curtain_segment(bm, poly, zmin, zt, pitch=pitch, mull_d=0.8 if tall else 0.5, span_d=0.5 if tall else 0.42,
                        mull_sp=2.8 if tall else 3.0, lobby=lobby_h, gi=gi, roof=not tall)
        if tall:                                                    # 상단 셋백 + 크리스털 지붕(파크원 타워2도 단조로운 박스 방지)
            up = offset_poly(poly, 5.0)
            if area(up) > 30:
                curtain_segment(bm, up, zt, zt + 10.0, pitch=pitch, mull_d=0.6, lobby=0.0, gi=gi, roof=False)
                up2 = offset_poly(up, 2.0)
                ax = math.atan2(poly[1][1] - poly[0][1], poly[1][0] - poly[0][0])
                if area(up2) > 20:
                    crystal_cap(bm, up, zt + 10.0, 2.0, 5.0, 12.0, ax, gi=gi)
    ob = finish_building(f"BLD_Ctx{bi}", bm, GLASS_VARS[gi])
    NEWB.append(ob)
    # 멀리언 재질 교체(건물별 변주)
    ob.data.materials[1] = mm
print("CTX_BUILDINGS", len(NEWB))
removed["replaced_buildings"] = len(NEWB)
if "--filmic" in ARGV:                                  # 교체되지 않은 저층 Gorani 박스(파란 잔여 블록) 제거 — 카메라 A·B 반경 안
    removed["leftover_low_buildings"] = cut_near("buildings", [(325.0, -75.0), (38.0, 150.0)], float(arg("--drop-r", "220")))
    removed["leftover_low_parapet"] = cut_near("parapet", [(325.0, -75.0), (38.0, 150.0)], float(arg("--drop-r", "220")))


# ═════════════════ v2 §C Three IFC — 면취 평면 + 4단 셋백 + 깊은 멀리언 + 크리스털 상단 ═════════════════
def rot_pts(poly, ang, c):
    ca, sa = math.cos(ang), math.sin(ang)
    return [(c[0] + p[0] * ca - p[1] * sa, c[1] + p[0] * sa + p[1] * ca) for p in poly]


Z2 = ground_z(*IFC_C, order=("sidewalk", "block", "terrain", "roads"))
IFC_LOCAL = chamfer_rect(IFC_W, IFC_D, 7.0)
_a = math.radians(IFC_ANG)
_bm = bmesh.new()
_tiers = [(0.0, 169.0, 0.0), (169.0, 229.0, 2.5), (229.0, 264.0, 6.0), (264.0, 284.0, 10.0)]
for k, (ta, tb, ins) in enumerate(_tiers):
    pl = offset_poly(IFC_LOCAL, ins) if ins else IFC_LOCAL
    curtain_segment(_bm, rot_pts(pl, _a, IFC_C), Z2 + ta, Z2 + tb, pitch=5.0, mull_w=0.25, mull_d=0.9, span_d=0.6, mull_sp=3.0,
                    lobby=9.0 if k == 0 else 0.0, gi=2, mmat=1, smat=2, roof=(k < 3))
_top = rot_pts(offset_poly(IFC_LOCAL, 10.0), _a, IFC_C)
crystal_cap(_bm, _top, Z2 + 284.0, 6.0, 6.0, 22.0, _a + math.radians(90), gi=2)
IFC3 = finish_building("BLD_IFC3", _bm, GLASS_VARS[2])
IFC_TOP = 284.0 + 22.0
TOWER2 = IFC3
curb_ring("IFC3", IFC_C[0], IFC_C[1], 0, _a, IFC_W + 15, IFC_D + 15, None)
for _o in [o for o in scene.objects if o.name.startswith("IFC3_")]:
    _o.location = (IFC_C[0], IFC_C[1], Z2)
    _o.rotation_euler = (0, 0, _a)


# ═════════════════ v2 §D 실사 에셋: Poly Haven CC0 수목·가로등 + 실제 비율 차량(프로젝트 자작) + 신호등 ═════════════════
PH = f"{ASSETS}/models"
USED = {}
random.seed(7)


def import_gltf(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    pts = [o.matrix_world @ Vector(c) for o in new if o.type == "MESH" for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return new, mn, mx


def make_instance_collection(name, path, target_h):
    """glTF 를 숨김 컬렉션에 넣고(바닥 중심 원점, 높이 target_h 로 스케일) 컬렉션 인스턴스로 쓴다."""
    new, mn, mx = import_gltf(path)
    col = bpy.data.collections.new(name)
    scene.collection.children.link(col)
    s = target_h / (mx.z - mn.z)
    root = bpy.data.objects.new(name + "_root", None)
    col.objects.link(root)
    for o in new:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        if o.parent is None:
            o.parent = root
    root.scale = (s, s, s)
    root.location = (-(mn.x + mx.x) / 2 * s, -(mn.y + mx.y) / 2 * s, -mn.z * s)
    for o in new:
        if o.type == "MESH":
            for sl in o.material_slots:
                if sl.material:
                    sl.material.use_backface_culling = False
                    if sl.material.blend_method != "OPAQUE" if hasattr(sl.material, "blend_method") else False:
                        pass
    bpy.context.view_layer.layer_collection.children[name].exclude = True      # 원본은 제외, 인스턴스만 렌더
    return col


def place_instance(col, x, y, z, rz, s=1.0, name="inst"):
    ob = bpy.data.objects.new(name, None)
    ob.instance_type = "COLLECTION"
    ob.instance_collection = col
    scene.collection.objects.link(ob)
    ob.location = (x, y, z)
    ob.rotation_euler = (0, 0, rz)
    ob.scale = (s, s, s)
    return ob


TREE_FILES = [("island_tree_01", 10.5), ("island_tree_02", 9.0), ("island_tree_03", 7.5), ("tree_small_02", 8.0)]
TREE_COLS = []
for _n, _h in TREE_FILES:
    TREE_COLS.append(make_instance_collection("TC_" + _n, f"{PH}/nature/polyhaven_trees/{_n}/{_n}_1k.gltf", _h))
    USED[f"tree:{_n}"] = "Poly Haven (CC0) — 잎 알파 텍스처 포함"
LAMP_COL = make_instance_collection("TC_street_lamp_01", f"{PH}/street/polyhaven_street/street_lamp_01/street_lamp_01_1k.gltf", 9.0)
USED["street_lamp_01"] = "Poly Haven (CC0)"

# ── 차량: 실제 제원(전장·전폭·전고) 비율의 모델링. Poly Haven·Kenney 에 사실형 승용차가 없어 프로젝트 자작(CC0 헌정) ──
M_CAR_GLASS = make_simple("MAT_CarGlass", (0.015, 0.02, 0.025), 0.04, 0.2)
M_TIRE = make_simple("MAT_Tire", (0.012, 0.012, 0.012), 0.75)
M_RIM = make_simple("MAT_Rim", (0.55, 0.56, 0.58), 0.25, 1.0)
M_TRIM = make_simple("MAT_CarTrim", (0.02, 0.02, 0.022), 0.45, 0.2)
M_HEAD = make_simple("MAT_Headlight", (0.9, 0.92, 0.95), 0.1, 0.0, (1.0, 0.95, 0.85), 3.0)
M_TAIL = make_simple("MAT_Taillight", (0.5, 0.02, 0.02), 0.15, 0.0, (1.0, 0.02, 0.02), 4.0)
M_PLATE = make_simple("MAT_Plate", (0.75, 0.78, 0.8), 0.4)
CAR_PAINTS = {}


def car_paint(kind):
    if kind in CAR_PAINTS:
        return CAR_PAINTS[kind]
    col, met, rg = {"white": ((0.72, 0.72, 0.70), 0.35, 0.22), "black": ((0.012, 0.012, 0.014), 0.5, 0.18), "silver": ((0.34, 0.35, 0.36), 0.85, 0.28),
                    "gray": ((0.09, 0.095, 0.10), 0.7, 0.26), "taxi": ((0.62, 0.62, 0.6), 0.3, 0.25), "navy": ((0.012, 0.02, 0.06), 0.6, 0.2)}[kind]
    m = make_simple("MAT_Paint_" + kind, col, rg, met)
    for n in m.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            for k, v in (("Coat Weight", 1.0), ("Coat Roughness", 0.04)):
                if k in n.inputs:
                    n.inputs[k].default_value = v
    CAR_PAINTS[kind] = m
    return m


# kind: (L, W, H, belt, cab_x0 후, cab_x1 전(앞유리 아래), roof_x0, roof_x1, 휠베이스 비율, 바퀴 반경)
CAR_SPEC = {
    "sedan": (4.90, 1.86, 1.45, 0.95, -1.55, 0.95, -1.0, 0.25, 0.30, 0.34),
    "luxury": (5.20, 1.90, 1.48, 0.97, -1.70, 1.10, -1.15, 0.35, 0.31, 0.35),
    "suv": (4.75, 1.92, 1.72, 1.05, -2.10, 1.05, -1.95, 0.55, 0.29, 0.38),
    "hatch": (4.05, 1.77, 1.50, 0.93, -1.85, 0.75, -1.65, 0.20, 0.30, 0.32),
    "van": (5.15, 1.95, 1.95, 1.05, -2.40, 1.75, -2.25, 1.35, 0.28, 0.35),
}


def hull_obj(bm, pts, mi):
    r = bmesh.ops.convex_hull(bm, input=[bm.verts.new(p) for p in pts])
    for f in r["geom"]:
        if isinstance(f, bmesh.types.BMFace):
            f.material_index = mi
    if r["geom_interior"]:
        bmesh.ops.delete(bm, geom=[g for g in r["geom_interior"] if isinstance(g, bmesh.types.BMVert)], context="VERTS")
    return r


def make_car(kind, paint, taxi=False, name="Car"):
    Lc, Wc, Hc, belt, cx0, cx1, rx0, rx1, wbr, wr = CAR_SPEC[kind]
    hw = Wc / 2
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    # 하체(보닛·트렁크 포함)
    pts = []
    for sy in (-1, 1):
        pts += [(Lc / 2, sy * hw * 0.93, 0.30), (-Lc / 2, sy * hw * 0.93, 0.30), (Lc / 2 - 0.02, sy * hw * 0.90, belt - 0.12 if kind != "van" else belt - 0.02),
                (-Lc / 2 + 0.02, sy * hw * 0.90, belt + 0.02), (Lc / 2 - 0.9, sy * hw * 0.95, belt), (-Lc / 2 + 0.9, sy * hw * 0.95, belt),
                (0.0, sy * hw, 0.55), (0.0, sy * hw * 0.97, belt)]
    hull_obj(bm, pts, 0)
    # 캐빈(유리)
    cp = []
    for sy in (-1, 1):
        cp += [(cx0, sy * hw * 0.88, belt - 0.02), (cx1, sy * hw * 0.88, belt - 0.02), (rx0, sy * hw * 0.74, Hc - 0.04), (rx1, sy * hw * 0.74, Hc - 0.04)]
    hull_obj(bm, cp, 1)
    # 지붕판·기둥(차체색)
    obox(bm, (rx0 + rx1) / 2, 0, Hc - 0.015, abs(rx1 - rx0) + 0.04, hw * 1.5, 0.05, 0, 0)
    for sx in (cx0 + 0.15, (cx0 + cx1) / 2 - 0.05, cx1 - 0.35):
        for sy in (-1, 1):
            obox(bm, sx + (0.0 if sx > 0 else 0.0), sy * hw * 0.8, (belt + Hc) / 2 - 0.02, 0.09, 0.05, Hc - belt - 0.02, 0, 0)
    # 범퍼·그릴·번호판·등화·사이드미러
    obox(bm, Lc / 2 - 0.02, 0, 0.42, 0.08, Wc * 0.88, 0.22, 0, 3)
    obox(bm, -Lc / 2 + 0.02, 0, 0.42, 0.08, Wc * 0.88, 0.22, 0, 3)
    obox(bm, Lc / 2 + 0.005, 0, 0.62, 0.04, Wc * 0.40, 0.18, 0, 3)
    obox(bm, -Lc / 2 - 0.01, 0, 0.58, 0.03, 0.52, 0.11, 0, 6)
    for sy in (-1, 1):
        obox(bm, Lc / 2 - 0.05, sy * hw * 0.68, belt - 0.22, 0.12, 0.34, 0.10, sy * 0.15, 4)
        obox(bm, -Lc / 2 + 0.03, sy * hw * 0.74, belt - 0.12, 0.06, 0.40, 0.13, 0, 5)
        obox(bm, cx1 - 0.55, sy * (hw + 0.03), belt + 0.03, 0.14, 0.10, 0.10, 0, 0)
    if taxi:
        obox(bm, (rx0 + rx1) / 2, 0, Hc + 0.10, 0.36, 0.20, 0.13, 0, 4)
    # 바퀴
    for sx in (Lc * wbr * 1.15 + 0.1, -Lc * wbr * 1.15 - 0.05):
        for sy in (-1, 1):
            for (rad, wid, mi, dy) in ((wr, 0.23, 2, 0.0), (wr * 0.68, 0.235, 7, 0.0)):
                cyl_bm = bmesh.ops.create_cone(bm, cap_ends=True, segments=28, radius1=rad, radius2=rad, depth=wid,
                                               matrix=Matrix.Translation((sx, sy * (hw - 0.14), wr)) @ Matrix.Rotation(math.pi / 2, 4, "X"))
                for f in {f for v in cyl_bm["verts"] for f in v.link_faces}:
                    f.material_index = mi
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in [paint, M_CAR_GLASS, M_TIRE, M_TRIM, M_HEAD, M_TAIL, M_PLATE, M_RIM]:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    bv = ob.modifiers.new("bev", "BEVEL")
    bv.width = 0.045
    bv.segments = 2
    bv.limit_method = "ANGLE"
    sub = ob.modifiers.new("sub", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    for p_ in me.polygons:
        p_.use_smooth = True
    return ob


# ═════════════════ v2 §E 도로·차량 배치 ═════════════════
CARS = []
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
    "ne_cross": dense(chain(SPL[50], SPL[64], SPL[67], SPL[74])),            # 스틸 A 교차로(남동)의 도로
    "se_ave": dense(chain(SPL[58], SPL[65], SPL[66], SPL[71])),
}
# 차선 오프셋(m): 좌측 +, 우측 −
CAR_PLAN = [("yeoui_NW", -3.6, 70, 11.0), ("yeoui_NW", -7.0, 95, 8.5), ("yeoui_NW", 3.6, 85, 10.0), ("yeoui_NW", 7.0, 120, 9.0),
            ("yeoui_NW", -3.6, 150, 7.0), ("yeoui_NW", 3.6, 5, 11.5), ("yeoui_far", -3.6, 25, 10.0), ("yeoui_far", 3.6, 60, 9.0),
            ("sw_cross", -3.4, 15, 8.0), ("sw_cross", 3.4, 45, 9.0), ("yeoui_NW", -7.0, 60, 9.5), ("yeoui_NW", 7.0, 12, 10.0),
            # 영상·스틸 B 카메라 앞을 지나가는 차량: (x, y, 지점까지 남은 거리 m)
            ("yeoui_NW", -3.6, (44.0, 132.0, -16.0), 9.0), ("yeoui_NW", -7.0, (44.0, 132.0, -34.0), 11.0),
            ("yeoui_NW", 3.6, (44.0, 132.0, -26.0), 10.0), ("yeoui_NW", 7.0, (44.0, 132.0, -50.0), 12.0),
            # 스틸 A / 영상 교차로(남동) 차량
            ("ne_cross", -3.6, (292.0, -82.0, 10.0), 8.0), ("ne_cross", -3.6, (292.0, -82.0, -26.0), 8.5), ("ne_cross", 3.6, (292.0, -82.0, -12.0), 9.0),
            ("ne_cross", 3.6, (292.0, -82.0, 22.0), 9.0), ("ne_cross", -3.6, (292.0, -82.0, 48.0), 7.0), ("se_ave", -3.6, (277.0, -89.0, -20.0), 10.0),
            ("se_ave", 3.6, (277.0, -89.0, -34.0), 9.5), ("se_ave", -3.6, (277.0, -89.0, 18.0), 8.0), ("ne_cross", 3.6, (292.0, -82.0, 60.0), 10.0)]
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



CAR_KINDS = ["sedan", "suv", "taxi", "hatch", "van", "luxury", "sedan", "suv"]
CAR_COLORS = ["white", "black", "silver", "gray", "white", "black", "navy", "silver"]
for i, (rn, off, s0, spd) in enumerate(CAR_PLAN):
    if isinstance(s0, tuple):
        _p = offset_path(ROADS[rn], off)
        _p = _p[::-1] if off > 0 else _p
        s0 = max(2.0, s_near(_p, s0[0], s0[1]) + s0[2])
        CAR_PLAN[i] = (rn, off, s0, spd)
    kd = CAR_KINDS[i % len(CAR_KINDS)]
    taxi = kd == "taxi"
    ob = make_car("sedan" if taxi else kd, car_paint("taxi" if taxi else CAR_COLORS[i % len(CAR_COLORS)]), taxi=taxi, name=f"Car{i}")
    if taxi:
        ob.data.materials[0] = make_simple("MAT_TaxiBody", (0.80, 0.30, 0.02), 0.25, 0.4)
    CARS.append(dict(root=ob, road=rn, off=off, s0=s0, spd=spd, la="X", rev=off > 0))
USED["vehicles"] = "프로젝트 자작 5종(sedan·luxury·suv·hatch·van, 택시 포함) — 실제 제원 비율. Poly Haven/Kenney 에 사실형 승용차 CC0 없음"

# 가로등: Poly Haven street_lamp_01 (CC0)
LAMPS = []
def place_lamps(road, off, spacing, s_start, flip, max_n=40):
    pts = offset_path(ROADS[road], off)
    s, n = s_start, 0
    L_ = poly_len(pts)
    while s < L_ and n < max_n:
        x, y, a = path_at(pts, s)
        LAMPS.append(place_instance(LAMP_COL, x, y, ground_z(x, y, ("sidewalk", "roads", "block", "terrain")),
                                    a + (math.pi if flip else 0.0) + math.radians(float(arg("--lamp-yaw", "90"))), 1.0, "Lamp"))
        s += spacing
        n += 1


place_lamps("yeoui_NW", -19.0, 34.0, 6.0, False)
place_lamps("yeoui_NW", 19.0, 34.0, 18.0, True)
place_lamps("ne_cross", -15.0, 32.0, 4.0, False)
place_lamps("ne_cross", 15.0, 32.0, 20.0, True)

# 교차로 신호등: 두 도로 기준선의 최근접점 → 4 모서리에 신호주(6.5 m 폴 + 3.5 m 암 + LED 3구 2기 + 보행등)
M_POLE = make_simple("MAT_SignalPole", (0.20, 0.21, 0.22), 0.4, 0.8)
M_SIGHEAD = make_simple("MAT_SignalHead", (0.03, 0.03, 0.035), 0.35, 0.3)
M_LED_R = make_simple("MAT_LED_Red", (0.4, 0.02, 0.02), 0.2, 0.0, (1.0, 0.03, 0.02), 25.0)
M_LED_G = make_simple("MAT_LED_Green", (0.02, 0.3, 0.1), 0.2, 0.0, (0.05, 1.0, 0.25), 18.0)
M_LED_OFF = make_simple("MAT_LED_Off", (0.015, 0.015, 0.015), 0.2)


def make_signal(red):
    bm = bmesh.new()
    cyl(bm, 0, 0, 3.25, 0.12, 6.5, 0, 12)
    obox(bm, 1.7, 0, 6.2, 3.4, 0.11, 0.11, 0, 0)
    for hx in (1.2, 3.0):
        obox(bm, hx, 0, 5.75, 1.05, 0.34, 0.34, 0, 1)
        for k in range(3):
            lit = (red and k == 0) or ((not red) and k == 2)
            mi = (2 if k == 0 else 3) if lit else 4
            cyl(bm, hx - 0.32 + k * 0.32, 0.18, 5.75, 0.11, 0.04, mi, 14)
    obox(bm, 0.0, 0.2, 2.8, 0.35, 0.22, 0.4, 0, 1)
    me = bpy.data.meshes.new("Signal")
    bm.to_mesh(me)
    bm.free()
    for m in (M_POLE, M_SIGHEAD, M_LED_R, M_LED_G, M_LED_OFF):
        me.materials.append(m)
    for f in me.polygons:
        pass
    return me


def nearest_cross(pa, pb):
    best = (1e9, None)
    for p in pa[::2]:
        for q in pb[::2]:
            d = math.hypot(p[0] - q[0], p[1] - q[1])
            if d < best[0]:
                best = (d, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2))
    return best


_d, XC = nearest_cross(ROADS["ne_cross"], ROADS["se_ave"])
print("INTERSECTION", XC, "gap", round(_d, 1))
SIG = []
if XC:
    _s = s_near(ROADS["ne_cross"], *XC)
    _x, _y, _a = path_at(ROADS["ne_cross"], _s)
    for sgn in (-1, 1):
        for k, along in enumerate((-11.0, 11.0)):
            px = _x + math.cos(_a) * along + (-math.sin(_a)) * sgn * 12.5
            py = _y + math.sin(_a) * along + math.cos(_a) * sgn * 12.5
            ob = bpy.data.objects.new("Signal", make_signal(red=(k == 0)))
            scene.collection.objects.link(ob)
            ob.location = (px, py, ground_z(px, py, ("sidewalk", "roads", "block", "terrain")))
            ob.rotation_euler = (0, 0, _a + (math.pi / 2 if sgn > 0 else -math.pi / 2) + (math.pi if k else 0.0))
            SIG.append(ob)
USED["traffic_signals"] = f"교차로 신호등 {len(SIG)}기 (프로젝트 자작, 실제 폴·암·LED 3구 구조 — Poly Haven 에 신호등 없음)"

# 가로수: Gorani 실측 위치에 Poly Haven 수목(잎 알파 텍스처) 인스턴스. 시야 안(카메라 앵커 반경)만 배치
_bm2 = bmesh.new()
_bm2.from_mesh(GO["trees"].data)
TREE_POS = []
for vs in islands(_bm2):
    cx = sum(v.co.x for v in vs) / len(vs)
    cy = sum(v.co.y for v in vs) / len(vs)
    if min((cx - PARC_C[0]) ** 2 + (cy - PARC_C[1]) ** 2, (cx - IFC_C[0]) ** 2 + (cy - IFC_C[1]) ** 2) < 28.0 ** 2:
        continue
    if any(math.hypot(cx - c[0], cy - c[1]) < 22.0 for c in [(p["c"]) for p in BPLANS if (p["zmax"] - p["zmin"]) > 25]) and False:
        continue
    TREE_POS.append((cx, cy))
_bm2.free()
TREE_RADIUS = float(arg("--tree-r", "150"))
_ANCH = [(325.0, -75.0), (38.0, 150.0), (46.0, 130.0), (290.0, -80.0)]        # 카메라 A·B·영상 근방만(시야 밖 가로수는 생략)
n_tree = 0
for k, (cx, cy) in enumerate(TREE_POS):
    if min(math.hypot(cx - a[0], cy - a[1]) for a in _ANCH) > TREE_RADIUS:
        continue
    if min(math.hypot(cx - a[0], cy - a[1]) for a in [(325.0, -75.0), (38.0, 150.0), (40.0, 151.0)]) < 24.0:
        continue                                                          # 카메라 코앞 수관이 화면을 가리지 않도록
    place_instance(TREE_COLS[k % len(TREE_COLS)], cx, cy, ground_z(cx, cy, ("sidewalk", "block", "terrain", "roads")), random.uniform(0, 6.28),
                   random.uniform(0.9, 1.25), "Tree")
    n_tree += 1
USED["trees_placed"] = f"Gorani 가로수 실측 위치 {n_tree}/{len(TREE_POS)}그루(카메라 반경 {TREE_RADIUS:.0f} m)"


# ───────────────── 카메라 ─────────────────
cam_d = bpy.data.cameras.new("Cam")
cam_d.sensor_fit = "HORIZONTAL"
cam_d.sensor_width = 24          # 풀프레임 세로 구도(24×36 mm) — lens 28~35 mm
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

CAMS = {      # [x, y, 지면위높이, tx, ty, tz, lens, shift_y]
    "A": [325.0, -75.0, 1.7, 30.0, 0.0, 125.0, 28.0, 0.12],
    "B": [38.0, 150.0, 1.7, 54.0, 84.0, 28.0, 28.0, 0.05],
    "V": [38.0, 150.0, 1.7, 55.0, 110.0, 16.0, 30.0, 0.08, 66.0, 84.0, 175.0],   # 영상: 위치+시작 타겟+렌즈+shift+끝 타겟
}
if arg("--cams"):
    CAMS.update(json.load(open(arg("--cams"), encoding="utf8")))


def screen_ground(u, v):
    fr = [cam.matrix_world @ c for c in cam_d.view_frame(scene=scene)]     # 카메라 앞 평면 4모서리(월드)
    # view_frame 순서: 우상, 우하, 좌하, 좌상
    rt, rb, lb, lt = fr
    pt = lt.lerp(rt, u).lerp(lb.lerp(rb, u), v)
    d = (pt - cam.matrix_world.translation).normalized()
    hit = scene.ray_cast(bpy.context.evaluated_depsgraph_get(), cam.matrix_world.translation, d)
    return hit[1] if hit[0] else None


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
    x, y, z, tx, ty, tz, lens, sh = CAMS[name][:8]
    cam.location = (x, y, rel_z(x, y, z))
    tgt.location = (tx, ty, tz)
    cam_d.lens = lens
    cam_d.shift_y = sh
    print("CAM", name, tuple(round(v, 1) for v in cam.location), "ground", round(ground_z(x, y), 2))


def set_video(frame):
    v = CAMS["V"]
    t = (frame - 1) / (VF - 1)
    q = min(max((t - 0.12) / 0.88, 0.0), 1.0)
    e = q * q * (3 - 2 * q)
    cam.location = (v[0] + 3.0 * t, v[1] + 2.0 * t, rel_z(v[0], v[1], v[2]))
    tgt.location = (v[3] + (v[8] - v[3]) * e, v[4] + (v[9] - v[4]) * e, v[5] + (v[10] - v[5]) * e)
    cam_d.lens = v[6]
    cam_d.shift_y = v[7]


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
SUFFIX = ""
if "--filmic" in ARGV:
    import yeouido_filmic
    yeouido_filmic.apply(scene, haze_strength=float(arg("--haze", "0.55")), exposure=float(arg("--exposure", "0.0")),
                         glare_strength=float(arg("--glare", "0.18")), grain=float(arg("--grain", "0.07")),
                         vignette=float(arg("--vig", "0.28")))
    SUFFIX = "_filmic"
if "--no-cars" in ARGV:                                 # 자작 박스형 차량은 실사 톤 검증 동안 렌더 제외
    for _c in CARS:
        _c["root"].hide_render = True
        for _ch in _c["root"].children_recursive:
            _ch.hide_render = True
scene.render.image_settings.file_format = "PNG"
scene.render.fps = 24
scene.frame_start, scene.frame_end = 1, VF

times = {}
os.makedirs(OUT, exist_ok=True)
if DO_STILLS or not DO_VIDEO:
    _names = [n for n in CAMS if n != "V" and (not ONLY or n in ONLY.split(","))]
    for nm in _names:
        fr = 48 if nm.startswith("B") else 24
        t1 = time.time()
        scene.frame_set(fr)
        set_cars(fr)
        set_still(nm)
        scene.render.filepath = os.path.join(OUT, f"still_{nm}{SUFFIX}.png")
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
           "removed_gorani_islands": removed, "cars": len(CARS), "car_pos_last_frame": CAR_POS, "lamps": len(LAMPS), "trees": n_tree,
           "devices": [(d.name, d.type, d.use) for d in prefs.devices], "cams": CAMS},
          open(os.path.join(OUT, "run_info.json"), "w"), indent=1, default=str)
if "--save-blend" in ARGV:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "hero.blend"))
print("HERO_DONE", json.dumps(times))
