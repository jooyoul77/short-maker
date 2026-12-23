"""침실 3D v3 — v2 실물 검수 피드백 반영 스틸 (mp4 금지: 스틸 png/jpg 만).

사용자 검수: "나무침대 톤이 실제감 없음 / 벽·장롱 디자인 안됨 / 이불 주름이 자연스러워야".
v2 대비 변경:
 1) 목재: 노란 합판 → 채도 낮춘 다크 애쉬·월넛(CC0 2K oak PBR 를 desaturate) + Roughness 편차 + 범프 + 큰 Bevel
 2) 벽: 시멘트 → 따뜻한 그레이지 실크벽지(직조 Normal) + 우드 액자. 장롱: 프레임 분할선·문틈 AO·상부 몰딩·3000K 간접등·황동 손잡이
 3) 베개 3개: BVH 레이캐스트로 헤드보드·시트·이불에 0mm 안착(공중 부양 제거), 이불은 2겹 Displace 로 대각 잔주름
 4) 빛: 창가 측면 자연광(작은 필 + 넓은 태양각 = 부드러운 그림자) + 2700K 스탠드 점광, 벤치·러그 직조 Normal 강화, 협탁 책·머그
런처(일반 python):
  python scripts/mbuild_apt_bedroom_real_v3.py still [--samples 384] [--light afternoon] [--telegram]
산출: D:\\shorts_preview\\apt_bedroom_v3\\ {bedroom_v3_hero.png, bedroom_v2_vs_v3.jpg}
블렌더는 -b 서브프로세스라 렌더 끝나면 종료 → VRAM 반환.
"""
import json
import math
import os
import sys
import time

try:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    INSIDE = True
except ImportError:
    INSIDE = False

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mbuild_apt_bedroom_real_v2 as V2  # noqa: E402
import mbuild_studio_rooms_v1 as R  # noqa: E402

OUT = r"D:\shorts_preview\apt_bedroom_v3"
V2_HERO = r"D:\shorts_preview\apt_bedroom_v2\bedroom_v2_hero.png"
WARM_2700K = (1.0, 0.62, 0.33)


# ───────────────────────── 블렌더 내부: 안착(settle) 도구 ─────────────────────────
def _world_verts(o):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); eo = o.evaluated_get(dg); me = eo.to_mesh()
    mw = eo.matrix_world; vs = [mw @ v.co for v in me.vertices]; eo.to_mesh_clear()
    return vs


def _bvh(o):
    bpy.context.view_layer.update()
    return BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()), o.matrix_world.inverted()


def _min_hit(o, supports, d):
    """BVH 는 지지체 로컬 좌표 → 레이를 로컬로 변환해서 쏜다. 최소 거리(m) 또는 None."""
    best = None; trees = [_bvh(s_) for s_ in supports]
    for v in _world_verts(o):
        for t, inv in trees:
            h = t.ray_cast(inv @ v, (inv.to_3x3() @ d).normalized(), 3.0)
            if h[0] is not None and (best is None or h[3] < best): best = h[3]
    return best


def settle(o, supports, direction, label=""):
    """o 의 모든 정점에서 direction 으로 레이를 쏴 지지체와의 최소 거리만큼 이동 → 접촉 간격 0."""
    d = Vector(direction).normalized(); best = _min_hit(o, supports, d)
    if best is None:
        print("SETTLE miss", o.name, label); return 0.0
    o.location += d * best; bpy.context.view_layer.update()
    print(f"SETTLE {o.name} {label} moved {best * 1000:.1f}mm"); return best


def gap_mm(o, supports, direction):
    best = _min_hit(o, supports, Vector(direction).normalized())
    return None if best is None else best * 1000


def add_wrinkle_displace(o, scale_a=0.16, str_a=0.007, scale_b=0.07, str_b=0.0035, rot=0.75):
    """이불 대각 잔주름: 늘어난 좌표계(빈 오브젝트 회전·비균일 스케일)의 클라우드 텍스처 2겹 Displace."""
    for i, (sc_, st_, ang, el) in enumerate(((scale_a, str_a, rot, 2.6), (scale_b, str_b, rot + 0.5, 3.4))):
        e = bpy.data.objects.new(f"wr_axis{i}_{o.name}", None); bpy.context.scene.collection.objects.link(e)
        e.rotation_euler = (0, 0, ang); e.scale = (el, 1.0, 1.0)
        tx = bpy.data.textures.new(f"wr{i}_{o.name}", "CLOUDS"); tx.noise_scale = sc_; tx.noise_depth = 2; tx.noise_basis = 'BLENDER_ORIGINAL'
        md = o.modifiers.new(f"wr{i}", "DISPLACE"); md.texture = tx; md.texture_coords = 'OBJECT'; md.texture_coords_object = e
        md.strength = st_; md.mid_level = 0.5; md.direction = 'NORMAL'


