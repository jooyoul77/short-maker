"""침실 3D v2 — 실사 디테일 스틸 보강 (mp4 금지: 스틸 png/jpg + 가벼운 GIF 만).

v1(mbuild_studio_rooms_v1.room_bedroom) 대비 보강:
 1) 이불·베개·쿠션·스로우: 박스 → 고밀도 메쉬(드레이프 + 노이즈 주름/눌림/접힘), 침대 모서리로 자연스럽게 처짐
 2) 패브릭 CC0 2K 리넨/플리스 알베도+노멀+러프니스 + Sheen, 가구·프레임 Bevel(모따기), 목재/바닥 러프니스 미세 변화
 3) Cycles+OptiX, 256~512 samples, OpenImageDenoise(Albedo+Normal), AgX, 약한 DOF, 창가 역광 + 3000K 간접광
런처(일반 python):
  python scripts/mbuild_apt_bedroom_real_v2.py still   [--samples 384] [--light afternoon] [--telegram]
  python scripts/mbuild_apt_bedroom_real_v2.py gif     [--samples 96]  (낮/노을/밤 3컷 가벼운 GIF)
  python scripts/mbuild_apt_bedroom_real_v2.py all     (hero + v1 vs v2 + gif)
산출: D:\\shorts_preview\\apt_bedroom_v2\\ {bedroom_v2_hero.png, bedroom_v1_vs_v2.jpg, bedroom_v2_light.gif}
블렌더는 -b 서브프로세스라 한 장 끝날 때마다 종료 → VRAM 반환.
"""
import json
import math
import os
import sys
import time

try:
    import bpy
    import bmesh
    from mathutils import Vector
    INSIDE = True
except ImportError:
    INSIDE = False

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mbuild_studio_rooms_v1 as R  # noqa: E402

OUT = r"D:\shorts_preview\apt_bedroom_v2"
# 카메라: 침대 발치 좌측 3/4 뷰(창가 역광이 이불 주름을 쓸어 줌). v1 비교도 같은 카메라.
CAM = dict(pos=(-1.95, -1.25, 1.3), tgt=(0.45, 1.75, 0.5), lens=28, fstop=3.2)
LIGHT_LABEL = {"morning": "낮", "afternoon": "노을", "evening": "밤"}


# ───────────────────────── 블렌더 내부: 패브릭·주름 메쉬 ─────────────────────────
def _noise_field(X, Y, seed, scale, octaves=2):
    """천 주름: 대각 방향의 긴 파동(파장 1/scale m) + 골은 날카롭고 능선은 부드러운 비대칭 + 국소 envelope. 반환 약 -1..1."""
    import numpy as np
    rng = np.random.default_rng(seed); out = np.zeros_like(X)
    for o in range(octaves):
        f = scale * (1.7 ** o); amp = 0.5 ** o
        for _ in range(3):
            a = rng.uniform(-0.6, 0.6) + (math.pi / 2 if rng.random() < 0.5 else 0.0) + 0.5
            ph = rng.uniform(0, 6.28); warp = 0.6 * np.sin(Y * 3.1 + X * 2.3 + rng.uniform(0, 6))
            s_ = np.sin((X * math.cos(a) + Y * math.sin(a)) * f * 6.283 + ph + warp)
            env = 0.5 + 0.5 * np.sin(X * 2.7 * math.cos(a + 1) + Y * 2.1 + rng.uniform(0, 6))
            out += amp * env * (0.6 * s_ - 0.55 * np.abs(s_) + 0.2)
    return out / 1.6


def _mesh_from_grid(name, P, mat, smooth=True):
    """P: (nu, nv, 3) 격자 → 오브젝트."""
    nu, nv, _ = P.shape
    verts = [tuple(p) for p in P.reshape(-1, 3)]
    faces = [(i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1) for i in range(nu - 1) for j in range(nv - 1)]
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    if smooth:
        for p in me.polygons: p.use_smooth = True
    return o


