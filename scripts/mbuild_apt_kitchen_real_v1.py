"""최신 신축 아파트 주방 3D 실사 1호기 (Cycles PBR, 절차적·외부 에셋 0).

런처(일반 python):
  python scripts/mbuild_apt_kitchen_real_v1.py all [--samples 96] [--telegram]
  python scripts/mbuild_apt_kitchen_real_v1.py sheet|video --config scripts/configs/apt_kitchen_white_warm.json
블렌더 내부(자동 호출): blender -b -P 이파일 -- cfg.json MODE OUT SAMPLES
JSON 스위치: {"tone": white_warm|wood_natural|modern_gray, "props": [flowers,dishes,mug,board]}
"""
import math
import os
import random
import sys

try:
    import bpy
    from mathutils import Vector
    INSIDE = True
except ImportError:
    INSIDE = False

BLENDER = r"D:\tools\3d-studio\blender-5.2.6-windows-x64\blender.exe"
OUTROOT = r"D:\shorts_preview\mbuild_apt_kitchen_v1"
HERE = os.path.dirname(os.path.abspath(__file__))

# 색온도·톤 프리셋 (전부 선형 RGB 근사)
TONES = {
    "white_warm": dict(wall=(0.86, 0.83, 0.78), lower=(0.9, 0.9, 0.88), upper=(0.93, 0.93, 0.92),
                       island=(0.9, 0.9, 0.88), floor=[(0.62, 0.5, 0.38), (0.66, 0.54, 0.41)], floor_r=0.35,
                       top=(0.72, 0.72, 0.71), sun=(1.0, 0.82, 0.62), sun_e=9.0, led=(1.0, 0.72, 0.42)),
    "wood_natural": dict(wall=(0.84, 0.8, 0.72), lower=(0.42, 0.26, 0.13), upper=(0.88, 0.86, 0.8),
                         island=(0.46, 0.29, 0.15), floor=[(0.5, 0.36, 0.22), (0.46, 0.32, 0.19)], floor_r=0.4,
                         top=(0.7, 0.69, 0.66), sun=(1.0, 0.86, 0.68), sun_e=8.0, led=(1.0, 0.78, 0.5)),
    "modern_gray": dict(wall=(0.62, 0.62, 0.63), lower=(0.28, 0.29, 0.3), upper=(0.5, 0.51, 0.52),
                        island=(0.22, 0.23, 0.24), floor=[(0.36, 0.36, 0.37), (0.33, 0.33, 0.34)], floor_r=0.5,
                        top=(0.78, 0.78, 0.78), sun=(0.92, 0.95, 1.0), sun_e=8.0, led=(0.85, 0.92, 1.0)),
}


