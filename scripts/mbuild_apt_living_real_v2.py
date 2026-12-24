"""거실 3D v2 — 프레임(코드) + 데코(Poly Haven CC0 실제 .glb/.gltf Import) 스틸 (mp4 금지).

주방 v5·침실 v3 와 같은 톤. 주열님 지적: "프레임 설계는 잘함, 실내 데코가 약함".
 - 프레임(bpy 코드): 웜화이트 실크벽지 · 오크 마루 · 우물천장 3000K 간접등 · 매립 다운라이트 · 얇은 걸레받이 · 통창+쉬폰+우드 블라인드
 - 데코(실제 모델): assets/cc0_models/<id>/ (tools/fetch_ph_models.py 로 Poly Haven CC0 를 받음) → 바닥 Z=0 정확 밀착
런처(일반 python):
  python scripts/mbuild_apt_living_real_v2.py still [--samples 384] [--light afternoon] [--telegram]
산출: D:\\shorts_preview\\apt_living_v2\\ {living_v2_hero.png, v1_ref_still.png, v1_vs_v2_compare.jpg, _report.json}
블렌더는 -b 서브프로세스라 렌더 끝나면 종료 → VRAM 반환. v1(studio_living_v1) 폴더는 건드리지 않는다.
"""
import json
import math
import os
import sys
import time

try:
    import bpy
    from mathutils import Vector
    INSIDE = True
except ImportError:
    INSIDE = False

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mbuild_apt_bedroom_real_v2 as V2  # noqa: E402
import mbuild_studio_rooms_v1 as R  # noqa: E402

OUT = r"D:\shorts_preview\apt_living_v2"
MODELS = os.path.join(ROOT, "assets", "cc0_models")
WARM_3000K = (1.0, 0.72, 0.45)
CAM = dict(pos=(1.85, -1.55, 1.2), tgt=(-0.2, 1.6, 0.72), lens=23, fstop=3.5)

# 모델 배치표: id → (x, y, 바닥/상판 z, yaw°, uniform scale)   [정면 = -Y 기준, yaw 는 Z 축 반시계]
PLACE = [
    ("Sofa_01", (-0.2, 2.33, 0.0, 0, 1.15)),
    ("ArmChair_01", (-1.9, 0.55, 0.0, 74, 1.0)),
    ("coffee_table_round_01", (-0.2, 1.0, 0.0, 0, 0.68)),
    ("side_table_01", (1.2, 2.38, 0.0, 0, 0.95)),
    ("potted_plant_01", (-1.85, 2.3, 0.0, 20, 1.0)),
    ("potted_plant_02", (2.72, 2.35, "TOP:sideboard", 0, 0.85)),
    ("potted_plant_04", (-0.15, 1.0, "TOP:coffee", 0, 0.9)),
    ("ceramic_vase_02", (1.2, 2.38, "TOP:side", 0, 0.7)),
    ("book_encyclopedia_set_01", (1.95, 2.45, "TOP:sideboard", 0, 0.9)),
    ("hanging_picture_frame_02", (-0.2, 2.67, 1.5, 0, 1.0)),
]


def mpath(aid):
    aid = aid.split("#")[0]
    return os.path.join(MODELS, aid, f"{aid}_2k.gltf")


# ───────────────────────── 블렌더 내부: 모델 Import·배치 ─────────────────────────
def mesh_bbox(objs):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get(); mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for o in objs:
        if o.type != 'MESH': continue
        eo = o.evaluated_get(dg); me = eo.to_mesh(); mw = eo.matrix_world
        for v in me.vertices:
            w = mw @ v.co
            for i in range(3): mn[i] = min(mn[i], w[i]); mx[i] = max(mx[i], w[i])
        eo.to_mesh_clear()
    return mn, mx