def drape_cover(k, name, mat, cx, hx, y_foot, y_end, ztop, r, hang, seed, wr=0.012, fold_y=None, fold_h=0.0, step=0.012):
    """매트리스 위를 덮는 이불: 발치/양옆 모서리에서 반경 r 로 휘어 hang 만큼 처짐 + 주름.
    hx: 매트리스 반폭, y_foot: 발치 가장자리 y, y_end: 머리쪽 끝 y."""
    import numpy as np
    arc = math.pi * r / 2
    E = arc + hang
    us = np.arange(-(hx + E), hx + E + 1e-9, step)                    # 좌우 호 좌표
    vs = np.arange(y_foot - E, y_end + 1e-9, step)                    # 앞뒤 호 좌표(발치쪽으로 처짐)
    U, V = np.meshgrid(us, vs, indexing="ij")

    # 사각형(매트리스 윗면) 바깥 반경 거리 e 로 휘어 내려감 → 모서리에서 처짐이 겹치지 않는다
    cxp = np.clip(U, -hx, hx); cyp = np.maximum(V, y_foot)
    exr = U - cxp; eyr = V - cyp
    e = np.minimum(np.hypot(exr, eyr), E)
    a_ = np.minimum(e, arc); extra = np.maximum(e - arc, 0.0)
    h = r * np.sin(a_ / r) + extra * 0.06
    drop = r * (1 - np.cos(a_ / r)) + extra
    with np.errstate(invalid="ignore", divide="ignore"):
        dx_ = np.where(e > 0, exr / np.maximum(np.hypot(exr, eyr), 1e-9), 0.0); dy_ = np.where(e > 0, eyr / np.maximum(np.hypot(exr, eyr), 1e-9), 0.0)
    X = cxp + dx_ * h; Y = cyp + dy_ * h; Z = ztop - drop
    edge_w = np.clip(e / max(E, 1e-6), 0, 1)
    w = wr * (1.0 * _noise_field(U, V, seed, 1.5, 2) + 0.45 * _noise_field(U, V, seed + 1, 2.6, 1))
    w += -0.012 * np.exp(-(((U - 0.1) / 0.45) ** 2 + ((V - (y_foot + y_end) / 2) / 0.55) ** 2))
    if fold_y is not None:
        w += fold_h * np.exp(-((V - fold_y) / 0.07) ** 2) * (1 + 0.25 * _noise_field(U, V, seed + 5, 3.0, 2)) * (np.abs(U) < hx + 0.02)
    w += 0.014 * edge_w * _noise_field(U, V, seed + 7, 3.2, 2)
    top = np.clip(1 - 1.6 * edge_w, 0, 1)
    X = X + w * dx_ * edge_w; Y = Y + w * dy_ * edge_w; Z = Z + w * top + w * 0.35 * (1 - top)
    P = np.stack([cx + X, Y, Z], axis=-1)
    o = _mesh_from_grid(name, P, mat)
    md = o.modifiers.new("sub", "SUBSURF"); md.levels = 1; md.render_levels = 1
    ds = o.modifiers.new("solid", "SOLIDIFY"); ds.thickness = 0.012; ds.offset = 1
    return o