# ───────────────────────── 블렌더 내부: 방 ─────────────────────────
def room_bedroom_v3(k, LIGHT, tone, props):
    M, cyl, L, mat = k.M, k.cyl, k.L, k.mat
    X0, X1, Y0, Y1, H = -2.6, 2.6, -2.6, 2.6, 2.6
    # ── 재질 ──
    wood = k.pbr("wood3", "oak", 0.8, tint=(0.40, 0.33, 0.28), rough_mul=1.15, sat=0.55, val=0.78); V2.vary_rough(wood, 22, 0.45, 0.05)
    wood_dk = k.pbr("wood3dk", "oak", 0.8, tint=(0.30, 0.24, 0.20), rough_mul=1.1, sat=0.5, val=0.75); V2.vary_rough(wood_dk, 26, 0.4, 0.05)
    floor3 = k.pbr("floor3", "floor", 1.2, tint=(0.80, 0.74, 0.68), rough_mul=1.0, sat=0.55, val=0.95, coat=0.05); V2.vary_rough(floor3, 20, 0.3, 0.04)
    wall3 = k.pbr("wall3", "linen", 0.16, tint=(1.0, 0.80, 0.58), rough_mul=0.9, normal_str=2.6, sat=0.8, val=1.25)
    V2.sheen(wall3, 0.35, 0.5); V2.vary_rough(wall3, 9, 0.1, 0.0)
    ward = mat("ward3", (0.36, 0.31, 0.26), 0.55); V2.vary_rough(ward, 40, 0.15, 0.03)
    brass = mat("brass3", (0.80, 0.58, 0.27), 0.26, metal=1.0)
    gapm = mat("gap3", (0.025, 0.022, 0.02), 0.95)
    for key in ("linen", "linen2", "fleece"): V2.sheen(M[key], 0.75, 0.4)
    duvet_m = k.pbr("duvet", "linen", 0.2, tint=(0.92, 0.89, 0.83), normal_str=2.2, sat=0.1, val=1.0); V2.sheen(duvet_m, 0.85, 0.45)
    sheet_m = k.pbr("sheet", "linen", 0.2, tint=(0.95, 0.93, 0.88), normal_str=1.8, sat=0.08, val=1.15); V2.sheen(sheet_m, 0.6, 0.4)
    pil_m = k.pbr("pillow", "linen", 0.16, tint=(0.95, 0.94, 0.9), normal_str=2.0, sat=0.05, val=1.15); V2.sheen(pil_m, 0.9, 0.45)
    cush_m = k.pbr("cush", "linen", 0.16, tint=(0.62, 0.5, 0.4), normal_str=2.0, sat=0.5, val=1.05); V2.sheen(cush_m, 0.8, 0.4)
    throw_m = k.pbr("throw", "fleece", 0.3, tint=(0.62, 0.57, 0.5), normal_str=2.2, sat=0.5, val=1.1); V2.sheen(throw_m, 1.0, 0.5)
    bench_m = k.pbr("bench3", "linen", 0.1, tint=(0.52, 0.47, 0.41), normal_str=3.0, sat=0.5, val=1.0); V2.sheen(bench_m, 0.7, 0.45)
    rug_m = k.pbr("rug3", "fleece", 0.35, tint=(0.9, 0.86, 0.8), normal_str=3.0, sat=0.3, val=2.3)
    mug_m = mat("mug3", (0.86, 0.84, 0.78), 0.18, coat=0.5)
    book1 = mat("book1", (0.22, 0.30, 0.27), 0.6); book2 = mat("book2", (0.58, 0.36, 0.25), 0.6); paper = mat("paper3", (0.9, 0.88, 0.82), 0.8)

    def b(loc, size, m, bevel=0.0, grp=None, seg=4):
        o = k.box(loc, size, m, max(bevel, 0.0), grp)
        if bevel:
            for md in o.modifiers:
                if md.type == 'BEVEL': md.segments = seg; md.limit_method = 'ANGLE'
            for p_ in o.data.polygons: p_.use_smooth = True
            wn = o.modifiers.new("wn", "WEIGHTED_NORMAL"); wn.keep_sharp = True; wn.mode = 'FACE_AREA'
        return o
    R.shell(k, X0, X1, Y0, Y1, H, (-1.0, 1.6, 0.35, 2.3), wall3, floor3, M["frame"], mullions=(0.5,))
    for (loc, sz) in (((0, 2.49, 0.055), (5.2, 0.02, 0.11)), ((0, -2.49, 0.055), (5.2, 0.02, 0.11)), ((2.49, 0, 0.055), (0.02, 5.2, 0.11))):
        b(loc, sz, M["white"], 0.004, grp="N" if loc[1] > 2 else ("S" if loc[1] < -2 else "E"))
    bx = 0.4
    # ── 침대: 월넛 프레임 + 슬랫 헤드보드 + 패브릭 패널 ──
    b((bx, 1.45, 0.17), (1.75, 2.1, 0.22), wood, 0.016, seg=5)
    b((bx, 2.47, 0.85), (2.2, 0.06, 1.0), wood_dk, 0.014, seg=5)
    for i in range(9): b((bx - 1.0 + i * 0.25, 2.43, 0.85), (0.03, 0.03, 0.98), gapm)
    hb_panel = b((bx, 2.4, 0.78), (1.9, 0.08, 0.7), M["linen"], 0.035)           # 앞면 y=2.36
    mattress = b((bx, 1.45, 0.40), (1.65, 2.0, 0.22), M["white"], 0.05)            # 윗면 z=0.51
    sheet = b((bx, 2.0, 0.515), (1.6, 0.9, 0.012), sheet_m, 0.004)                 # 윗면 z=0.521
    duvet = V2.drape_cover(k, "duvet", duvet_m, bx, 0.82, 0.45, 1.95, 0.585, 0.07, 0.28, seed=3, wr=0.055, fold_y=1.5, fold_h=0.07)
    add_wrinkle_displace(duvet)
    throw = V2.drape_cover(k, "throw", throw_m, bx, 0.91, 0.42, 0.78, 0.66, 0.12, 0.32, seed=9, wr=0.03, fold_y=None)
    add_wrinkle_displace(throw, scale_a=0.22, str_a=0.005, scale_b=0.1, str_b=0.0025, rot=-0.6)
    # ── 베개 3: 헤드보드·시트·이불에 0mm 안착 ──
    lean = math.radians(62)
    P = {}
    for nm, x, rz, sd, lean_ in (("pil1", bx - 0.56, 4, 1, 62), ("pil2", bx, -2, 2, 66), ("pil3", bx + 0.56, -5, 3, 60)):
        p = V2.pillow(k, nm, pil_m, (x, 2.0, 0.95), 0.27, 0.21, 0.105, rot=(math.radians(lean_), 0, math.radians(rz)), seed=sd); P[nm] = p
        settle(p, [hb_panel], (0, 1, 0), "→headboard"); settle(p, [mattress, sheet, duvet], (0, 0, -1), "↓bed")
    for p in P.values():
        print("GAP", p.name, "mm_to_bed", gap_mm(p, [mattress, sheet, duvet], (0, 0, -1)), "mm_to_headboard", gap_mm(p, [hb_panel], (0, 1, 0)))
    # ── 러그·벤치(직조 강화) ──
    b((bx, 0.95, 0.008), (3.0, 2.4, 0.016), rug_m, 0.006)
    b((bx, 0.0, 0.22), (1.5, 0.42, 0.44), bench_m, 0.07)
    # ── 협탁: 월넛 + 서랍선 + 황동 손잡이 + 2700K 스탠드 ──
    for idx, nx in enumerate((bx - 1.15, bx + 1.15)):
        b((nx, 2.3, 0.23), (0.5, 0.42, 0.46), wood, 0.012, seg=5)
        b((nx, 2.085, 0.35), (0.44, 0.01, 0.012), gapm); b((nx, 2.082, 0.16), (0.44, 0.01, 0.012), gapm)
        b((nx, 2.075, 0.26), (0.16, 0.014, 0.012), brass, 0.003)
        lx = nx + (-0.1 if idx == 0 else 0.0)
        cyl((lx, 2.34, 0.49), 0.045, 0.06, brass); cyl((lx, 2.34, 0.62), 0.11, 0.2, M["shade"])
        k.light('POINT', (lx, 2.34, 0.62), {"morning": 8, "afternoon": 30, "evening": 110}[LIGHT], WARM_2700K, radius=0.06)
        if idx == 0:                                                                  # 책 2권 + 머그
            b((nx + 0.12, 2.28, 0.475), (0.2, 0.26, 0.032), book1, 0.003); b((nx + 0.12, 2.28, 0.475), (0.19, 0.25, 0.026), paper)
            b((nx + 0.125, 2.27, 0.508), (0.18, 0.24, 0.026), book2, 0.003)
            cyl((nx + 0.12, 2.26, 0.556), 0.036, 0.07, mug_m, v=40)
    # ── 장롱: 프레임·문틈 AO·몰딩·간접등·황동 손잡이 ──
    b((2.25, 0.3, 1.15), (0.5, 2.4, 2.3), ward, 0.01, grp="E")                      # 몸통 (앞면 x=2.0)
    b((1.99, 0.3, 0.04), (0.04, 2.4, 0.08), gapm, grp="E")                           # 쪽방(깊은 그림자)
    for i in range(4):
        yc = -0.9 + 0.3 + 0.6 * i
        b((1.99, yc, 1.17), (0.025, 0.588, 2.2), ward, 0.004, grp="E")                # 문짝(앞면 x=1.9775)
        for (dy, dz, sy, sz) in ((0, 0.92, 0.50, 0.05), (0, -0.92, 0.50, 0.05), (-0.265, 0, 0.05, 1.8), (0.265, 0, 0.05, 1.8)):
            b((1.968, yc + dy, 1.17 + dz * 1.0), (0.02, sy, sz), ward, 0.003, grp="E")   # 프레임 분할선
        hy = yc + (0.23 if i % 2 == 0 else -0.23)
        b((1.955, hy, 1.1), (0.016, 0.016, 0.55), brass, 0.004, grp="E")              # 슬림 황동 손잡이
    for j in range(5):
        b((1.992, -0.9 + 0.6 * j, 1.17), (0.012, 0.016, 2.2), gapm, grp="E")          # 문틈
    b((1.97, 0.3, 2.285), (0.12, 2.46, 0.07), ward, 0.008, grp="E")                  # 상부 몰딩
    b((2.1, 0.3, 2.335), (0.3, 2.46, 0.04), ward, 0.004, grp="E")
    b((2.28, 0.3, 2.37), (0.06, 2.3, 0.012), M["led"], grp="E")                        # 간접등 스트립 3000K
    k.light('AREA', (2.28, 0.3, 2.385), 220, R.LED, size=0.2, size_y=2.4, rot=(math.pi, 0, 0))
    # ── 커튼·리딩 체어·화분 ──
    for y in (-1.35, 1.95):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=60, y_subdivisions=8, size=1); c = bpy.context.object
        c.scale = (0.5, 2.3, 1); bpy.ops.object.transform_apply(scale=True)
        c.rotation_euler = (math.pi / 2, 0, math.pi / 2); c.location = (-2.4, y, 1.3); c.data.materials.append(M["sheer"])
        for v in c.data.vertices: v.co.z += 0.03 * math.sin(v.co.x * 40 + y) * (0.6 + 0.4 * math.sin(v.co.y * 3))
        for p in c.data.polygons: p.use_smooth = True
    cyl((-2.4, 0.3, 2.45), 0.012, 3.6, brass, rot=(math.pi / 2, 0, 0))
    b((-1.85, 2.0, 0.22), (0.75, 0.75, 0.44), bench_m, 0.09); b((-2.2, 2.0, 0.58), (0.14, 0.75, 0.55), bench_m, 0.07)
    if "plant" in props: k.plant(-2.2, -2.1, 1.3)
    # ── 벽 우드 액자 1개 ──
    art = mat("art3", (0.8, 0.7, 0.55), 0.85); nt = art.node_tree; bs = nt.nodes["Principled BSDF"]
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 2.2; nz.inputs["Detail"].default_value = 4
    cr = nt.nodes.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].color = (0.30, 0.2, 0.13, 1); cr.color_ramp.elements[1].color = (0.62, 0.42, 0.28, 1)
    tcn = nt.nodes.new("ShaderNodeTexCoord"); nt.links.new(tcn.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"]); nt.links.new(cr.outputs["Color"], bs.inputs["Base Color"])
    fy = 2.485
    b((bx, fy, 1.72), (0.86, 0.03, 0.56), wood_dk, 0.01, seg=3); b((bx, fy - 0.004, 1.72), (0.76, 0.03, 0.46), M["white"]); b((bx, fy - 0.012, 1.72), (0.6, 0.03, 0.32), art)
    # ── 조명: 필을 줄여 창가 측광 대비, 태양각 키워 부드러운 그림자 ──
    b((bx, 2.35, 2.4), (2.6, 0.04, 0.02), M["led"])
    k.light('AREA', (bx, 2.25, 2.38), L["led_e"], V2.LED_COL, size=2.6, size_y=0.3, rot=(math.pi / 2, 0, 0))
    R.sun_and_world(k, "bed", (0, 0, 2.45), (3.4, 2.4), 28)
    for ld in bpy.data.lights:
        if ld.type == 'SUN': ld.angle = math.radians(5.5); ld.energy *= 1.35
    L["exposure"] -= 0.12
    return dict(views=[], path=None)


def render_v3(cfg, out_path, samples, light, res):
    V2.room_bedroom_v2 = room_bedroom_v3        # render_one 이 모듈 전역을 참조하므로 교체
    V2.render_one(cfg, "v2", out_path, samples, light, res)


# ───────────────────────── 런처 ─────────────────────────
def launcher(argv):
    import shutil
    import subprocess
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 384
    light = argv[argv.index("--light") + 1] if "--light" in argv else "afternoon"
    tele = "--telegram" in argv
    R.K.ASSETS = R.ASSETS
    cfg = json.load(open(os.path.join(HERE, "configs", "studio_rooms_v1.json"), encoding="utf-8"))
    cfg["assets"] = R.K.fetch_assets()
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, "_tmp"); os.makedirs(tmp, exist_ok=True)
    run_cfg = os.path.join(tmp, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
    p = os.path.join(tmp, "v3_hero.png"); t = time.time()
    r = subprocess.run([R.BLENDER, "-b", "-P", os.path.abspath(__file__), "--", run_cfg, p, str(samples), light, "1920x1080"], capture_output=True, text=True)
    print(r.stdout[-1800:] + r.stderr[-600:])
    if r.returncode != 0 or not os.path.exists(p):
        print("FAIL"); return 1
    from PIL import Image, ImageDraw, ImageFont
    try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 44)
    except Exception: ft = ImageFont.load_default()
    hero = os.path.join(OUT, "bedroom_v3_hero.png"); shutil.copy(p, hero); outs = [hero]
    if os.path.exists(V2_HERO):
        W, Hh = 1920, 1080; im = Image.new("RGB", (W * 2, Hh), (15, 15, 15))
        im.paste(Image.open(V2_HERO).convert("RGB"), (0, 0)); im.paste(Image.open(p).convert("RGB"), (W, 0)); dr = ImageDraw.Draw(im)
        for x, tx in ((24, "BEFORE  v2"), (W + 24, f"AFTER  v3 (애쉬·월넛 · 실크벽지 · 안착 베개 · 2700K · {samples}spp)")):
            dr.text((x, 22), tx, font=ft, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
        cmp_ = os.path.join(OUT, "bedroom_v2_vs_v3.jpg"); im.save(cmp_, quality=92); outs.append(cmp_)
    shutil.rmtree(tmp, ignore_errors=True)
    print("OUT", outs, f"{time.time() - t:.0f}s")
    json.dump({"outs": outs}, open(os.path.join(OUT, "_last_run.json"), "w", encoding="utf-8"), ensure_ascii=False)
    return 0


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        w, h = a[4].split("x")
        render_v3(json.load(open(a[0], encoding="utf-8")), a[1], int(a[2]), a[3], (int(w), int(h)))
    else:
        sys.exit(launcher(sys.argv[1:] or ["still"]))
