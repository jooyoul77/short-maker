"""거실 3D v4 — v3 약점(벽 톤 과밝음·명암 대비·접촉 그림자) 교정. 원본: 거실 3D v3 — 순수 Blender 3D 표준 5단계 1차 스틸 파일럿 (로컬 전용·mp4/업로드/드라이브 금지).

v2(프레임 코드 + CC0 .glb 2K PBR Import, 바닥 0mm 밀착)를 재사용하고 v3 에서 추가:
 - OpenImageDenoise: Albedo+Normal 패스, ACCURATE prefilter, 렌더 단계 디노이즈
 - Compositor: RGB Curves(명암 S커브) — 5.x API 차이 대응, 실패 시 PIL 커브 후처리로 대체(리포트에 기록)
 - PNG 무손실 2560x1440 (16bit)
런처: python scripts/mbuild_apt_living_real_v3.py still [--samples 256] [--light afternoon] [--telegram]
산출: D:\\shorts_preview\\apt_living_v3\\ {living_v4_hero.png, apt_v3_vs_v4.jpg, _report.json, _compare_memo.md}
"""
import json
import os
import sys
import time

try:
    import bpy
    INSIDE = True
except ImportError:
    INSIDE = False

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import mbuild_apt_living_real_v2 as V  # noqa: E402
import mbuild_studio_rooms_v1 as R  # noqa: E402

OUT = r"D:\shorts_preview\apt_living_v4"
V2_OUT = r"D:\shorts_preview\apt_living_v3"
RES = (2560, 1440)
CURVE = [(0.0, 0.0), (0.22, 0.17), (0.5, 0.49), (0.78, 0.83), (1.0, 1.0)]   # v4: 살짝 더 강한 S커브
WALL_DIM = 0.72      # 벽/천장 알베도 배율(v3 val 과밝음 교정)
SUN_BOOST = 2.2      # 창가 햇빛 강화(명암 대비)
AO_DIST, AO_MIX = 0.35, 0.8   # 접촉 AO   # 완만한 S커브


def setup_compositor(sc):
    """RGB Curves 노드. 반환 'compositor' | 'failed:<msg>'."""
    try:
        sc.use_nodes = True
    except Exception:
        pass
    try:
        tree = getattr(sc, "node_tree", None) or getattr(sc, "compositing_node_group", None)
        if tree is None and hasattr(bpy.data, "node_groups"):
            tree = bpy.data.node_groups.new("CompV3", "CompositorNodeTree")
            sc.compositing_node_group = tree
        tree.nodes.clear()
        rl = tree.nodes.new("CompositorNodeRLayers")
        cv = tree.nodes.new("CompositorNodeCurveRGB")
        curve = cv.mapping.curves[3]                      # 합성(C) 곡선
        pts = curve.points
        while len(pts) > 2: pts.remove(pts[1])
        for x, y in CURVE[1:-1]: pts.new(x, y)
        cv.mapping.update()
        try:
            out = tree.nodes.new("CompositorNodeComposite")
        except Exception:
            out = tree.nodes.new("NodeGroupOutput")
            tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
        tree.links.new(rl.outputs["Image"], cv.inputs["Image"] if "Image" in cv.inputs else cv.inputs["Color"])
        last, extra = cv.outputs[0], []
        try:   # 미세 할레이션(Fog Glow, 아주 약하게)
            gl = tree.nodes.new("CompositorNodeGlare")
            for nm, v in (("Type", "Fog Glow"), ("Quality", "High"), ("Threshold", 1.0), ("Strength", 0.18), ("Size", 0.55)):
                try: gl.inputs[nm].default_value = v
                except Exception as e: print("glare in", nm, e)
            tree.links.new(last, gl.inputs[0]); last = gl.outputs[0]; extra.append("glare")
        except Exception as e:
            print("glare skip", e)
        try:   # 필름 그레인(노이즈 텍스처 오버레이, 3%)
            nz = tree.nodes.new("ShaderNodeTexNoise")
            for nm, v in (("Scale", 900.0), ("Detail", 0.0), ("Roughness", 0.5)):
                if nm in nz.inputs: nz.inputs[nm].default_value = v
            mx = tree.nodes.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.blend_type = 'OVERLAY'; mx.inputs["Factor"].default_value = 0.06
            tree.links.new(last, mx.inputs["A"]); tree.links.new(nz.outputs["Fac"], mx.inputs["B"]); last = mx.outputs["Result"]; extra.append("grain")
        except Exception as e:
            print("grain skip", e); extra.append("grain:none")
        tree.links.new(last, out.inputs[0])
        return "compositor+" + "+".join(extra)
    except Exception as e:
        return f"failed:{type(e).__name__}:{e}"