def pillow(k, name, mat, loc, a, b, c, rot=(0, 0, 0), e1=0.62, e2=0.42, seed=0, n=72):
    """슈퍼쿼드릭 베개: 모서리 각진 사각 + 가장자리 얇게 + 중앙 눌림 + 주름."""
    import numpy as np
    th = np.linspace(-math.pi, math.pi, n); ph = np.linspace(-math.pi / 2, math.pi / 2, n // 2)
    T, F = np.meshgrid(th, ph, indexing="ij")
    C = lambda w, m: np.sign(np.cos(w)) * np.abs(np.cos(w)) ** m
    S = lambda w, m: np.sign(np.sin(w)) * np.abs(np.sin(w)) ** m
    X = a * C(F, e1) * C(T, e2); Y = b * C(F, e1) * S(T, e2); Z = c * S(F, e1)
    rim = np.clip((np.abs(X / a) ** 2 + np.abs(Y / b) ** 2) ** 0.5, 0, 1)
    Z = Z * (1 - 0.55 * rim ** 4)                                         # 모서리 쪼글
    dent = np.exp(-((X / (0.55 * a)) ** 2 + (Y / (0.55 * b)) ** 2))
    Z = Z - np.sign(Z) * 0.35 * c * dent * (Z > 0)                        # 윗면 중앙 눌림
    wv = _noise_field(X, Y, seed, 3.0, 2) * 0.35 * c
    Z = Z + wv * np.sign(Z) * rim
    pin = (1 - 0.07 * rim ** 6)
    P = np.stack([X * pin, Y * pin, Z], axis=-1)
    o = _mesh_from_grid(name, P, mat)
    o.location = loc; o.rotation_euler = rot
    md = o.modifiers.new("sub", "SUBSURF"); md.levels = 1; md.render_levels = 1
    return o


def sheen(m, w=0.7, rough=0.35, tint=0.5):
    b = m.node_tree.nodes["Principled BSDF"]
    for key, val in (("Sheen Weight", w), ("Sheen Roughness", rough), ("Sheen Tint", (1, 1, 1, 1) if False else None)):
        if key in b.inputs and val is not None: b.inputs[key].default_value = val
    if "Sheen Tint" in b.inputs:
        try: b.inputs["Sheen Tint"].default_value = (0.95, 0.9, 0.82, 1)
        except Exception: pass


def vary_rough(m, scale=35.0, amt=0.3, bump=0.0):
    """러프니스(와 선택적 범프)에 저주파 노이즈를 곱해 미세한 반사 변화를 준다."""
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord"); nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 6
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    mp = nt.nodes.new("ShaderNodeMapRange"); mp.inputs["To Min"].default_value = 1 - amt; mp.inputs["To Max"].default_value = 1 + amt
    nt.links.new(nz.outputs["Fac"], mp.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = 'MULTIPLY'
    src = b.inputs["Roughness"]
    if src.links:
        fr = src.links[0].from_socket; nt.links.new(fr, mul.inputs[0])
    else:
        mul.inputs[0].default_value = src.default_value
    nt.links.new(mp.outputs["Result"], mul.inputs[1]); nt.links.new(mul.outputs["Value"], src)
    if bump:
        bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = bump; bp.inputs["Distance"].default_value = 0.002
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        if b.inputs["Normal"].links: nt.links.new(b.inputs["Normal"].links[0].from_socket, bp.inputs["Normal"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])


def room_bedroom_v2(k, LIGHT, tone, props):
    """v1 방 구조·광원은 유지, 침구는 주름 메쉬로, 가구는 베벨 강화."""
    M, cyl = k.M, k.cyl; L = k.L; mat = k.mat
    BV = lambda w: dict(bevel=w)
    # 재질 보강
    for key in ("linen", "linen2", "fleece"): sheen(M[key], 0.75, 0.4)
    duvet_m = k.pbr("duvet", "linen", 0.22, tint=(0.9, 0.87, 0.8), normal_str=1.8, sat=0.1, val=1.05); sheen(duvet_m, 0.8, 0.45)
    sheet_m = k.pbr("sheet", "linen", 0.2, tint=(0.95, 0.93, 0.88), normal_str=1.5, sat=0.08, val=1.2); sheen(sheet_m, 0.6, 0.4)
    pil_m = k.pbr("pillow", "linen", 0.18, tint=(0.96, 0.95, 0.91), normal_str=1.6, sat=0.05, val=1.2); sheen(pil_m, 0.9, 0.45)
    cush_m = k.pbr("cush", "linen", 0.18, tint=tone["accent"], normal_str=1.6, sat=0.3, val=1.3); sheen(cush_m, 0.8, 0.4)
    throw_m = k.pbr("throw", "fleece", 0.3, tint=(0.92, 0.88, 0.8), normal_str=1.8, sat=0.5, val=1.35); sheen(throw_m, 1.0, 0.5)
    for key in ("oak", "floor"): vary_rough(M[key], 28, 0.3, 0.0)
    vary_rough(M["wall"], 12, 0.12, 0.08)
    X0, X1, Y0, Y1, H = -2.6, 2.6, -2.6, 2.6, 2.6
    def b(loc, size, m, bevel=0.0, grp=None):
        o = k.box(loc, size, m, max(bevel, 0.0), grp)
        if bevel:
            for md in o.modifiers:
                if md.type == 'BEVEL': md.segments = 5; md.limit_method = 'ANGLE'
            for p_ in o.data.polygons: p_.use_smooth = True
            wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.keep_sharp = True; wn.mode = 'FACE_AREA'
        return o
    R.shell(k, X0, X1, Y0, Y1, H, (-1.0, 1.6, 0.35, 2.3), M["wall"], M["floor"], M["frame"], mullions=(0.5,))
    # 걸레받이(베벨)
    for (loc, sz) in (((0, 2.5, 0.05), (5.2, 0.02, 0.1)), ((0, -2.5, 0.05), (5.2, 0.02, 0.1)), ((2.5, 0, 0.05), (0.02, 5.2, 0.1))):
        b(loc, sz, M["white"], 0.004, grp="N" if loc[1] > 2 else ("S" if loc[1] < -2 else "E"))
    bx = 0.4
    # 침대 프레임: 베벨 크게 + 슬랫 헤드보드
    b((bx, 1.45, 0.17), (1.75, 2.1, 0.22), M["oak"], 0.022)
    hb = b((bx, 2.47, 0.85), (2.2, 0.06, 1.0), M["oak"], 0.018)
    for i in range(9): b((bx - 1.0 + i * 0.25, 2.43, 0.85), (0.03, 0.03, 0.98), M["gap"])
    b((bx, 2.4, 0.78), (1.9, 0.08, 0.7), M["linen"], 0.035)                  # 패브릭 헤드보드 패널
    b((bx, 1.45, 0.40), (1.65, 2.0, 0.22), M["white"], 0.05)                 # 매트리스
    # 시트(매트리스 위 얇은 이불 속) — 머리쪽에 살짝 보이는 아랫 시트
    b((bx, 2.0, 0.515), (1.6, 0.9, 0.012), sheet_m, 0.004)
    # 이불(드레이프 주름) + 접힌 롤
    drape_cover(k, "duvet", duvet_m, bx, 0.82, 0.45, 1.95, 0.585, 0.07, 0.28, seed=3, wr=0.05, fold_y=1.5, fold_h=0.07)
    # 발치 스로우(플리스 담요)
    drape_cover(k, "throw", throw_m, bx, 0.86, 0.45, 0.78, 0.635, 0.10, 0.30, seed=9, wr=0.024, fold_y=None)
    # 베개 2 + 쿠션
    tilt = math.radians(-22)
    pillow(k, "pil1", pil_m, (bx - 0.45, 2.12, 0.66), 0.33, 0.2, 0.085, rot=(tilt, 0, math.radians(3)), seed=1)
    pillow(k, "pil2", pil_m, (bx + 0.45, 2.1, 0.66), 0.33, 0.2, 0.085, rot=(tilt, 0, math.radians(-4)), seed=2)
    pillow(k, "pil3", pil_m, (bx - 0.38, 1.84, 0.7), 0.22, 0.2, 0.07, rot=(math.radians(-48), 0, math.radians(8)), seed=3, e2=0.5)
    pillow(k, "cush1", cush_m, (bx + 0.42, 1.8, 0.7), 0.24, 0.12, 0.065, rot=(math.radians(-50), 0, math.radians(-12)), seed=4, e2=0.45)
    # 러그(두껍게: 표면 노이즈)
    b((bx, 0.95, 0.008), (3.0, 2.4, 0.016), M["fleece"], 0.006)
    b((bx, 0.0, 0.22), (1.5, 0.42, 0.44), M["linen2"], 0.07)                  # 벤치
    for nx in (bx - 1.15, bx + 1.15):
        b((nx, 2.3, 0.23), (0.45, 0.42, 0.46), M["oak"], 0.014); b((nx, 2.08, 0.3), (0.012, 0.01, 0.3), M["gap"])
        k.lamp((nx, 2.3, 0.46), 0.11, 0.2, M["black"], M["shade"], L["lamp_w"])
    if "dresser" in props:
        b((0.8, -2.3, 0.4), (1.6, 0.45, 0.8), M["oak"], 0.016)
        for i in range(3): b((0.8, -2.07, 0.2 + i * 0.27), (1.5, 0.01, 0.01), M["gap"])
        cyl((0.8, -2.5, 1.5), 0.46, 0.015, M["oak"], rot=(math.pi / 2, 0, 0)); cyl((0.8, -2.48, 1.5), 0.42, 0.02, M["mirror"], rot=(math.pi / 2, 0, 0))
        cyl((0.4, -2.3, 0.9), 0.05, 0.2, M["pot"])
    b((2.22, 0.3, 1.15), (0.55, 2.4, 2.3), M["white"], 0.012, grp="E")
    for i in range(5):
        y = -0.9 + i * 0.6
        b((1.94, y, 1.15), (0.01, 0.012, 2.2), M["gap"], grp="E"); b((1.93, y + 0.07, 1.1), (0.012, 0.02, 0.35), M["steel"], grp="E")
    # 커튼: 세로 주름 있는 쉬어(판 + 사인 변위)
    for y in (-1.35, 1.95):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=8, size=1); c = bpy.context.object
        c.scale = (0.5, 2.3, 1); c.rotation_euler = (0, 0, 0)
        bpy.ops.object.transform_apply(scale=True)
        c.rotation_euler = (0, math.pi / 2, 0); c.rotation_euler = (math.pi / 2, 0, math.pi / 2)
        c.location = (-2.4, y, 1.3); c.data.materials.append(M["sheer"])
        for v in c.data.vertices:
            v.co.z += 0.03 * math.sin(v.co.x * 40 + y) * (0.6 + 0.4 * math.sin(v.co.y * 3))
        for p in c.data.polygons: p.use_smooth = True
    cyl((-2.4, 0.3, 2.45), 0.012, 3.6, M["steel"], rot=(math.pi / 2, 0, 0))
    # 창가 리딩 체어
    b((-1.85, 2.0, 0.22), (0.75, 0.75, 0.44), M["linen2"], 0.09); b((-2.2, 2.0, 0.58), (0.14, 0.75, 0.55), M["linen2"], 0.07)
    pillow(k, "chairc", cush_m, (-1.85, 2.0, 0.52), 0.3, 0.3, 0.065, rot=(0, 0, math.radians(20)), seed=6, e2=0.5)
    if "plant" in props: k.plant(-2.2, -2.1, 1.3)
    b((bx, 2.35, 2.4), (2.6, 0.04, 0.02), M["led"])
    k.light('AREA', (bx, 2.25, 2.38), L["led_e"], LED_COL, size=2.6, size_y=0.3, rot=(math.pi / 2, 0, 0))
    b((bx, -0.4, 0.015), (2.6, 0.02, 0.012), M["led"])
    R.sun_and_world(k, "bed", (0, 0, 2.45), (3.4, 2.4), 90)
    return dict(views=[], path=None)


LED_COL = R.LED


def render_one(cfg, version, out_path, samples, light, res):
    sc_t0 = time.time()
    L = dict(R.LIGHTMODES[light]); L["lamp_w"] = {"morning": 6, "afternoon": 15, "evening": 90}[light]
    tone = R.TONES[cfg["bedroom"].get("tone", "natural")]; props = cfg["bedroom"].get("props", ["dresser", "plant"])
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    k = R.make_kit(cfg["assets"], sc, L); R.common_mats(k, tone)
    (room_bedroom_v2 if version == "v2" else R.room_bedroom)(k, light, tone, props)
    for o in k.groups.get("S", []): o.hide_render = True
    for n_ in filter(None, os.environ.get("BED_HIDE", "").split(",")):
        if n_ in bpy.data.objects: bpy.data.objects[n_].hide_render = True
    sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.samples = samples; cy.use_denoising = True; cy.max_bounces = 12
    cy.device = 'CPU'
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
            if gp:
                for x in pr.devices: x.use = (x.type == t)
                cy.device = 'GPU'; print("GPU", t); break
    except Exception as e:
        print("gpu err", e)
    cy.denoiser = 'OPENIMAGEDENOISE'
    try: cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'; cy.denoising_prefilter = 'ACCURATE'
    except Exception as e: print("denoise passes", e)
    try: cy.denoising_use_gpu = True
    except Exception: pass
    cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.01
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'; sc.view_settings.exposure = L["exposure"]
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
    pos, tgt = Vector(CAM["pos"]), Vector(CAM["tgt"])
    cam.lens = CAM["lens"]; co.location = pos; co.rotation_euler = (tgt - pos).to_track_quat('-Z', 'Y').to_euler()
    cam.dof.use_dof = True; cam.dof.focus_distance = (Vector((0.4, 1.3, 0.62)) - pos).length; cam.dof.aperture_fstop = CAM["fstop"]
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_depth = '8'
    sc.render.filepath = out_path; bpy.ops.render.render(write_still=True)
    print(f"RENDERED {version} {light} {samples}spp {res} {time.time() - sc_t0:.1f}s")


# ───────────────────────── 런처 ─────────────────────────
def launcher(argv):
    import shutil
    import subprocess
    mode = argv[0]
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 384
    light = argv[argv.index("--light") + 1] if "--light" in argv else "afternoon"
    tele = "--telegram" in argv
    R.K.ASSETS = R.ASSETS
    cfg = json.load(open(os.path.join(HERE, "configs", "studio_rooms_v1.json"), encoding="utf-8"))
    cfg["assets"] = R.K.fetch_assets()
    if mode == "assets": return 0
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, "_tmp"); os.makedirs(tmp, exist_ok=True)
    run_cfg = os.path.join(tmp, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
    log = []

    def run(version, name, s, lt, res):
        p = os.path.join(tmp, name); t = time.time()
        r = subprocess.run([R.BLENDER, "-b", "-P", os.path.abspath(__file__), "--", run_cfg, version, p, str(s), lt, f"{res[0]}x{res[1]}"], capture_output=True, text=True)
        tail = (r.stdout[-300:] + r.stderr[-500:]).strip(); print(tail)
        ok = r.returncode == 0 and os.path.exists(p)
        log.append(f"{name}: {s}spp {res[0]}x{res[1]} {time.time() - t:.0f}s {'OK' if ok else 'FAIL'}")
        return p if ok else None

    outs = []
    from PIL import Image, ImageDraw, ImageFont
    try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 44)
    except Exception: ft = ImageFont.load_default()
    if mode in ("still", "all", "hero"):
        v2 = run("v2", "v2_hero.png", samples, light, (1920, 1080))
        if v2:
            dst = os.path.join(OUT, "bedroom_v2_hero.png"); shutil.copy(v2, dst); outs.append(dst)
        if mode != "hero":
            v1 = run("v1", "v1_hero.png", 96, light, (1920, 1080))
            if v1 and v2:
                W, Hh = 1920, 1080; im = Image.new("RGB", (W * 2, Hh), (15, 15, 15))
                im.paste(Image.open(v1).convert("RGB"), (0, 0)); im.paste(Image.open(v2).convert("RGB"), (W, 0)); dr = ImageDraw.Draw(im)
                for x, t in ((24, "BEFORE  v1 (박스 침구 · 96spp)"), (W + 24, f"AFTER  v2 (주름 메쉬·Sheen·Bevel · {samples}spp · OIDN)")):
                    dr.text((x, 22), t, font=ft, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
                dst = os.path.join(OUT, "bedroom_v1_vs_v2.jpg"); im.save(dst, quality=92); outs.append(dst)
    if mode in ("gif", "all"):
        frames = []
        for lt in ("morning", "afternoon", "evening"):
            p = run("v2", f"gif_{lt}.png", max(64, min(samples, 128)), lt, (960, 540))
            if p:
                im = Image.open(p).convert("RGB"); ImageDraw.Draw(im).text((18, 12), LIGHT_LABEL[lt], font=ft, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
                frames.append(im.quantize(colors=160, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG))
        if len(frames) == 3:
            dst = os.path.join(OUT, "bedroom_v2_light.gif")
            frames[0].save(dst, save_all=True, append_images=frames[1:], duration=1100, loop=0, optimize=True); outs.append(dst)
    shutil.rmtree(tmp, ignore_errors=True)
    print("OUT", outs); print("\n".join(log))
    json.dump({"outs": outs, "log": log}, open(os.path.join(OUT, "_last_run.json"), "w", encoding="utf-8"), ensure_ascii=False)
    if tele and outs:
        sys.path.insert(0, os.path.join(HERE, "..", "tools")); import telegram_notify as tn
        tn.send_text("침실 v2 스틸 완료: " + ", ".join(os.path.basename(p) for p in outs) + " → " + OUT)
    return 0 if outs else 1


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        w, h = a[5].split("x")
        render_one(json.load(open(a[0], encoding="utf-8")), a[1], a[2], int(a[3]), a[4], (int(w), int(h)))
    else:
        sys.exit(launcher(sys.argv[1:] or ["all"]))