def import_model(aid, x, y, z, yaw, scale):
    """실제 gltf Import → 빈 부모로 묶어 yaw·scale → bbox 하단을 z 에 정확히 밀착, xy 는 bbox 중심."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=mpath(aid))
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        if o.type in ('CAMERA', 'LIGHT'): bpy.data.objects.remove(o, do_unlink=True)
    new = [o for o in new if o.name in bpy.data.objects]
    grp = bpy.data.objects.new(f"CC0_{aid}", None); bpy.context.scene.collection.objects.link(grp)
    for o in new:
        if o.parent is None: o.parent = grp
    grp.rotation_euler = (0, 0, math.radians(yaw)); grp.scale = (scale,) * 3
    mn, mx = mesh_bbox(new)
    grp.location = Vector((x - (mn.x + mx.x) / 2, y - (mn.y + mx.y) / 2, z - mn.z))
    mn, mx = mesh_bbox(new)
    if "frame" in aid:                                   # 액자 유리 반투과 → 그림이 검게 나오는 것 방지
        for o in new:
            for ms in getattr(o.data, "materials", []) if o.type == 'MESH' else []:
                bsd = ms.node_tree.nodes.get("Principled BSDF") if ms and ms.use_nodes else None
                if bsd and "Transmission Weight" in bsd.inputs: bsd.inputs["Transmission Weight"].default_value = 0.0
                print("FRAMEMAT", ms.name, bsd.inputs["Alpha"].default_value if bsd else None)
    nmesh = sum(1 for o in new if o.type == 'MESH')
    info = dict(id=aid, size_m=[round(mx[i] - mn[i], 3) for i in range(3)], gap_to_support_mm=round((mn.z - z) * 1000, 2),
                center=[round((mn.x + mx.x) / 2, 3), round((mn.y + mx.y) / 2, 3)], top=round(mx.z, 3), meshes=nmesh)
    print("IMPORT", json.dumps(info))
    return info


# ───────────────────────── 블렌더 내부: 프레임 ─────────────────────────
def sheer_panel(k, y_center, width, z_top=2.5, h=2.45, pleat=34, amp=0.035):
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=90, y_subdivisions=6, size=1); c = bpy.context.object
    c.scale = (width, h, 1); bpy.ops.object.transform_apply(scale=True)
    c.rotation_euler = (math.pi / 2, 0, math.pi / 2); c.location = (-2.93, y_center, z_top - h / 2); c.data.materials.append(k.M["sheer2"])
    for v in c.data.vertices: v.co.z += amp * math.sin(v.co.x * pleat / max(width, 0.1) * 3.1) * (0.75 + 0.25 * math.sin(v.co.y * 2.0 + y_center))
    for p in c.data.polygons: p.use_smooth = True
    return c


def room_living_v2(k, LIGHT, tone, props):
    M, b, cyl, mat, L = k.M, k.box, k.cyl, k.mat, k.L
    X0, X1, Y0, Y1, H = -3.2, 3.2, -2.8, 2.8, 2.6
    # ── 재질: 웜화이트 실크벽지(회색 콘크리트 아님) · 내추럴 오크 · 얇은 화이트 몰딩 ──
    silk = k.pbr("silk2", "linen", 0.16, tint=(1.0, 0.88, 0.72), rough_mul=0.85, normal_str=1.7, sat=0.3, val=1.7)
    V2.sheen(silk, 0.3, 0.5); V2.vary_rough(silk, 9, 0.1, 0.0)
    ceil_m = k.pbr("ceil2", "linen", 0.16, tint=(1.0, 0.96, 0.9), rough_mul=0.95, normal_str=0.6, sat=0.15, val=1.9)
    floor2 = k.pbr("floor2", "floor", 1.2, tint=(1.0, 0.93, 0.84), rough_mul=0.85, sat=0.6, val=1.1, coat=0.08); V2.vary_rough(floor2, 20, 0.3, 0.03)
    oak = k.pbr("oak2", "oak", 0.8, tint=(0.95, 0.85, 0.72), rough_mul=1.0, sat=0.7, val=1.0); V2.vary_rough(oak, 24, 0.35, 0.04)
    trim = mat("trim2", (0.94, 0.93, 0.9), 0.4, coat=0.15)
    rug_m = k.pbr("rug2", "fleece", 0.35, tint=(1.0, 0.95, 0.88), normal_str=3.0, sat=0.25, val=3.2)
    k.M["sheer2"] = sh = mat("sheer2", (0.97, 0.95, 0.9), 0.9); bs = sh.node_tree.nodes["Principled BSDF"]; bs.inputs["Alpha"].default_value = 0.55
    V2.sheen(sh, 0.5, 0.5)
    ceil = R.shell(k, X0, X1, Y0, Y1, H, (-2.2, 2.2, 0.05, 2.4), silk, floor2, M["frame"], mullions=(0.5,))
    ceil.data.materials.clear(); ceil.data.materials.append(ceil_m)
    # ── 걸레받이(얇게, 창 쪽 제외) ──
    for (loc, sz) in (((0, 2.69, 0.04), (6.2, 0.012, 0.08)), ((0, -2.69, 0.04), (6.2, 0.012, 0.08)), ((3.09, 0, 0.04), (0.012, 5.4, 0.08)),
                      ((-3.09, 2.45, 0.04), (0.012, 0.5, 0.08)), ((-3.09, -2.45, 0.04), (0.012, 0.5, 0.08))):
        b(loc, sz, trim, 0.002, grp="N" if loc[1] > 2.5 else ("S" if loc[1] < -2.5 and loc[0] == 0 else None))
    # ── 우물천장: 둘레 소핏(0.5m) + 3cm 슬릿 안쪽 3000K 간접등 ──
    zc, bt = 2.455, 0.15
    ring = [((0, 2.45, zc), (6.2, 0.5, bt)), ((0, -2.45, zc), (6.2, 0.5, bt)), ((2.85, 0, zc), (0.5, 4.4, bt)), ((-2.85, 0, zc), (0.5, 4.4, bt))]
    for loc, sz in ring: b(loc, sz, ceil_m, 0.004)
    zs = 2.536
    strips = (((0, 2.18, zs), (5.3, 0.02, 0.014), (5.2, 0.2)), ((0, -2.18, zs), (5.3, 0.02, 0.014), (5.2, 0.2)),
              ((2.58, 0, zs), (0.02, 4.4, 0.014), (0.2, 4.3)), ((-2.58, 0, zs), (0.02, 4.4, 0.014), (0.2, 4.3)))
    for loc, sz, ar in strips:
        b(loc, sz, M["led"])
        k.light('AREA', (loc[0], loc[1], 2.5), L["led_e"] * 1.7, WARM_3000K, size=ar[0], size_y=ar[1], rot=(math.pi, 0, 0))
    # ── 매립 다운라이트 ──
    dl = mat("dl2", (1, 1, 1), 1, emit=WARM_3000K, st=L["led_st"] * 2.5)
    for (x, y) in ((-1.8, 2.43), (0, 2.43), (1.8, 2.43), (-1.8, -2.43), (0, -2.43), (1.8, -2.43), (2.83, 0.9), (2.83, -0.9)):
        cyl((x, y, 2.378), 0.05, 0.006, dl, v=24)
        sp = k.light('SPOT', (x, y, 2.37), L["led_e"] * 0.9, WARM_3000K).data; sp.spot_size = math.radians(95); sp.spot_blend = 0.8; sp.shadow_soft_size = 0.04
    # ── 통창: 쉬폰 커튼(양쪽 모음) + 우드 블라인드(상단 1/4 내림) ──
    for yc, w in ((-2.2, 1.0), (-1.45, 0.9), (2.2, 1.0), (1.45, 0.9)): sheer_panel(k, yc, w)
    cyl((-2.93, 0.0, 2.52), 0.012, 5.4, mat("rod2", (0.9, 0.9, 0.88), 0.35, metal=1.0), rot=(math.pi / 2, 0, 0))
    b((-3.02, 0, 2.4), (0.05, 4.4, 0.05), oak, 0.003)                                  # 블라인드 헤드레일
    for i in range(12): b((-3.02, 0, 2.36 - i * 0.045), (0.05, 4.3, 0.006), oak)        # 슬랫 (상단 0.5m 내림)
    # ── 바닥 러그(직조 PBR) ──
    b((-0.2, 1.0, 0.007), (3.0, 2.2, 0.014), rug_m, 0.005)
    # ── 사이드보드(북벽 우측, 상판 z=0.72) ──
    sb = b((2.2, 2.5, 0.36), (1.8, 0.4, 0.72), oak, 0.006, grp="N"); sb.name = "sideboard"
    for i in range(3): b((1.6 + i * 0.6, 2.295, 0.34), (0.012, 0.008, 0.6), mat(f"gp{i}", (0.1, 0.09, 0.08), 0.9))
    # ── 플로어 스탠드(프레임급 조명: 3000K 갓) ──
    cyl((-1.1, 2.1, 0.7), 0.011, 1.4, M["black"]); cyl((-1.1, 2.1, 0.012), 0.14, 0.025, M["black"])
    cyl((-1.1, 2.1, 1.5), 0.17, 0.26, M["shade"]); k.light('POINT', (-1.1, 2.1, 1.5), L["lamp_w"] * 1.6, WARM_3000K, radius=0.1)
    k.sky.visible_shadow = False
    R.sun_and_world(k, "living", (0.2, 0.2, 2.3), (4.0, 3.0), 55)
    for ld in bpy.data.lights:
        if ld.type == 'SUN': ld.angle = math.radians(5.5); ld.energy *= 1.2
    L["exposure"] += 0.15; k.sky.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value *= 0.55
    # ── 데코: 실제 CC0 모델 ──
    infos = []; tops = {"sideboard": 0.72}
    for aid, (x, y, z, yaw, sc_) in PLACE:
        if isinstance(z, str):
            key = z.split(":")[1]
            z = tops.get(key, tops.get("side"))
        inf = import_model(aid, x, y, z, yaw, sc_); infos.append(inf)
        if aid == "side_table_01": tops["side"] = inf["top"]
        if aid == "coffee_table_round_01": tops["coffee"] = inf["top"]
    k.cc0_infos = infos
    return dict(views=[], path=None)


def render_v2(cfg, which, out_path, samples, light, res):
    t0 = time.time()
    L = dict(R.LIGHTMODES[light]); L["lamp_w"] = {"morning": 6, "afternoon": 15, "evening": 90}[light]
    rc = cfg["living"]; tone = R.TONES[rc.get("tone", "natural")]; props = rc.get("props", ["dresser", "plant"])
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    k = R.make_kit(cfg["assets"], sc, L); R.common_mats(k, tone)
    (room_living_v2 if which == "v2" else R.room_living)(k, light, tone, props)
    for o in k.groups.get("S", []): o.hide_render = True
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
    cam.dof.use_dof = True; cam.dof.focus_distance = (Vector((-0.2, 1.0, 0.4)) - pos).length; cam.dof.aperture_fstop = CAM["fstop"]
    sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_depth = '8'
    sc.render.filepath = out_path; bpy.ops.render.render(write_still=True)
    infos = getattr(k, "cc0_infos", [])
    json.dump(infos, open(out_path + ".models.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"RENDERED {which} {light} {samples}spp {res} {time.time() - t0:.1f}s")


# ───────────────────────── 런처 ─────────────────────────
def _vram():
    import subprocess
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return 0


def launcher(argv):
    import shutil
    import subprocess
    import threading
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 384
    light = argv[argv.index("--light") + 1] if "--light" in argv else "afternoon"
    only_v2 = "--only-v2" in argv
    tele = "--telegram" in argv
    R.K.ASSETS = R.ASSETS
    cfg = json.load(open(os.path.join(HERE, "configs", "studio_rooms_v1.json"), encoding="utf-8"))
    cfg["assets"] = R.K.fetch_assets()
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import fetch_ph_models as F
    for aid, _ in PLACE:
        if not os.path.exists(mpath(aid)): F.fetch(aid.split("#")[0])
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, "_tmp"); os.makedirs(tmp, exist_ok=True)
    run_cfg = os.path.join(tmp, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
    base = _vram(); peak = [base]; stop = [False]

    def poll():
        while not stop[0]:
            peak[0] = max(peak[0], _vram()); time.sleep(1.0)
    th = threading.Thread(target=poll, daemon=True); th.start()
    rep = {"vram_baseline_mib": base, "samples": samples, "light": light}

    def run(which, name, s):
        p = os.path.join(tmp, name); t = time.time()
        r = subprocess.run([R.BLENDER, "-b", "-P", os.path.abspath(__file__), "--", run_cfg, which, p, str(s), light, "1920x1080"], capture_output=True, text=True)
        print((r.stdout[-1500:] + r.stderr[-600:]).strip())
        ok = r.returncode == 0 and os.path.exists(p)
        rep[f"{which}_render_s"] = round(time.time() - t, 1)
        return p if ok else None
    p2 = run("v2", "v2_hero.png", samples)
    p1 = None if only_v2 else run("v1", "v1_ref.png", min(samples, 192))
    stop[0] = True; th.join(timeout=3)
    time.sleep(3); rep["vram_peak_mib"] = peak[0]; rep["vram_after_mib"] = _vram()
    if not p2:
        print("FAIL"); return 1
    from PIL import Image, ImageDraw, ImageFont
    try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 44)
    except Exception: ft = ImageFont.load_default()
    hero = os.path.join(OUT, "living_v2_hero.png"); shutil.copy(p2, hero); outs = [hero]
    shutil.copy(p2 + ".models.json", os.path.join(OUT, "_models_used.json"))
    rep["models"] = json.load(open(p2 + ".models.json", encoding="utf-8"))
    if p1:
        ref = os.path.join(OUT, "v1_ref_still.png"); shutil.copy(p1, ref); outs.append(ref)
        W, Hh = 1920, 1080; im = Image.new("RGB", (W * 2, Hh), (15, 15, 15))
        im.paste(Image.open(p1).convert("RGB"), (0, 0)); im.paste(Image.open(p2).convert("RGB"), (W, 0)); dr = ImageDraw.Draw(im)
        for x, tx in ((24, "BEFORE  v1 (프레임만·박스 가구)"), (W + 24, f"AFTER  v2 (CC0 실제 모델 {len(rep['models'])}종 · 3000K · {samples}spp)")):
            dr.text((x, 22), tx, font=ft, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
        cmp_ = os.path.join(OUT, "v1_vs_v2_compare.jpg"); im.save(cmp_, quality=92); outs.append(cmp_)
    shutil.rmtree(tmp, ignore_errors=True)
    json.dump(rep, open(os.path.join(OUT, "_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("OUT", outs); print(json.dumps({k_: v for k_, v in rep.items() if k_ != "models"}, ensure_ascii=False))
    if tele:
        sys.path.insert(0, os.path.join(ROOT, "tools")); import telegram_notify as tn
        tn.send_text("거실 v2 완료(CC0 모델 %d종, 렌더 %ss, VRAM 피크 %d MiB) → %s" % (len(rep["models"]), rep.get("v2_render_s"), peak[0], OUT))
    return 0


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        w, h = a[5].split("x")
        render_v2(json.load(open(a[0], encoding="utf-8")), a[1], a[2], int(a[3]), a[4], (int(w), int(h)))
    else:
        sys.exit(launcher(sys.argv[1:] or ["still"]))