def apply_v4_tweaks(sc):
    """벽 톤 하향 + 햇빛 강화 + 모든 Principled 재질에 접촉 AO(Color 곱) 삽입."""
    for o in bpy.data.objects:
        if o.type == 'LIGHT' and o.data.type == 'SUN':
            o.data.energy *= SUN_BOOST
    n_ao = 0
    for m in bpy.data.materials:
        if not m.use_nodes: continue
        nt = m.node_tree; bs = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if bs is None or bs.inputs["Alpha"].default_value < 0.99 or bs.inputs["Emission Strength"].default_value > 0.0: continue
        lk = bs.inputs["Base Color"].links
        src = lk[0].from_socket if lk else None
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.inputs["Distance"].default_value = AO_DIST; ao.samples = 8
        if src is not None: nt.links.new(src, ao.inputs["Color"])
        else: ao.inputs["Color"].default_value = bs.inputs["Base Color"].default_value
        mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = 'RGBA'; mx.inputs["Factor"].default_value = AO_MIX
        if src is not None: nt.links.new(src, mx.inputs["A"])
        else: mx.inputs["A"].default_value = bs.inputs["Base Color"].default_value
        nt.links.new(ao.outputs["Color"], mx.inputs["B"]); nt.links.new(mx.outputs["Result"], bs.inputs["Base Color"]); n_ao += 1
        if m.name in ("silk2", "ceil2"):   # 벽·천장 톤 하향
            dm = nt.nodes.new("ShaderNodeMix"); dm.data_type = 'RGBA'; dm.blend_type = 'MULTIPLY'; dm.inputs["Factor"].default_value = 1.0
            dm.inputs["B"].default_value = (WALL_DIM, WALL_DIM, WALL_DIM, 1)
            nt.links.new(mx.outputs["Result"], dm.inputs["A"]); nt.links.new(dm.outputs["Result"], bs.inputs["Base Color"])
    print("V4 AO materials", n_ao)


