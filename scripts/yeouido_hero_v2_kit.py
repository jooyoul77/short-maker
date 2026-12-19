"""yeouido_hero_v2 부품 모음 — `three3d_yeouido_hero_v2.py` 가 exec 로 불러 같은 전역(bpy·bmesh·재질·box)을 공유한다.

1) 커튼월 파사드 빌더: Gorani 건물 외곽선(수직 벽 면) 그대로 위에 실사 커튼월을 입힌다.
   (하늘 반사 유리 + 깊은 외부 멀리언 + 층별 스팬드럴 + 1 m 안쪽 내부 차단 면 + 1층 어두운 투명 로비 + 기둥·캐노피 + 화강암 기단)
2) 절차 차량(실제 비율 세단·SUV·해치백·밴 + 택시): 부드러운 곡면 차체·유리·휠 아치·타이어/림·램프·번호판
3) 신호등(암 폴 + 가로 3구 헤드)
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


# ───────────────────────── 회전 박스 ─────────────────────────
def obox(bm, cx, cy, cz, sa, sd, sz, ang, mi, mats=None):
    """sa = 접선(벽 방향) 길이, sd = 바깥 두께, sz = 높이. ang = 접선 각(rad). 법선 +y_local = 바깥."""
    c, s = math.cos(ang), math.sin(ang)
    v = {}
    for ix, dx in enumerate((-0.5, 0.5)):
        for iy, dy in enumerate((-0.5, 0.5)):
            for iz, dz in enumerate((-0.5, 0.5)):
                lx, ly = dx * sa, dy * sd
                v[(ix, iy, iz)] = bm.verts.new((cx + lx * c - ly * s, cy + lx * s + ly * c, cz + dz * sz))
    for q in (
        ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)),
        ((0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)),
        ((0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)),
        ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)),
        ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)),
        ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)),
    ):
        f = bm.faces.new([v[k] for k in q])
        f.material_index = mi


def quad(bm, p0, p1, p2, p3, mi):
    f = bm.faces.new([bm.verts.new(p) for p in (p0, p1, p2, p3)])
    f.material_index = mi
    return f


# 재질 슬롯 인덱스(파사드 메시 공통)
S_GLASS, S_MULL, S_SPAN, S_LGLASS, S_GRAN, S_CORE, S_LWALL, S_PLINTH, S_COL, S_ROOF, S_GLOW = range(11)


def facade_wall(bm, p0, p1, nout, zb, zt0, zt1, lobby, pitch, reveal=0.45, mull_step=1.5, parapet=True):
    """한 벽(수직 평면). p0→p1, nout = 바깥 단위법선(xy). zt0/zt1 = 양 끝 상단 높이(사선 크라운 가능)."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    Ln = math.hypot(dx, dy)
    if Ln < 0.6:
        return
    t = (dx / Ln, dy / Ln)
    left = (-t[1], t[0])
    if left[0] * nout[0] + left[1] * nout[1] < 0:               # 접선의 왼쪽이 바깥이 되도록 방향 뒤집기
        p0, p1, zt0, zt1 = p1, p0, zt1, zt0
        t = (-t[0], -t[1])
        left = (-t[1], t[0])
    ang = math.atan2(t[1], t[0])
    n = left

    def pt(s, off, z):
        return (p0[0] + t[0] * s + n[0] * off, p0[1] + t[1] * s + n[1] * off, z)

    def top_at(s):
        return zt0 + (zt1 - zt0) * (s / Ln)

    z_lo = zb + lobby
    # 유리면(0.12 m 후퇴) — 사선 상단 지원
    quad(bm, pt(0, -0.12, z_lo), pt(Ln, -0.12, z_lo), pt(Ln, -0.12, zt1), pt(0, -0.12, zt0), S_GLASS)
    # §6 내부 차단 면(유리 1 m 안쪽, 안쪽을 향함이 아니라 바깥을 향해 빛을 막는 짙은 콘크리트)
    quad(bm, pt(0, -1.0, z_lo), pt(Ln, -1.0, z_lo), pt(Ln, -1.0, zt1 - 0.3), pt(0, -1.0, zt0 - 0.3), S_CORE)
    # 층 스팬드럴(깊은 수평 리브) — 층 경계마다 1.15 m 띠
    nf = int((min(zt0, zt1) - z_lo - 1.0) / pitch)
    for f in range(nf + 1):
        zc = z_lo + f * pitch + 0.55
        if zc + 0.6 > min(zt0, zt1) + 0.01 and zt0 == zt1:
            break
        obox(bm, *pt(Ln / 2, 0.08, zc)[:2], zc, Ln, reveal * 0.75, 1.15, ang, S_SPAN)
    # 수직 멀리언(깊이 reveal) — 사선 상단은 높이를 따라간다
    nm = max(1, int(round(Ln / mull_step)))
    for k in range(nm + 1):
        s = k * Ln / nm
        h = top_at(s) - z_lo
        if h < 1.0:
            continue
        x, y, _ = pt(s, reveal * 0.5 - 0.1, 0)
        obox(bm, x, y, z_lo + h / 2, 0.16, reveal, h, ang, S_MULL)
    # 옥상 파라펫(상단 띠)
    if parapet and abs(zt0 - zt1) < 0.01:
        x, y, _ = pt(Ln / 2, 0.1, 0)
        obox(bm, x, y, zt0 + 0.45, Ln + 0.3, 0.55, 1.1, ang, S_SPAN)
    # 1층 로비: 어두운 투명 유리 + 기둥 + 캐노피 + 내부 벽 + 화강암 기단
    if lobby > 0:
        quad(bm, pt(0, -0.6, zb + 0.5), pt(Ln, -0.6, zb + 0.5), pt(Ln, -0.6, z_lo), pt(0, -0.6, z_lo), S_LGLASS)
        quad(bm, pt(0, -2.6, zb + 0.5), pt(Ln, -2.6, zb + 0.5), pt(Ln, -2.6, z_lo - 0.3), pt(0, -2.6, z_lo - 0.3), S_LWALL)
        quad(bm, pt(0, -2.5, z_lo - 1.0), pt(Ln, -2.5, z_lo - 1.0), pt(Ln, -2.5, z_lo - 1.5), pt(0, -2.5, z_lo - 1.5), S_GLOW)
        nc = max(1, int(round(Ln / 6.0)))
        for k in range(nc + 1):
            x, y, _ = pt(k * Ln / nc, 0.15, 0)
            obox(bm, x, y, zb + lobby / 2, 0.8, 0.8, lobby, ang, S_COL)
        x, y, _ = pt(Ln / 2, 0.9, 0)
        obox(bm, x, y, z_lo - 0.3, Ln + 0.4, 2.8, 0.6, ang, S_PLINTH)         # 캐노피 슬래브
    x, y, _ = pt(Ln / 2, 0.15, 0)
    obox(bm, x, y, zb + 0.3, Ln + 0.3, 0.9, 0.6, ang, S_GRAN)                  # 화강암 기단


