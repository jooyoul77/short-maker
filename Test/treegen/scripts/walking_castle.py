"""오리지널 움직이는 스팀펑크 오두막 파일럿.
blender -b --python walking_castle.py -- <test|sheet|anim> [samples] [frame]
산출: D:/shorts_preview/walking_castle_pilot/
"""
import sys, math, random, importlib.util, bpy, mathutils
from pathlib import Path
R = Path(r"D:/shorts-maker/Test/treegen")
PBR = Path(r"D:/shorts-maker/assets/cc0_dark_fantasy_pbr")
CC0 = Path(r"D:/tools/3d-studio/assets_cc0")
OUT = Path(r"D:/shorts_preview/walking_castle_pilot"); OUT.mkdir(parents=True, exist_ok=True)
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
mode = args[0] if args else "test"
samples = int(args[1]) if len(args) > 1 else 48
tframe = int(args[2]) if len(args) > 2 else 60
FPS = 24; NF = 240; CYC = 48  # 10초, 보행 5주기
spec = importlib.util.spec_from_file_location("treegen", R/"_meta/plugins_blender_treegen.py")
tg = importlib.util.module_from_spec(spec); spec.loader.exec_module(tg)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF

def pbr(name, d, nrm, rough, scale=1.0, tint=(1, 1, 1, 1)):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = next(x for x in n if x.type == "BSDF_PRINCIPLED")
    tc = n.new("ShaderNodeTexCoord"); mp = n.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (scale, scale, scale)
    l.new(tc.outputs["Object"], mp.inputs[0])
    def img(p, cs):
        t = n.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(str(p))
        t.image.colorspace_settings.name = cs; t.projection = "BOX"; t.projection_blend = 0.2
        l.new(mp.outputs[0], t.inputs[0]); return t
    dt = img(d, "sRGB"); rt = img(rough, "Non-Color"); nt = img(nrm, "Non-Color")
    mx = n.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1
    mx.inputs[7].default_value = tint
    l.new(dt.outputs[0], mx.inputs[6]); l.new(mx.outputs[2], b.inputs["Base Color"])
    l.new(rt.outputs[0], b.inputs["Roughness"])
    nn = n.new("ShaderNodeNormalMap"); l.new(nt.outputs[0], nn.inputs["Color"]); l.new(nn.outputs[0], b.inputs["Normal"])
    return m