def build(cfg, MODE, OUT, SAMPLES):
    import json
    tone = TONES[cfg.get("tone", "white_warm")]; props = cfg.get("props", [])
    os.makedirs(OUT, exist_ok=True); random.seed(11)
    bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene

    def mat(name, col, rough=0.5, metal=0.0, emit=None, st=0.0, coat=0.0):
        m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
        if coat: b.inputs["Coat Weight"].default_value = coat
        if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = st
        return m

    def box(loc, size, m, bevel=0.0, hide=False):
        bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = size
        bpy.ops.object.transform_apply(scale=True); o.data.materials.append(m)
        if bevel:
            md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
        o.hide_render = hide
        return o

    def cyl(loc, r, d, m, rot=(0, 0, 0), v=32):
        bpy.ops.mesh.primitive_cylinder_add(vertices=v, radius=r, depth=d, location=loc, rotation=rot); o = bpy.context.object
        o.data.materials.append(m); [setattr(p, "use_smooth", True) for p in o.data.polygons]; return o

    def sph(loc, scale, m):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=1, location=loc); o = bpy.context.object
        o.scale = scale; o.data.materials.append(m); [setattr(p, "use_smooth", True) for p in o.data.polygons]; return o

    RX0, RX1, RY0, RY1, H = -3.0, 3.0, -2.4, 3.0, 2.6
    wall = mat("wall", tone["wall"], 0.85); steel = mat("steel", (0.6, 0.62, 0.64), 0.22, 1.0)
    # 세라믹 상판: 연한 대리석 결 노이즈
    tm = bpy.data.materials.new("ceramic"); tm.use_nodes = True; nt = tm.node_tree; tb = nt.nodes["Principled BSDF"]
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 3.5; nz.inputs["Detail"].default_value = 12; nz.inputs["Distortion"].default_value = 1.5
    cr = nt.nodes.new("ShaderNodeValToRGB"); cr.color_ramp.elements[0].color = (*tone["top"], 1)
    d2 = tuple(c * 0.82 for c in tone["top"]); cr.color_ramp.elements[1].color = (*d2, 1); cr.color_ramp.elements[0].position = 0.42; cr.color_ramp.elements[1].position = 0.6
    nt.links.new(nz.outputs["Fac"], cr.inputs["Fac"]); nt.links.new(cr.outputs["Color"], tb.inputs["Base Color"])
    tb.inputs["Roughness"].default_value = 0.18; tb.inputs["Coat Weight"].default_value = 0.3
    low = mat("lower", tone["lower"], 0.38, coat=0.15); upp = mat("upper", tone["upper"], 0.32, coat=0.15); isl = mat("island", tone["island"], 0.38, coat=0.15)
    # 바닥(우드 마루)
    for i in range(30):
        c = random.choice(tone["floor"]); k = random.uniform(0.92, 1.08)
        box((RX0 + i * 0.2 + 0.1, 0.3, -0.025), (0.196, 5.6, 0.05), mat("fl", tuple(x * k for x in c), tone["floor_r"], coat=0.1))
    # 벽·천장 (왼쪽 벽에 창 구멍)
    WY0, WY1, WZ0, WZ1 = 0.5, 2.1, 1.0, 2.3
    box((0, RY1, H / 2), (6.2, 0.2, H), wall); box((RX1, 0.3, H / 2), (0.2, 5.6, H), wall)
    box((RX0, (RY0 + WY0) / 2, H / 2), (0.2, WY0 - RY0, H), wall); box((RX0, (WY1 + RY1) / 2, H / 2), (0.2, RY1 - WY1, H), wall)
    box((RX0, (WY0 + WY1) / 2, WZ0 / 2), (0.2, WY1 - WY0, WZ0), wall); box((RX0, (WY0 + WY1) / 2, (WZ1 + H) / 2), (0.2, WY1 - WY0, H - WZ1), wall)
    ceil = box((0, 0.3, H), (6.2, 5.6, 0.1), wall)
    box((0, RY0, H / 2), (6.2, 0.2, H), wall, hide=True)
    wf = mat("wframe", (0.93, 0.93, 0.92), 0.4)
    for y in (WY0, WY1): box((RX0 + 0.03, y, (WZ0 + WZ1) / 2), (0.16, 0.06, WZ1 - WZ0 + 0.06), wf)
    for z in (WZ0, WZ1): box((RX0 + 0.03, (WY0 + WY1) / 2, z), (0.16, WY1 - WY0 + 0.06, 0.06), wf)
    box((RX0 + 0.03, (WY0 + WY1) / 2, (WZ0 + WZ1) / 2), (0.12, 0.04, WZ1 - WZ0), wf)
    box((RX0 - 0.8, (WY0 + WY1) / 2, 1.7), (0.02, 3.2, 2.6), mat("sky", (1, 1, 1), 1, emit=(0.85, 0.93, 1.0), st=3.0))
    # 하부장 + 상판 (냉장고 x 2.1~2.9 제외)
    CT = 0.88; LX0, LX1 = -2.9, 2.05
    box(((LX0 + LX1) / 2, 2.7, (CT - 0.07) / 2 + 0.07), (LX1 - LX0, 0.6, CT - 0.07), low, 0.004)
    box(((LX0 + LX1) / 2, 2.7, 0.035), (LX1 - LX0, 0.55, 0.07), mat("kick", (0.12, 0.12, 0.12), 0.7))
    SX0, SX1 = -0.55, 0.35
    box(((LX0 + SX0) / 2, 2.68, CT + 0.02), (SX0 - LX0, 0.66, 0.04), tm, 0.003)
    box(((SX1 + LX1) / 2, 2.68, CT + 0.02), (LX1 - SX1, 0.66, 0.04), tm, 0.003)
    box(((SX0 + SX1) / 2, 2.42, CT + 0.02), (SX1 - SX0, 0.16, 0.04), tm, 0.003); box(((SX0 + SX1) / 2, 2.96, CT + 0.02), (SX1 - SX0, 0.12, 0.04), tm, 0.003)
    box(((SX0 + SX1) / 2, 2.68, CT - 0.12), (SX1 - SX0, 0.5, 0.02), steel)
    cyl((0.0, 2.88, CT + 0.17), 0.012, 0.3, steel); cyl((0.0, 2.78, CT + 0.32), 0.012, 0.2, steel, rot=(math.pi / 2, 0, 0))
    # 하부장 문 틈 + 손잡이(바 형태)
    for i in range(8):
        x = LX0 + (i + 0.5) * (LX1 - LX0) / 8
        box((x, 2.395, 0.5), (0.007, 0.01, 0.78), mat("gap", (0.05, 0.05, 0.05), 0.9))
        box((x + 0.1, 2.385, 0.76), (0.012, 0.012, 0.16), steel)
    # 백스플래시 + 상부장
    box((0.0, 2.985, 1.18), (5.8, 0.02, 0.62), mat("tile", tuple(min(1, c * 1.05) for c in tone["upper"]), 0.15, coat=0.4))
    UX0, UX1 = -2.9, 2.05
    box(((UX0 + UX1) / 2, 2.82, 1.92), (UX1 - UX0, 0.35, 0.8), upp, 0.004)
    for i in range(8):
        x = UX0 + (i + 0.5) * (UX1 - UX0) / 8
        box((x, 2.64, 1.92), (0.007, 0.01, 0.78), mat("gap", (0.05, 0.05, 0.05), 0.9)); box((x + 0.1, 2.635, 1.6), (0.012, 0.012, 0.12), steel)
    # 하부 간접등(LED 스트립 + 영역광)
    led = mat("led", (1, 1, 1), 1, emit=tone["led"], st=12.0)
    box(((UX0 + UX1) / 2, 2.68, 1.5), (UX1 - UX0 - 0.1, 0.02, 0.015), led)
    ar = bpy.data.objects.new("ledlight", bpy.data.lights.new("ledlight", 'AREA')); sc.collection.objects.link(ar)
    ar.data.shape = 'RECTANGLE'; ar.data.size = UX1 - UX0; ar.data.size_y = 0.25; ar.data.energy = 90; ar.data.color = tone["led"]
    ar.location = ((UX0 + UX1) / 2, 2.65, 1.46); ar.rotation_euler = (0, 0, 0)
    # 냉장고
    box((2.5, 2.65, 1.0), (0.8, 0.7, 2.0), mat("fridge", (0.7, 0.71, 0.72), 0.3, 0.9), 0.01)
    box((2.5, 2.295, 1.0), (0.01, 0.01, 2.0), mat("gap", (0.05, 0.05, 0.05), 0.9))
    # 아일랜드
    IX0, IX1, IY0, IY1 = -1.3, 1.4, 0.55, 1.35
    box(((IX0 + IX1) / 2, (IY0 + IY1) / 2 - 0.05, 0.43), (IX1 - IX0 - 0.1, IY1 - IY0 - 0.1, 0.86), isl, 0.005)
    box(((IX0 + IX1) / 2, (IY0 + IY1) / 2, CT + 0.02), (IX1 - IX0 + 0.05, IY1 - IY0 + 0.05, 0.04), tm, 0.004)
    for i in range(5):
        box((IX0 + 0.1 + (i + 0.5) * (IX1 - IX0 - 0.2) / 5, IY0 + 0.045, 0.45), (0.007, 0.01, 0.8), mat("gap", (0.05, 0.05, 0.05), 0.9))
    box(((IX0 + IX1) / 2, IY0 + 0.02, 0.06), (IX1 - IX0 - 0.2, 0.01, 0.015), led)   # 아일랜드 발밑 간접등
    pm = mat("pend", (0.1, 0.1, 0.1), 0.4, 0.8); glow = mat("glow", (1, 1, 1), 1, emit=tone["led"], st=9.0)
    for px in (-0.5, 0.6):
        cyl((px, 0.95, 2.1), 0.004, 1.0, pm); sph((px, 0.95, 1.62), (0.13, 0.13, 0.13), glow)
        cyl((px, 0.95, 1.7), 0.07, 0.1, pm)
    # 소품 프리셋
    if "flowers" in props:
        vm = mat("vase", (0.95, 0.95, 0.93), 0.1, coat=0.6); cyl((-0.7, 0.95, CT + 0.14), 0.055, 0.28, vm)
        for k in range(9):
            a = random.random() * 6.28; r = random.uniform(0.0, 0.05); hh = random.uniform(0.2, 0.34)
            cyl((-0.7 + math.cos(a) * r, 0.95 + math.sin(a) * r, CT + 0.28 + hh / 2), 0.003, hh, mat("stem", (0.15, 0.35, 0.1), 0.6), v=6)
            col = random.choice([(0.9, 0.35, 0.4), (0.95, 0.8, 0.85), (0.98, 0.9, 0.5)])
            sph((-0.7 + math.cos(a) * r * 2.5, 0.95 + math.sin(a) * r * 2.5, CT + 0.28 + hh), (0.03, 0.03, 0.022), mat("bl", col, 0.5))
    if "dishes" in props:
        pl = mat("plate", (0.96, 0.96, 0.94), 0.12, coat=0.5)
        for k in range(4): cyl((0.65, 0.95, CT + 0.04 + k * 0.014), 0.11, 0.012, pl)
        cyl((0.65, 0.95, CT + 0.04 + 4 * 0.014 + 0.02), 0.045, 0.03, pl)
    if "mug" in props:
        cyl((1.1, 0.85, CT + 0.05), 0.04, 0.09, mat("mug", (0.25, 0.4, 0.55), 0.2, coat=0.6))
    if "board" in props:
        box((-1.9, 2.6, CT + 0.055), (0.45, 0.3, 0.025), mat("board", (0.62, 0.43, 0.24), 0.45), 0.006)
        sph((-1.85, 2.6, CT + 0.095), (0.05, 0.05, 0.04), mat("lemon", (0.95, 0.8, 0.15), 0.4)); sph((-1.7, 2.58, CT + 0.092), (0.045, 0.045, 0.035), mat("lime", (0.4, 0.7, 0.15), 0.4))
    # 조명: 창 햇빛 + 월드
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
    sun.data.energy = tone["sun_e"]; sun.data.angle = math.radians(2.5); sun.data.color = tone["sun"]
    d = Vector((0.9, 0.25, -0.38)).normalized(); sun.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", 'AREA')); sc.collection.objects.link(fill)
    fill.data.shape = 'RECTANGLE'; fill.data.size = 3.0; fill.data.size_y = 1.5; fill.data.energy = 60; fill.data.color = (1.0, 0.95, 0.9)
    fill.location = (0, -1.8, 2.4); fill.rotation_euler = (Vector((0, 1.5, 0.8)) - Vector((0, -1.8, 2.4))).normalized().to_track_quat('-Z', 'Y').to_euler()
    sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; wt = sc.world.node_tree
    for n in list(wt.nodes): wt.nodes.remove(n)
    bg = wt.nodes.new("ShaderNodeBackground"); bg.inputs[0].default_value = (0.7, 0.8, 1.0, 1); bg.inputs["Strength"].default_value = 0.35
    wo = wt.nodes.new("ShaderNodeOutputWorld"); wt.links.new(bg.outputs[0], wo.inputs[0])
    # 렌더 설정 (RTX 4070 OptiX + OptiX/OIDN 디노이저)
    sc.render.engine = 'CYCLES'; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 8
    sc.cycles.device = 'CPU'
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
            if gp:
                for x in pr.devices: x.use = (x.type == t)
                sc.cycles.device = 'GPU'; print("GPU", t); break
    except Exception as e:
        print("gpu err", e)
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'; sc.view_settings.exposure = -0.3
    cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
    ceil.visible_shadow = False   # 카메라엔 보이고 월드광은 통과(실내 밝기 유지)

    def aim(pos, tgt, lens):
        cam.lens = lens; co.location = pos; co.rotation_euler = (tgt - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()

    if MODE == "sheet":
        sc.render.resolution_x, sc.render.resolution_y = 960, 540
        for name, pos, tgt, lens in (("1_wide", (-0.6, -1.9, 1.45), (0.1, 2.0, 1.0), 22), ("2_island", (1.9, -0.9, 1.4), (-0.2, 1.0, 0.95), 28),
                                     ("3_counter", (-0.9, 0.2, 1.35), (0.0, 2.7, 1.1), 30), ("4_closeup", (0.3, 0.2, 1.3), (-0.5, 0.95, 1.0), 40)):
            aim(pos, Vector(tgt), lens); sc.render.filepath = os.path.join(OUT, name + ".png"); bpy.ops.render.render(write_still=True)
    else:
        sc.render.resolution_x, sc.render.resolution_y = 720, 1280
        FPS, SEC = 24, 8; n = FPS * SEC; sc.frame_start, sc.frame_end = 1, n; sc.render.fps = FPS
        p0, p1 = Vector((-1.2, -1.9, 1.5)), Vector((0.9, -0.2, 1.3)); t0, t1 = Vector((0.1, 2.3, 1.1)), Vector((-0.1, 1.0, 1.0))
        for f in range(1, n + 1):
            u = (f - 1) / (n - 1); u = u * u * (3 - 2 * u)
            aim(p0.lerp(p1, u), t0.lerp(t1, u), 26 + 10 * u)
            co.keyframe_insert("location", frame=f); co.keyframe_insert("rotation_euler", frame=f); cam.keyframe_insert("lens", frame=f)
        sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = os.path.join(OUT, "f_")
        bpy.ops.render.render(animation=True)


def launcher(argv):
    import json, shutil, subprocess, time
    mode = argv[0]; samples = int(argv[argv.index("--samples") + 1]) if "--samples" in argv else 96
    tele = "--telegram" in argv
    cfgs = [argv[argv.index("--config") + 1]] if "--config" in argv else [
        os.path.join(HERE, "configs", "apt_kitchen_white_warm.json"), os.path.join(HERE, "configs", "apt_kitchen_wood_natural.json")]
    os.makedirs(OUTROOT, exist_ok=True); outs = []

    def run(cfg, m, out, s):
        r = subprocess.run([BLENDER, "-b", "-P", os.path.abspath(__file__), "--", cfg, m, out, str(s)], capture_output=True, text=True)
        print(r.stdout[-600:], r.stderr[-300:])
        return r.returncode == 0

    for cfg in cfgs:
        tone = json.load(open(cfg, encoding="utf-8"))["tone"]
        if mode in ("sheet", "all"):
            d = os.path.join(OUTROOT, "_tmp_sheet_" + tone)
            if run(cfg, "sheet", d, samples):
                sheet = os.path.join(OUTROOT, f"sheet_{tone}.png")
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error"] + sum([["-i", os.path.join(d, n)] for n in ("1_wide.png", "2_island.png", "3_counter.png", "4_closeup.png")], [])
                               + ["-filter_complex", "xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0", sheet])
                outs.append(sheet); shutil.rmtree(d, ignore_errors=True)
    if mode in ("video", "all"):
        cfg = cfgs[0]; tone = json.load(open(cfg, encoding="utf-8"))["tone"]; d = os.path.join(OUTROOT, "_tmp_video")
        shutil.rmtree(d, ignore_errors=True)
        if run(cfg, "video", d, max(32, samples // 2)):
            mp4 = os.path.join(OUTROOT, f"kitchen_move_{tone}_8s.mp4")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24", "-i", os.path.join(d, "f_%04d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", mp4])
            outs.append(mp4); shutil.rmtree(d, ignore_errors=True)
    print("OUT", outs)
    if tele and outs:
        sys.path.insert(0, os.path.join(HERE, "..", "tools")); import telegram_notify as tn
        for p in outs:
            if p.endswith(".mp4"): tn.send_video(p, "주방 3D 실사 1호기 8초 무빙")
        tn.send_text("주방 3D 1호기 완료: " + ", ".join(os.path.basename(p) for p in outs) + " → " + OUTROOT)
    return 0 if outs else 1


if __name__ == "__main__":
    if INSIDE:
        a = sys.argv[sys.argv.index("--") + 1:]
        import json
        build(json.load(open(a[0], encoding="utf-8")), a[1], a[2], int(a[3]))
    else:
        sys.exit(launcher(sys.argv[1:] or ["all"]))