def roof_face(bm, pts3, mi=S_ROOF):
    try:
        bm.faces.new([bm.verts.new(p) for p in pts3]).material_index = mi
    except ValueError:
        pass


def islands_of(bm):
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


def facade_from_mesh(src_obj, out_bms, glass_variants, height_override=None, min_h=9.0):
    """Gorani 건물 메시(벽 면)를 읽어 같은 외곽선·높이로 파사드를 out_bms[variant] 에 추가. 반환: 처리 섬 수·벽 수."""
    bm0 = bmesh.new()
    bm0.from_mesh(src_obj.data)
    bm0.faces.ensure_lookup_table()
    n_isl = n_wall = 0
    for vs in islands_of(bm0):
        zs = [v.co.z for v in vs]
        zmin, zmax = min(zs), max(zs)
        if zmax - zmin < min_h:
            continue
        cx = sum(v.co.x for v in vs) / len(vs)
        cy = sum(v.co.y for v in vs) / len(vs)
        faces = {f for v in vs for f in v.link_faces}
        key = int(abs(cx * 7.3 + cy * 3.1)) % len(glass_variants)
        bmv = out_bms[key]
        h_tot = zmax - zmin
        lobby = 7.0 if h_tot > 60 else (5.0 if h_tot > 24 else 0.0)
        zmap = None
        if height_override:
            for (hx, hy), hh in height_override.items():
                if math.hypot(cx - hx, cy - hy) < 14.0:
                    zmap = (lambda z, zmin=zmin, hh=hh, zmax=zmax: zmin + hh if z > zmin + 0.8 * (zmax - zmin) else z)
        zm = zmap or (lambda z: z)
        n_isl += 1
        for f in faces:
            nz = f.normal.z
            if nz > 0.5:
                roof_face(bmv, [(v.co.x, v.co.y, zm(v.co.z)) for v in f.verts])
                continue
            if abs(nz) > 0.3:
                continue
            ends = {}
            for v in f.verts:
                k = (round(v.co.x, 3), round(v.co.y, 3))
                e = ends.setdefault(k, [v.co.z, v.co.z])
                e[0] = min(e[0], v.co.z)
                e[1] = max(e[1], v.co.z)
            if len(ends) != 2:
                continue
            (a, ea), (b, eb) = ends.items()
            zb = min(ea[0], eb[0])
            facade_wall(bmv, a, b, (f.normal.x, f.normal.y), zb, zm(ea[1]), zm(eb[1]), lobby if (ea[1] - zb) > lobby + 6 else 0.0,
                        4.2 if h_tot > 40 else 3.6)
            n_wall += 1
    bm0.free()
    return n_isl, n_wall