def flat(name, col, rough=.6, emit=None, metal=0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = col; b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = emit; b.inputs["Emission Strength"].default_value = 2.2
    return m

wood = pbr("wood", CC0/"wood_floor/wood_floor_diff_2k.jpg", CC0/"wood_floor/wood_floor_nor_gl_2k.jpg", CC0/"wood_floor/wood_floor_rough_2k.jpg", 0.45, (.85, .68, .55, 1))
darkwood = pbr("darkwood", CC0/"wood_floor/wood_floor_diff_2k.jpg", CC0/"wood_floor/wood_floor_nor_gl_2k.jpg", CC0/"wood_floor/wood_floor_rough_2k.jpg", 0.6, (.5, .34, .24, 1))
rust = pbr("rust", PBR/"rusted_iron/albedo_2k.jpg", PBR/"rusted_iron/normal_gl_2k.jpg", PBR/"rusted_iron/roughness_2k.jpg", 0.6, (.75, .6, .55, 1))
roofm = pbr("roof", PBR/"rusted_iron/albedo_2k.jpg", PBR/"rusted_iron/normal_gl_2k.jpg", PBR/"rusted_iron/roughness_2k.jpg", 1.1, (.55, .95, .85, 1))
for m in (rust, roofm):
    b = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED"); b.inputs["Metallic"].default_value = .55
brass = flat("brass", (.75, .5, .18, 1), .35, metal=1)
glow = flat("glow", (1, .7, .35, 1), .3, emit=(1, .62, .25, 1))
cloth1 = flat("cloth1", (.8, .15, .12, 1), .8); cloth2 = flat("cloth2", (.9, .85, .7, 1), .8); cloth3 = flat("cloth3", (.2, .4, .6, 1), .8)
for c in (cloth1, cloth2, cloth3): c.use_backface_culling = False

def shade(o):
    for p in o.data.polygons: p.use_smooth = True
def add(op, mat, **kw):
    getattr(bpy.ops.mesh, op)(**kw); o = bpy.context.object; o.data.materials.append(mat); return o
def box(name, loc, size, mat, parent=None):
    o = add("primitive_cube_add", mat, location=loc); o.name = name; o.scale = [s/2 for s in size]
    if parent: o.parent = parent
    return o
def cyl(name, loc, r, d, mat, rot=(0, 0, 0), parent=None, v=24):
    o = add("primitive_cylinder_add", mat, location=loc, radius=r, depth=d, rotation=rot, vertices=v); o.name = name; shade(o)
    if parent: o.parent = parent
    return o
def empty(name, loc, parent=None):
    e = bpy.data.objects.new(name, None); e.location = loc; sc.collection.objects.link(e)
    if parent: e.parent = parent
    return e

# ───────── 오두막 몸통 (루트 = 보행 이동체) ─────────
root = empty("castle_root", (0, 0, 0))
body = empty("body", (0, 0, 0), root)
BZ = 2.3  # 몸통 바닥 높이
box("floor", (0, 0, BZ), (3.2, 2.6, .25), rust, body)
box("walls", (0, 0, BZ+.95), (3.0, 2.4, 1.65), wood, body)
for i in range(5):  # 철제 보강 띠
    x = -1.2 + i*.6; box(f"band{i}", (x, 0, BZ+.95), (.08, 2.46, 1.7), rust, body)
# 박공 지붕(프리즘)
me = bpy.data.meshes.new("roof"); ro = bpy.data.objects.new("roof", me); sc.collection.objects.link(ro)
hw, hd, h0, h1 = 1.75, 1.45, BZ+1.75, BZ+2.75
V = [(-hw, -hd, h0), (hw, -hd, h0), (hw, hd, h0), (-hw, hd, h0), (-hw, 0, h1), (hw, 0, h1)]
F = [(0, 1, 5, 4), (3, 4, 5, 2), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]
me.from_pydata(V, [], F); me.update(); me.materials.append(roofm); ro.parent = body
# 창문/문
for sx in (-.8, .8):
    box("win", (sx, -1.22, BZ+1.05), (.55, .06, .55), glow, body)
    box("winf", (sx, -1.2, BZ+1.05), (.7, .05, .7), darkwood, body)
box("door", (0, -1.22, BZ+.7), (.6, .06, 1.0), darkwood, body)
box("win_s", (1.52, 0, BZ+1.1), (.06, .7, .55), glow, body)
box("win_s2", (-1.52, 0, BZ+1.1), (.06, .7, .55), glow, body)
# 톱니 + 파이프(스팀펑크 디테일)
cyl("gear", (1.55, -.7, BZ+.4), .35, .12, brass, rot=(0, math.radians(90), 0), parent=body, v=12)
cyl("pipe", (-1.7, .6, BZ+1.2), .1, 1.6, brass, parent=body)
# 굴뚝
cyl("chimney", (.9, .5, BZ+2.7), .22, 1.3, rust, parent=body)
cyl("chimney_top", (.9, .5, BZ+3.38), .3, .16, brass, parent=body)
# 연기 퍼프(루프 48프레임*?: 60프레임 주기 → 240/60=4)
smoke_mat = bpy.data.materials.new("smoke"); smoke_mat.use_nodes = True
sb = smoke_mat.node_tree.nodes["Principled BSDF"]; sb.inputs["Base Color"].default_value = (.62, .58, .55, 1); sb.inputs["Roughness"].default_value = 1
PUFF = 8; PER = 60
puffs = []
for i in range(PUFF):
    o = add("primitive_uv_sphere_add", smoke_mat, radius=.25, segments=16, ring_count=8, location=(0, 0, 0)); o.name = f"puff{i}"; shade(o); o.parent = body
    o.data.materials[0] = smoke_mat.copy()
    puffs.append(o)
def key_smoke():
    for i, o in enumerate(puffs):
        ph = i/PUFF
        for f in range(1, NF+2, 6):
            t = ((f-1)/PER + ph) % 1.0
            o.location = (.9 + t*1.4 + .1*math.sin(t*9+i), .5 + .1*math.sin(t*7+i), BZ+3.55 + t*3.2)
            s = .3 + t*1.3; o.scale = (s, s, s)
            o.keyframe_insert("location", frame=f); o.keyframe_insert("scale", frame=f)
            a = min(1, t*6) * (1-t)**1.5 * .45
            bs = o.data.materials[0].node_tree.nodes["Principled BSDF"]; bs.inputs["Alpha"].default_value = a
            bs.inputs["Alpha"].keyframe_insert("default_value", frame=f)
key_smoke()
# 깃발 + 빨래(Wave 모디파이어 = 자동 흔들림)
cyl("pole", (-1.45, -1.0, BZ+3.1), .04, 2.0, darkwood, parent=body)
def cloth(name, loc, size, mat, rot=(0, 0, 0), amp=.12):
    o = add("primitive_plane_add", mat, location=loc, size=1, rotation=rot); o.name = name
    o.scale = (size[0], size[1], 1); o.parent = body
    sd = o.modifiers.new("sub", "SUBSURF"); sd.subdivision_type = "SIMPLE"; sd.levels = 4; sd.render_levels = 4
    w = o.modifiers.new("wave", "WAVE"); w.use_x = True; w.use_y = False; w.width = .6; w.height = amp; w.narrowness = 3; w.speed = .12; w.start_position_object = None
    return o
cloth("flag", (-1.45+.45, -1.0, BZ+3.85), (.9, .5), cloth1, rot=(math.radians(90), 0, 0), amp=.1)
# 빨래줄 (오두막 정면 처마 아래)
cyl("rope", (0, -1.55, BZ+1.85), .015, 3.0, darkwood, rot=(0, math.radians(90), 0), parent=body, v=8)
cloth("laundry1", (-.7, -1.55, BZ+1.55), (.45, .55), cloth2, rot=(math.radians(90), 0, math.radians(90)), amp=.07)
cloth("laundry2", (.3, -1.55, BZ+1.6), (.4, .45), cloth3, rot=(math.radians(90), 0, math.radians(90)), amp=.07)
# 단순 파이프: 정면 계단 대신 짧은 발판
box("step", (0, -1.55, BZ-.1), (.9, .4, .12), darkwood, body)

# ───────── 철제 4다리 (단순 교차 보행) ─────────
LEGN = 4; LEGPOS = [(-1.25, -1.0), (1.25, -1.0), (-1.25, 1.0), (1.25, 1.0)]
PH = [0, .5, .5, 0]  # 대각선 짝 교차
legs = []
for i, (lx, ly) in enumerate(LEGPOS):
    hip = empty(f"hip{i}", (lx, ly, BZ-.05), root)
    up = cyl(f"thigh{i}", (0, 0, -.55), .12, 1.2, rust, parent=hip, v=16)
    knee = empty(f"knee{i}", (0, 0, -1.1), hip)
    low = cyl(f"shin{i}", (0, 0, -.5), .09, 1.1, rust, parent=knee, v=16)
    cyl(f"foot{i}", (0, 0, -1.05), .22, .14, brass, parent=knee, v=16)
    cyl(f"kjoint{i}", (0, 0, 0), .15, .3, brass, rot=(0, math.radians(90), 0), parent=hip.children[0] if False else knee, v=16)
    legs.append((hip, knee))
STRIDE = 8.0  # 10초 이동 거리(m)
SWING = math.radians(24)
for f in range(1, NF+2):
    t = (f-1)/CYC*2*math.pi
    for i, (hip, knee) in enumerate(legs):
        p = t + PH[i]*2*math.pi
        hip.rotation_euler = (-SWING*math.sin(p), 0, 0)
        # 앞으로 스윙할 때(cos>0) 무릎 굽혀 발을 든다
        lift = max(0, math.cos(p))
        knee.rotation_euler = (math.radians(38)*lift, 0, 0)
        hip.keyframe_insert("rotation_euler", frame=f); knee.keyframe_insert("rotation_euler", frame=f)
    # 몸통: 주기당 2번 상하 흔들림 + 좌우 롤
    body.location = (0, 0, .09*abs(math.sin(t)) )
    body.rotation_euler = (math.radians(.8)*math.sin(2*t), math.radians(1.2)*math.sin(t), 0)
    body.keyframe_insert("location", frame=f); body.keyframe_insert("rotation_euler", frame=f)
    root.location = (0, -(f-1)/NF*STRIDE, 0); root.keyframe_insert("location", frame=f)
# 보행 방향 = +Y. 선형 보간
for ob in bpy.data.objects:
    if ob.animation_data and ob.animation_data.action:
        try:
            for fc in ob.animation_data.action.fcurves:
                for kp in fc.keyframe_points: kp.interpolation = "LINEAR" if "location" in fc.data_path and ob is root else "BEZIER"
        except Exception: pass

# ───────── 배경: 풀밭·언덕·나무 ─────────
grass = bpy.data.materials.new("grass"); grass.use_nodes = True
gn, gl = grass.node_tree.nodes, grass.node_tree.links
gb = gn["Principled BSDF"]; gb.inputs["Roughness"].default_value = .95
noise = gn.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = 2.2; noise.inputs["Detail"].default_value = 8
n2 = gn.new("ShaderNodeTexNoise"); n2.inputs["Scale"].default_value = 40; n2.inputs["Detail"].default_value = 6
ramp = gn.new("ShaderNodeValToRGB"); ramp.color_ramp.elements[0].color = (.07, .16, .03, 1); ramp.color_ramp.elements[1].color = (.36, .38, .07, 1)
mixn = gn.new("ShaderNodeMath"); mixn.operation = "ADD"; mixn.inputs[1].default_value = 0
tcg = gn.new("ShaderNodeTexCoord")
gl.new(tcg.outputs["Object"], noise.inputs["Vector"]); gl.new(tcg.outputs["Object"], n2.inputs["Vector"])
mulx = gn.new("ShaderNodeMath"); mulx.operation = "MULTIPLY_ADD"; mulx.inputs[1].default_value = .35
gl.new(n2.outputs["Fac"], mulx.inputs[0]); mulx.inputs[2].default_value = 0
addn = gn.new("ShaderNodeMath"); addn.operation = "ADD"
gl.new(noise.outputs["Fac"], addn.inputs[0]); gl.new(mulx.outputs[0], addn.inputs[1])
gl.new(addn.outputs[0], ramp.inputs["Fac"]); gl.new(ramp.outputs[0], gb.inputs["Base Color"])
bump = gn.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = .4; gl.new(n2.outputs["Fac"], bump.inputs["Height"]); gl.new(bump.outputs[0], gb.inputs["Normal"])
bpy.ops.mesh.primitive_plane_add(size=160, location=(0, 18, -.02)); gr = bpy.context.object; gr.name = "ground"; gr.data.materials.append(grass)
# 언덕: 큰 스케일된 구
random.seed(11)
for i, (hx, hy, hs, hz) in enumerate([(-30, 40, 20, 8), (30, 55, 28, 11), (0, 85, 42, 15), (-48, 5, 16, 6), (45, 8, 18, 6.5)]):
    h = add("primitive_uv_sphere_add", grass, radius=1, segments=48, ring_count=24, location=(hx, hy, -hz*.35)); h.scale = (hs, hs*1.2, hz); shade(h); h.name = f"hill{i}"
# 나무(ProcThreeTree) — 몇 그루
oak = open(R/"oak/Oak.treegen", "rb").read()
trees = []
before = set(bpy.data.objects.keys())
for (tx, ty, ts, rz) in [(-6.5, 2, .9, 30), (7, -3, 1.0, 120), (-9, -6, 1.1, 200), (10, -7, 1.0, 70), (-14, 12, 1.2, 80), (9, 14, 1.3, 40), (-3, 24, 1.4, 160)]:
    r_ = tg.grow(oak); r_.location = (tx, ty, 0); r_.scale = (ts, ts, ts); r_.rotation_euler = (0, 0, math.radians(rz)); trees.append(r_)
leaf_mats = set()
for o in bpy.data.objects:
    if o.get("ptt_part") == "leaf" and o.data.materials: leaf_mats.add(o.data.materials[0])
for lm in leaf_mats:
    nt = lm.node_tree; bs = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
    if bs.inputs["Base Color"].links:
        src = bs.inputs["Base Color"].links[0].from_socket
        hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Hue"].default_value = .3; hs.inputs["Saturation"].default_value = 1.4; hs.inputs["Value"].default_value = 1.5
        nt.links.new(src, hs.inputs["Color"]); nt.links.new(hs.outputs[0], bs.inputs["Base Color"])

# ───────── 월드(노을 HDRI) + 태양 ─────────
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; wn, wl = w.node_tree.nodes, w.node_tree.links
env = wn.new("ShaderNodeTexEnvironment"); env.image = bpy.data.images.load(str(R/"hdri/autumn_field_puresky_2k.hdr"))
tint = wn.new("ShaderNodeMix"); tint.data_type = "RGBA"; tint.blend_type = "MULTIPLY"; tint.inputs[0].default_value = 1; tint.inputs[7].default_value = (1.0, .78, .6, 1)
wl.new(env.outputs[0], tint.inputs[6]); wl.new(tint.outputs[2], wn["Background"].inputs[0]); wn["Background"].inputs[1].default_value = 1.3
sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 4.0; sun.color = (1, .62, .3); sun.angle = math.radians(2.5)
so = bpy.data.objects.new("sun", sun); so.rotation_euler = (math.radians(78), 0, math.radians(-60)); sc.collection.objects.link(so)
lamp = bpy.data.lights.new("lamp", "POINT"); lamp.energy = 500; lamp.color = (1, .6, .3); lamp.shadow_soft_size = .3
lo = bpy.data.objects.new("lamp", lamp); lo.parent = body; lo.location = (0, -1.8, BZ+1.2); sc.collection.objects.link(lo)

# ───────── 카메라 ─────────
cam = bpy.data.cameras.new("cam"); cam.lens = 26; co = bpy.data.objects.new("cam", cam); sc.collection.objects.link(co); sc.camera = co
def look(pos, tgt):
    co.location = pos; co.rotation_euler = (mathutils.Vector(tgt)-mathutils.Vector(pos)).to_track_quat("-Z", "Y").to_euler()
# 렌더 설정
sc.render.engine = "CYCLES"; sc.cycles.samples = samples; sc.cycles.use_denoising = True
try: sc.cycles.denoiser = "OPENIMAGEDENOISE"
except Exception: pass
sc.cycles.device = "GPU"
prefs = bpy.context.preferences.addons["cycles"].preferences; prefs.compute_device_type = "OPTIX"; prefs.get_devices()
for d in prefs.devices: d.use = d.type == "OPTIX"
sc.view_settings.view_transform = "AgX"
sc.render.image_settings.file_format = "PNG"
sc.cycles.max_bounces = 6; sc.cycles.use_adaptive_sampling = True

def cam_for(f):
    # 오두막이 +Y 로 걷는다. 카메라는 앞쪽 측면에서 천천히 돌며 따라간다.
    y = -(f-1)/NF*STRIDE; t = (f-1)/NF
    ang = math.radians(-35 + 70*t)  # 정면(-Y)... 오두막 기준 각도 스윕
    dist = 12.5
    pos = (dist*math.sin(ang), y - dist*math.cos(ang), 3.2)
    look(pos, (0, y, 3.4))

if mode in ("test", "anim"):
    sc.render.resolution_x = 1080; sc.render.resolution_y = 1920
    if mode == "test":
        sc.frame_set(tframe); cam_for(tframe)
        sc.render.filepath = str(R/f"out/castle_test_{tframe}.png"); bpy.ops.render.render(write_still=True)
    else:
        sc.render.image_settings.file_format = "PNG"
        frames_dir = R/"out/castle_frames"; frames_dir.mkdir(parents=True, exist_ok=True)
        for f in range(1, NF+1):
            p = frames_dir/f"f{f:04d}.png"
            if p.exists(): continue
            sc.frame_set(f); cam_for(f); sc.render.filepath = str(p); bpy.ops.render.render(write_still=True)
elif mode == "sheet":
    sc.render.resolution_x = 900; sc.render.resolution_y = 900; sc.frame_set(1)
    sc.frame_set(1)
    views = {"front": ((0, -10.5, 4.2), (0, 0, 3.4)), "side": ((10.5, 0, 3.8), (0, 0, 3.4)),
             "back": ((0, 10.5, 4.2), (0, 0, 3.4)), "detail": ((-4.2, -5.0, 3.2), (-.3, -.5, 3.2))}
    def hide_tree(r_, v):
        r_.hide_render = v
        for c in r_.children_recursive: c.hide_render = v
    for k, (p, t) in views.items():
        hide_tree(trees[1], k == "side"); hide_tree(trees[0], k == "side")
        sc.frame_set(12); look(p, t); sc.render.filepath = str(R/f"out/castle_sheet_{k}.png"); bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(R/("out/walking_castle.blend" if mode!="sheet" else "out/walking_castle_sheet.blend")))