def render_v3(cfg, out_path, samples, light, res):
    t0 = time.time()
    L = dict(R.LIGHTMODES[light]); L["lamp_w"] = {"morning": 6, "afternoon": 15, "evening": 90}[light]
    rc = cfg["living"]; tone = R.TONES[rc.get("tone", "natural")]; props = rc.get("props", ["dresser", "plant"])
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
    k = R.make_kit(cfg["assets"], sc, L); R.common_mats(k, tone)
    V.room_living_v2(k, light, tone, props)
    for o in k.groups.get("S", []): o.hide_render = True
    apply_v4_tweaks(sc)
    sc.render.engine = 'CYCLES'; cy = sc.cycles; cy.samples = samples; cy.max_bounces = 12; cy.device = 'CPU'
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
            if gp:
                for x in pr.devices: x.use = (x.type == t)
                cy.device = 'GPU'; print("GPU", t); break
    except Exception as e:
        print("gpu err", e)
    rep = {}
    cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
    for a, v in (("denoising_input_passes", 'RGB_ALBEDO_NORMAL'), ("denoising_prefilter", 'ACCURATE'), ("denoising_use_gpu", True)):
        try: setattr(cy, a, v)
        except Exception as e: print("denoise attr", a, e)
    rep["oidn_input_passes"] = getattr(cy, "denoising_input_passes", "?"); rep["oidn_prefilter"] = getattr(cy, "denoising_prefilter", "?")
    cy.use_adaptive_sampling = True; cy.adaptive_threshold = 0.005
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'; sc.view_settings.exposure = (L["exposure"] - 0.15)
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    from mathutils import Vector
    cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
    pos, tgt = Vector(V.CAM["pos"]), Vector(V.CAM["tgt"])
    cam.lens = V.CAM["lens"]; co.location = pos; co.rotation_euler = (tgt - pos).to_track_quat('-Z', 'Y').to_euler()
    cam.dof.use_dof = True; cam.dof.focus_distance = (Vector((-0.2, 1.0, 0.4)) - pos).length; cam.dof.aperture_fstop = V.CAM["fstop"]
    rep["compositor"] = setup_compositor(sc)
    im = sc.render.image_settings; im.file_format = 'PNG'; im.color_depth = '16'; im.compression = 15
    sc.render.filepath = out_path; bpy.ops.render.render(write_still=True)
    rep["render_s"] = round(time.time() - t0, 1)
    json.dump(getattr(k, "cc0_infos", []), open(out_path + ".models.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(rep, open(out_path + ".rep.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("RENDERED v3", samples, res, rep)


def curve_pil(path):
    """compositor 실패 시 폴백: 16bit PNG → 8bit 아님, PIL 로 S커브 적용(8bit 저장)."""
    from PIL import Image
    import numpy as np
    a = np.asarray(Image.open(path).convert("RGB")).astype("float32") / 255.0
    xs, ys = zip(*CURVE)
    a = np.interp(a, xs, ys)
    Image.fromarray((a * 255 + 0.5).astype("uint8")).save(path, compress_level=9)


def launcher(argv):
    import shutil
    import subprocess
    samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 256
    light = argv[argv.index("--light") + 1] if "--light" in argv else "afternoon"
    tele = "--telegram" in argv
    R.K.ASSETS = R.ASSETS
    cfg = json.load(open(os.path.join(HERE, "configs", "studio_rooms_v1.json"), encoding="utf-8"))
    cfg["assets"] = R.K.fetch_assets()
    for aid, _ in V.PLACE:
        if not os.path.exists(V.mpath(aid)): raise SystemExit(f"CC0 모델 없음: {aid}")
    os.makedirs(OUT, exist_ok=True); tmp = os.path.join(OUT, "_tmp"); os.makedirs(tmp, exist_ok=True)
    run_cfg = os.path.join(tmp, "_run_cfg.json"); json.dump(cfg, open(run_cfg, "w", encoding="utf-8"), ensure_ascii=False)
    p = os.path.join(tmp, "v4_hero.png")
    r = subprocess.run([R.BLENDER, "-b", "-P", os.path.abspath(__file__), "--", run_cfg, p, str(samples), light, f"{RES[0]}x{RES[1]}"], capture_output=True, text=True)
    print((r.stdout[-1500:] + r.stderr[-600:]).strip())
    if r.returncode != 0 or not os.path.exists(p):
        print("FAIL"); return 1
    rep = json.load(open(p + ".rep.json", encoding="utf-8")); rep.update(samples=samples, light=light, res=f"{RES[0]}x{RES[1]}", models=json.load(open(p + ".models.json", encoding="utf-8")))
    hero = os.path.join(OUT, "living_v4_hero.png"); shutil.copy(p, hero)
    if not str(rep.get("compositor")).startswith("compositor"):
        curve_pil(hero); rep["curve_fallback"] = "PIL S-curve"
    rep["gap_max_mm"] = max(abs(m["gap_to_support_mm"]) for m in rep["models"])
    from PIL import Image, ImageDraw, ImageFont
    v2 = os.path.join(V2_OUT, "living_v3_hero.png"); outs = [hero]
    if os.path.exists(v2):
        try: ft = ImageFont.truetype(r"C:\Windows\Fonts\malgunbd.ttf", 56)
        except Exception: ft = ImageFont.load_default()
        W, H = RES; im = Image.new("RGB", (W * 2, H), (15, 15, 15))
        im.paste(Image.open(v2).convert("RGB").resize(RES), (0, 0)); im.paste(Image.open(hero).convert("RGB"), (W, 0)); dr = ImageDraw.Draw(im)
        for x, tx in ((30, "v3 (벽 밝음·평면 조명)"), (W + 30, "v4 (벽톤↓·햇빛 대비↑·접촉AO·그레인)")):
            dr.text((x, 28), tx, font=ft, fill=(255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0))
        cmp_ = os.path.join(OUT, "apt_v3_vs_v4.jpg"); im.resize((W, H // 2)).save(cmp_, quality=92); outs.append(cmp_)
    memo = (f"# living_v4 vs v3 비교 메모\n- 3D: 100% bpy 실측 방 껍데기 + CC0 .glb {len(rep['models'])}종 Import(2K PBR), 지지면 최대 간극 {rep['gap_max_mm']}mm\n"
            f"- 디노이즈: OIDN {rep['oidn_input_passes']} / prefilter {rep['oidn_prefilter']}\n- 명암 곡선: {rep.get('compositor')}{' → ' + rep['curve_fallback'] if 'curve_fallback' in rep else ''}\n"
            f"- 출력: {rep['res']} PNG 16bit(무손실) · {samples}spp · 렌더 {rep['render_s']}s\n- 비교: v2는 1920x1080 8bit, v3는 2560x1440 + 곡선 → 확대 시 디테일·명암 분리 개선 여부는 compare.jpg 로 확인\n"
            f"- 업로드/mp4/드라이브 없음(로컬 보관)\n")
    open(os.path.join(OUT, "_compare_memo.md"), "w", encoding="utf-8").write(memo)
    json.dump(rep, open(os.path.join(OUT, "_report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    shutil.rmtree(tmp, ignore_errors=True)
    print("OUT", outs); print(memo)
    if tele:
        sys.path.insert(0, os.path.join(ROOT, "tools")); import telegram_notify as tn, urllib.request
        from pathlib import Path
        tok, cid = tn._creds()
        thumb = os.path.join(OUT, "_tg.jpg"); Image.open(hero).convert("RGB").resize((1920, 1080)).save(thumb, quality=93)
        body, ct = tn._multipart({"chat_id": cid, "caption": memo[:900]}, "photo", Path(thumb))
        rq = urllib.request.Request(tn.API.format(token=tok, method="sendPhoto"), data=body, headers={"Content-Type": ct})
        print("telegram", urllib.request.urlopen(rq, timeout=60).status)
        os.remove(thumb)
    return 0


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]; w, h = a[4].split("x")
        render_v3(json.load(open(a[0], encoding="utf-8")), a[1], int(a[2]), a[3], (int(w), int(h)))
    else:
        sys.exit(launcher(sys.argv[1:] or ["still"]))