# ───────────────────────── 절차 차량 ─────────────────────────
def _smooth(t):
    return t * t * (3 - 2 * t)


def build_car_body(kind):
    """실제 비율 차체. x = 앞, y = 좌, z = 위. 반환 (bmesh, 바퀴 위치, 치수)."""
    P = {
        #        L     W     H    ride belt  hood  cab0  cab1  wheelbase  wr
        "sedan": (4.85, 1.85, 1.46, 0.17, 0.93, 0.86, -0.30, 0.34, 2.85, 0.34),
        "suv": (4.80, 1.92, 1.72, 0.20, 1.06, 0.98, -0.45, 0.46, 2.80, 0.37),
        "hatch": (4.20, 1.78, 1.50, 0.16, 0.90, 0.84, -0.32, 0.46, 2.60, 0.32),
        "van": (5.15, 1.95, 1.98, 0.22, 1.12, 0.96, -0.50, 0.46, 3.10, 0.36),
    }[kind]
    L, W, H, ride, belt, hood, c0f, c1f, wb, wr = P
    N, M = 44, 0
    bm = bmesh.new()
    rings = []
    for i in range(N + 1):
        u = i / N
        x = (u - 0.5) * L                                   # -L/2 .. L/2
        e = min(u, 1 - u)
        taper = 0.50 + 0.50 * min(1.0, (e / 0.10)) ** 0.55  # 앞뒤 끝 폭 감소(둥근 코)
        w = W / 2 * taper
        zb = ride + (0.14 * max(0.0, 1 - e / 0.07) ** 2)    # 앞뒤 립 상승
        front_drop = 0.10 * max(0.0, (x / (L / 2) - 0.55) / 0.45) if x > 0 else 0.0
        zbelt_x = belt - front_drop * 1.2 if x > 0 else belt + 0.02 * (-x / (L / 2))
        zbelt_x = min(zbelt_x, belt)
        # 캐빈 범위
        xa, xb = c0f * L / 1.0 * 0.62 + L * 0.02, c1f * L * 0.62 + L * 0.02
        xa = L * (c0f * 0.62 - 0.01) + 0.0
        xb = L * (c1f * 0.62 - 0.01) + 0.0
        # 캐빈 범위를 [-0.37L, +0.17L] 수준으로(앞창 뒤쪽) — c0f,c1f 는 비례 지표
        xa = L * (-0.5 + (0.28 if kind != "van" else 0.22) + (c0f + 0.5) * 0.0)
        xb = L * (-0.5 + (0.74 if kind != "van" else 0.78))
        if kind == "hatch":
            xa, xb = L * -0.28, L * 0.22
        cab = 0.0
        if xa < x < xb:
            tt = (x - xa) / (xb - xa)
            k = 3.6 if kind == "sedan" else 3.2
            kr = 3.6 if kind in ("sedan",) else (6.5 if kind in ("suv", "van") else 2.8)
            front = min(1.0, tt * k)
            rear = min(1.0, (1 - tt) * kr)
            cab = _smooth(min(front, rear))
        zhood = hood + (belt - hood) * _smooth(max(0.0, min(1.0, (x + L * 0.12) / (L * 0.32)))) if x > -L * 0.12 else belt
        if x > L * 0.12:
            zhood = hood - 0.05 * ((x - L * 0.12) / (L * 0.38))
        if x < -L * 0.30:
            zhood = belt + 0.02 - 0.08 * ((-x - L * 0.30) / (L * 0.20))
        if kind in ("suv", "van") and x < -L * 0.30:
            zhood = belt - 0.04 * ((-x - L * 0.30) / (L * 0.20))
        ztop = zhood
        zroof = zhood + (H - zhood) * cab
        prof = []
        # 반쪽 프로필(y ≥ 0)
        prof.append((0.0, zb))
        prof.append((w * 0.78, zb))
        prof.append((w * 0.96, zb + 0.07))
        prof.append((w * 1.0, zb + (zhood - zb) * 0.45))
        prof.append((w * 0.97, zhood - 0.03))
        if cab > 0.02:
            prof.append((w * 0.88, zhood + 0.015))                        # 벨트라인(캐빈 시작)
            prof.append((w * (0.84 - 0.16 * cab), zhood + (zroof - zhood) * 0.55))
            prof.append((w * (0.80 - 0.20 * cab), zroof - 0.04))
            prof.append((w * 0.48, zroof))
        else:
            prof.append((w * 0.82, zhood + 0.02))
            prof.append((w * 0.55, zhood + 0.035))
        prof.append((0.0, zroof if cab > 0.02 else zhood + 0.04))
        full = [(y, z) for y, z in prof] + [(-y, z) for y, z in reversed(prof[1:-1])]
        rings.append((x, full, cab, len(prof)))
    # 링마다 정점 수가 달라서(캐빈 유무) 고정 정점 수로 맞춘다: 캐빈 없는 링은 프로필을 9점으로 패딩
    NP = max(len(r[1]) for r in rings)
    vr = []
    for x, full, cab, npf in rings:
        pts = list(full)
        while len(pts) < NP:
            # 지붕 쪽 가까운 구간에 정점을 복제해 패딩(면적 0)
            pts.insert(len(pts) // 2, pts[len(pts) // 2])
        vr.append([bm.verts.new((x, y, z)) for y, z in pts])
    for i in range(N):
        for j in range(NP):
            a, b = vr[i][j], vr[i][(j + 1) % NP]
            c, d = vr[i + 1][(j + 1) % NP], vr[i + 1][j]
            if a.co == b.co and c.co == d.co:
                continue
            try:
                f = bm.faces.new((a, d, c, b))
            except ValueError:
                continue
            cab_i = (rings[i][2] + rings[i + 1][2]) / 2
            f.material_index = 0
            f.smooth = True
    for ring, rev in ((vr[0], True), (vr[-1], False)):
        try:
            f = bm.faces.new(ring[::-1] if rev else ring)
            f.material_index = 0
        except ValueError:
            pass
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    # 재질: 캐빈 구간(벨트라인 위) 측면·앞뒤 창 → 유리(1), 지붕 상부(법선 z>0.55) → 도장
    for f in bm.faces:
        c = f.calc_center_median()
        zloc = c.z
        if zloc > belt + 0.05 and abs(f.normal.y) > 0.25 and f.normal.z < 0.6 and c.z < H - 0.06:
            if (kind == "hatch" and -L * 0.30 < c.x < L * 0.30) or (kind != "hatch" and -L * 0.36 < c.x < L * 0.22) or True:
                if abs(f.normal.x) > 0.5 or abs(f.normal.y) > 0.25:
                    f.material_index = 1
        if f.normal.x > 0.55 and zloc > belt + 0.12 and f.normal.z > 0.1 and f.normal.z < 0.8 and c.x < L * 0.3:
            f.material_index = 1       # 앞유리(경사면)
    return bm, wb, wr, (L, W, H)


def make_car_materials():
    def pr(name, col, rough, metal=0.0, clear=0.0):
        m = mat_new(name)
        out = N(m, "ShaderNodeOutputMaterial", 600, 0)
        b = N(m, "ShaderNodeBsdfPrincipled", 300, 0)
        b.inputs["Base Color"].default_value = (*col, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        if clear:
            b.inputs["Coat Weight"].default_value = clear
            b.inputs["Coat Roughness"].default_value = 0.03
        L(m, b, 0, out, "Surface")
        return m, b

    M = {}
    for nm, col, met in (("white", (0.82, 0.83, 0.84), 0.2), ("black", (0.012, 0.012, 0.014), 0.35), ("silver", (0.42, 0.43, 0.45), 0.85),
                         ("gray", (0.12, 0.125, 0.135), 0.7), ("navy", (0.012, 0.02, 0.05), 0.5), ("taxi", (0.9, 0.55, 0.03), 0.3)):
        M["paint_" + nm], _ = pr("MAT_CarPaint_" + nm, col, 0.22, met, clear=1.0)
    M["glass"], b = pr("MAT_CarGlass", (0.01, 0.015, 0.02), 0.04, 0.0)
    b.inputs["Specular IOR Level"].default_value = 0.9
    M["tire"], _ = pr("MAT_CarTire", (0.012, 0.012, 0.013), 0.85)
    M["rim"], _ = pr("MAT_CarRim", (0.55, 0.56, 0.58), 0.28, 1.0)
    M["dark"], _ = pr("MAT_CarDark", (0.004, 0.004, 0.005), 0.7)
    M["head"], b = pr("MAT_CarHead", (0.9, 0.92, 1.0), 0.1)
    b.inputs["Emission Color"].default_value = (0.9, 0.93, 1.0, 1)
    b.inputs["Emission Strength"].default_value = 1.2
    M["tail"], b = pr("MAT_CarTail", (0.5, 0.01, 0.008), 0.15)
    b.inputs["Emission Color"].default_value = (1.0, 0.03, 0.02, 1)
    b.inputs["Emission Strength"].default_value = 1.6
    M["plate"], _ = pr("MAT_CarPlate", (0.75, 0.78, 0.74), 0.4)
    M["chrome"], _ = pr("MAT_CarChrome", (0.7, 0.7, 0.72), 0.15, 1.0)
    M["sign"], b = pr("MAT_TaxiSign", (0.9, 0.9, 0.85), 0.3)
    b.inputs["Emission Color"].default_value = (1.0, 0.95, 0.8, 1)
    b.inputs["Emission Strength"].default_value = 3.0
    return M


def make_car_object(kind, name, CM, taxi=False):
    """완성 차량 오브젝트(차체 + 휠 아치 불리언 + 타이어/림 + 램프). 반환 root Empty (길이 +X 가 전방)."""
    bm, wb, wr, (Ln, Wd, Ht) = build_car_body(kind)
    me = bpy.data.meshes.new(name + "_body")
    bm.to_mesh(me)
    bm.free()
    for k in ("paint_white", "glass"):
        me.materials.append(CM[k])
    body = bpy.data.objects.new(name + "_body", me)
    scene.collection.objects.link(body)
    for p in me.polygons:
        p.use_smooth = True
    sub = body.modifiers.new("sub", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 2
    # 휠 아치 불리언(원통)
    cutters = []
    for sx in (1, -1):
        for ax in (wb / 2, -wb / 2):
            bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=wr + 0.075, depth=0.55, rotation=(math.pi / 2, 0, 0),
                                                location=(ax, sx * (Wd / 2 - 0.14), wr + 0.02))
            c = bpy.context.active_object
            c.name = name + "_cut"
            cutters.append(c)
    # 아치 컷: 모든 컷터를 하나로 합쳐 불리언 1회
    for c in cutters:
        c.select_set(True)
    bpy.context.view_layer.objects.active = cutters[0]
    bpy.ops.object.join()
    cut = bpy.context.active_object
    bm_ = body.modifiers.new("arch", "BOOLEAN")
    bm_.operation = "DIFFERENCE"
    bm_.object = cut
    bm_.solver = "FLOAT"
    bpy.context.view_layer.objects.active = body
    for md in ("sub", "arch"):
        try:
            bpy.ops.object.modifier_apply(modifier=md)
        except RuntimeError:
            pass
    bpy.data.objects.remove(cut, do_unlink=True)
    root = bpy.data.objects.new(name, None)
    scene.collection.objects.link(root)
    body.parent = root
    # 레이캐스트용 BVH (램프·번호판 부착)
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(body, dg)

    def hit(x0, y0, z0, dirv):
        r = bvh.ray_cast(Vector((x0, y0, z0)), Vector(dirv))
        return None if r[0] is None else r[0].x

    ob = bmesh.new()
    pts = []
    # 휠: 타이어(원통) + 림(작은 원통, 금속) + 브레이크 디스크 + 아치 안쪽 어두운 라이너
    wm = bpy.data.meshes.new(name + "_wheels")
    wmat = [CM["tire"], CM["rim"], CM["dark"]]
    for m in wmat:
        wm.materials.append(m)
    wbm = bmesh.new()
    for sx in (1, -1):
        for ax in (wb / 2, -wb / 2):
            yc = sx * (Wd / 2 - 0.13)
            R = Matrix.Translation((ax, yc, wr)) @ Matrix.Rotation(math.pi / 2, 4, "X")
            res = bmesh.ops.create_cone(wbm, cap_ends=True, segments=28, radius1=wr, radius2=wr, depth=0.235, matrix=R)
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = 0
                f.smooth = True
            R2 = Matrix.Translation((ax, yc + sx * 0.035, wr)) @ Matrix.Rotation(math.pi / 2, 4, "X")
            res = bmesh.ops.create_cone(wbm, cap_ends=True, segments=24, radius1=wr * 0.66, radius2=wr * 0.66, depth=0.22, matrix=R2)
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = 1
            R3 = Matrix.Translation((ax, sx * (Wd / 2 - 0.26), wr)) @ Matrix.Rotation(math.pi / 2, 4, "X")
            res = bmesh.ops.create_cone(wbm, cap_ends=True, segments=24, radius1=wr + 0.05, radius2=wr + 0.05, depth=0.12, matrix=R3)
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = 2
            for k in range(5):                                          # 림 스포크 홈
                a = k * 2 * math.pi / 5
                obox_local = Matrix.Translation((ax + math.cos(a) * wr * 0.33, yc + sx * 0.15, wr + math.sin(a) * wr * 0.33)) @ \
                    Matrix.Rotation(a, 4, "Y") @ Matrix.Diagonal((wr * 0.34, 0.03, wr * 0.07, 1))
                rr = bmesh.ops.create_cube(wbm, size=1.0, matrix=obox_local)
                for f in {f for v in rr["verts"] for f in v.link_faces}:
                    f.material_index = 2
    wbm.to_mesh(wm)
    wbm.free()
    wh = bpy.data.objects.new(name + "_wheels", wm)
    scene.collection.objects.link(wh)
    wh.parent = root
    # 램프·그릴·번호판·거울·택시 사인
    lm = bpy.data.meshes.new(name + "_trim")
    for m in (CM["head"], CM["tail"], CM["dark"], CM["plate"], CM["chrome"], CM["sign"]):
        lm.materials.append(m)
    lb = bmesh.new()

    def plate(xhit, y, z, w, hgt, d, mi, flip=1):
        cx = xhit - flip * 0.005
        r = bmesh.ops.create_cube(lb, size=1.0, matrix=Matrix.Translation((cx, y, z)) @ Matrix.Diagonal((d, w, hgt, 1)))
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = mi

    zl = belt_z = {"sedan": 0.72, "suv": 0.86, "hatch": 0.70, "van": 0.88}[kind]
    for sy in (-1, 1):
        xf = hit(Ln, sy * Wd * 0.33, zl, (-1, 0, 0))
        if xf is not None:
            plate(xf - 0.01, sy * Wd * 0.34, zl, 0.40, 0.085, 0.05, 0)              # 헤드램프
        xr = hit(-Ln, sy * Wd * 0.33, zl + 0.04, (1, 0, 0))
        if xr is not None:
            plate(xr + 0.01, sy * Wd * 0.34, zl + 0.04, 0.42, 0.10, 0.05, 1, -1)    # 테일램프
    xf = hit(Ln, 0, zl - 0.18, (-1, 0, 0))
    if xf is not None:
        plate(xf - 0.01, 0, zl - 0.17, 0.78, 0.11, 0.045, 2)                          # 그릴·범퍼 개구
        plate(xf - 0.015, 0, zl - 0.32, 0.50, 0.12, 0.03, 3)                          # 번호판(앞)
    xr = hit(-Ln, 0, zl - 0.1, (1, 0, 0))
    if xr is not None:
        plate(xr + 0.015, 0, zl - 0.10, 0.50, 0.12, 0.03, 3, -1)                      # 번호판(뒤)
    if taxi:
        xr_roof = Ht - 0.02
        r = bmesh.ops.create_cube(lb, size=1.0, matrix=Matrix.Translation((-0.10, 0, Ht + 0.07)) @ Matrix.Diagonal((0.28, 0.62, 0.13, 1)))
        for f in {f for v in r["verts"] for f in v.link_faces}:
            f.material_index = 5
    lb.to_mesh(lm)
    lb.free()
    tr = bpy.data.objects.new(name + "_trim", lm)
    scene.collection.objects.link(tr)
    tr.parent = root
    root["paint_obj"] = body.name
    root["len"] = Ln
    return root, body


def set_paint(root, mat):
    body = bpy.data.objects[root["paint_obj"]]
    body.material_slots[0].link = "OBJECT"
    body.material_slots[0].material = mat


# ───────────────────────── 신호등 ─────────────────────────
def make_traffic_light(name, CM):
    """암 폴(높이 6.8 m, 암 5.5 m) + 가로 3구 헤드 2기 + 측면 헤드 1기. 원점 = 폴 바닥, 암은 +X."""
    me = bpy.data.meshes.new(name)
    for m in (CM["dark"], CM["chrome"]):
        me.materials.append(m)
    bm = bmesh.new()
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.17, radius2=0.11, depth=6.8,
                                matrix=Matrix.Translation((0, 0, 3.4)))
    for f in {f for v in res["verts"] for f in v.link_faces}:
        f.material_index = 1
        f.smooth = True
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.09, radius2=0.06, depth=5.8,
                                matrix=Matrix.Translation((2.9, 0, 6.35)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
    for f in {f for v in res["verts"] for f in v.link_faces}:
        f.material_index = 1
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    pole = bpy.data.objects.new(name, me)
    scene.collection.objects.link(pole)
    cols = {"r": (1.0, 0.02, 0.02), "y": (1.0, 0.45, 0.02), "g": (0.05, 1.0, 0.25)}
    lamp_mats = {}
    for k, c in cols.items():
        m = make_simple(f"MAT_Lamp_{k}", (c[0] * 0.3, c[1] * 0.3, c[2] * 0.3), 0.15, 0.0, emit=c, emit_s=18.0 if k == "g" else 0.6)
        lamp_mats[k] = m
    for hx in (2.4, 4.6):
        hm = bpy.data.meshes.new(name + "_head")
        hm.materials.append(CM["dark"])
        for m in lamp_mats.values():
            hm.materials.append(m)
        hb = bmesh.new()
        bmesh.ops.create_cube(hb, size=1.0, matrix=Matrix.Translation((0, 0, 0)) @ Matrix.Diagonal((0.40, 1.55, 0.42, 1)))
        for i, k in enumerate(("r", "y", "g")):
            yy = (-0.5 + i * 0.5)
            res = bmesh.ops.create_cone(hb, cap_ends=True, segments=20, radius1=0.15, radius2=0.15, depth=0.05,
                                        matrix=Matrix.Translation((-0.205, yy, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = i + 1
            res = bmesh.ops.create_cone(hb, cap_ends=True, segments=20, radius1=0.15, radius2=0.15, depth=0.05,
                                        matrix=Matrix.Translation((0.205, yy, 0)) @ Matrix.Rotation(math.pi / 2, 4, "Y"))
            for f in {f for v in res["verts"] for f in v.link_faces}:
                f.material_index = i + 1
        hb.to_mesh(hm)
        hb.free()
        ho = bpy.data.objects.new(name + "_head", hm)
        scene.collection.objects.link(ho)
        ho.parent = pole
        ho.location = (hx, 0, 6.0)
        ho.rotation_euler = (0, 0, math.pi / 2)        # 램프 면이 -Y/+Y 쪽(도로 진행 방향과 직각 → 암이 도로 위에서 접근 차량을 향함)
    return pole
