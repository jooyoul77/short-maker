"""EUV 노광기/클린룸 5단계 빌드업 인트로 12초 (1920x1080, 30fps, Cycles+OptiX).

실행: blender.exe -b -P scripts/euv_buildup_intro.py -- --out D:/shorts_preview/longform_s6088/frames [--samples 48] [--test]
단계(각 72프레임=2.4초): 1 와이어프레임 → 2 회색 클레이 → 3 CC0 2K PBR → 4 EUV/클린룸 조명 ON → 5 최종 오빗
"""
import bpy, math, sys, os
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(k, d):
    return argv[argv.index(k) + 1] if k in argv else d
OUT = arg("--out", "D:/shorts_preview/longform_s6088/frames")
SAMPLES = int(arg("--samples", "48"))
TEST = "--test" in argv
PBR = "D:/shorts-maker/assets/cc0_euv_pbr"
FPS, TOTAL = 30, 360
SEG = 72

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, TOTAL

def key(node_or_obj, path, frame, val, idx=-1):
    node_or_obj.keyframe_insert(data_path=path, frame=frame, index=idx) if False else None

# 단계 스위치용 빈 객체: 커스텀 프로퍼티를 키프레임 → 셰이더 드라이버가 읽는다
ctl = bpy.data.objects.new("CTL", None)
sc.collection.objects.link(ctl)
for p in ("wire", "clay", "pbr", "light"):
    ctl[p] = 0.0
def seg_key(prop, on_from):
    """on_from 프레임부터 1(8프레임 램프), 이전은 0"""
    ctl[prop] = 0.0; ctl.keyframe_insert(f'["{prop}"]', frame=max(1, on_from - 8))
    ctl[prop] = 1.0; ctl.keyframe_insert(f'["{prop}"]', frame=on_from)
ctl["wire"] = 1.0; ctl.keyframe_insert('["wire"]', frame=1)
ctl["wire"] = 1.0; ctl.keyframe_insert('["wire"]', frame=SEG)
ctl["wire"] = 0.0; ctl.keyframe_insert('["wire"]', frame=SEG + 8)
seg_key("clay", SEG)                 # 2단계 이후 클레이 (3단계에서 pbr 가 덮음)
seg_key("pbr", SEG * 2)
seg_key("light", SEG * 3)

def drv(socket, prop, expr=None):
    d = socket.driver_add("default_value").driver
    d.type = "SCRIPTED"
    v = d.variables.new(); v.name = "v"; v.type = "SINGLE_PROP"
    v.targets[0].id = ctl; v.targets[0].data_path = f'["{prop}"]'
    d.expression = expr or "v"

def tex(nt, name, cs):
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(name); n.image.colorspace_settings.name = cs
    return n

def make_mat(name, folder, tint=(1, 1, 1), metal=0.0, scale=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    # 와이어: 어두운 면 + 청록 에미션 선
    wf = nt.nodes.new("ShaderNodeWireframe"); wf.inputs[0].default_value = 0.012; wf.use_pixel_size = False
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (0.1, 0.8, 1.0, 1); em.inputs[1].default_value = 6
    bk = nt.nodes.new("ShaderNodeBsdfDiffuse"); bk.inputs[0].default_value = (0.01, 0.02, 0.03, 1)
    mw = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(wf.outputs[0], mw.inputs[0])
    nt.links.new(bk.outputs[0], mw.inputs[1]); nt.links.new(em.outputs[0], mw.inputs[2])
    # 클레이
    cl = nt.nodes.new("ShaderNodeBsdfDiffuse"); cl.inputs[0].default_value = (0.42, 0.42, 0.43, 1); cl.inputs[1].default_value = 0.8
    # PBR
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs[3].default_value = (scale, scale, scale)
    tc = nt.nodes.new("ShaderNodeTexCoord"); nt.links.new(tc.outputs["Object"], mp.inputs[0])
    t_d = tex(nt, f"{PBR}/{folder}/diff_2k.jpg", "sRGB")
    t_r = tex(nt, f"{PBR}/{folder}/rough_2k.jpg", "Non-Color")
    t_n = tex(nt, f"{PBR}/{folder}/nor_gl_2k.jpg", "Non-Color")
    for t in (t_d, t_r, t_n):
        t.projection = "BOX"; t.projection_blend = 0.2
        nt.links.new(mp.outputs[0], t.inputs[0])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(t_n.outputs[0], nm.inputs[1])
    pb = nt.nodes.new("ShaderNodeBsdfPrincipled")
    mix_t = nt.nodes.new("ShaderNodeMix"); mix_t.data_type = "RGBA"; mix_t.blend_type = "MULTIPLY"
    mix_t.inputs[0].default_value = 1.0
    hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = 0.12; hs.inputs["Value"].default_value = 1.6
    nt.links.new(t_d.outputs[0], hs.inputs["Color"])
    nt.links.new(hs.outputs[0], mix_t.inputs[6]); mix_t.inputs[7].default_value = (*tint, 1)
    nt.links.new(mix_t.outputs[2], pb.inputs["Base Color"])
    nt.links.new(t_r.outputs[0], pb.inputs["Roughness"]); nt.links.new(nm.outputs[0], pb.inputs["Normal"])
    pb.inputs["Metallic"].default_value = metal
    # 단계 믹스: clay→pbr (pbr), 그 결과→wire (wire)
    m1 = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(cl.outputs[0], m1.inputs[1]); nt.links.new(pb.outputs[0], m1.inputs[2])
    drv(m1.inputs[0], "pbr")
    m2 = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(m1.outputs[0], m2.inputs[1]); nt.links.new(mw.outputs[0], m2.inputs[2])
    drv(m2.inputs[0], "wire")
    nt.links.new(m2.outputs[0], out.inputs[0])
    return m

mat_body = make_mat("body", "metal_plate", (0.75, 0.85, 1.0), metal=0.6, scale=0.6)
mat_floor = make_mat("floor", "concrete_floor_painted", (0.8, 0.9, 1.0), metal=0.0, scale=0.25)

def emit_mat(name, color, strength_expr_prop="light", base=0.0, peak=12.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (*color, 1)
    d = em.inputs[1].driver_add("default_value").driver
    d.type = "SCRIPTED"; v = d.variables.new(); v.name = "v"; v.type = "SINGLE_PROP"
    v.targets[0].id = ctl; v.targets[0].data_path = f'["{strength_expr_prop}"]'
    d.expression = f"{base} + v*{peak}"
    nt.links.new(em.outputs[0], out.inputs[0]); return m
mat_euv = emit_mat("euv_glow", (0.4, 0.2, 1.0), peak=7)
mat_panel = emit_mat("ceiling_panel", (0.85, 0.95, 1.0), base=0.5, peak=7)

def add(kind, loc, mat, **kw):
    getattr(bpy.ops.mesh, f"primitive_{kind}_add")(location=loc, **kw)
    o = bpy.context.active_object; o.data.materials.append(mat)
    if kind != "plane":
        bpy.ops.object.shade_smooth()
    return o

# 클린룸 바닥/벽/천장
add("plane", (0, 0, 0), mat_floor, size=40)
for loc, rot, sz in [((0, 14, 5), (math.pi / 2, 0, 0), (40, 10)), ((0, -14, 5), (math.pi / 2, 0, 0), (40, 10)),
                     ((-20, 0, 5), (math.pi / 2, 0, math.pi / 2), (40, 10)), ((20, 0, 5), (math.pi / 2, 0, math.pi / 2), (40, 10))]:
    w = add("plane", loc, mat_body, size=1, rotation=rot); w.scale = (sz[0], sz[1], 1)
add("plane", (0, 0, 10), mat_body, size=40)
# 천장 조명 패널 (클린룸 FFU)
for x in range(-12, 13, 6):
    for y in range(-8, 9, 8):
        p = add("plane", (x, y, 9.95), mat_panel, size=1); p.scale = (3.2, 1.6, 1)

# 노광기 본체
body = add("cube", (0, 0, 2.2), mat_body, size=1); body.scale = (6.5, 3.4, 2.2)
add("cube", (-4.2, 0, 1.4), mat_body, size=1).scale = (1.6, 3.0, 1.4)       # 레티클 스테이지 모듈
add("cube", (4.4, 0, 1.2), mat_body, size=1).scale = (2.0, 3.0, 1.2)        # 웨이퍼 스테이지 모듈
add("cylinder", (-4.2, 0, 3.4), mat_body, radius=0.9, depth=2.4)            # 광원 베슬
add("cylinder", (4.4, 0, 2.6), mat_body, radius=0.8, depth=0.5)             # 웨이퍼 척
for i in range(5):                                                          # 투영광학계 거울 스택
    add("cylinder", (0.0, 0, 4.6 + i * 0.35), mat_body, radius=1.3 - i * 0.12, depth=0.18)
g = add("cylinder", (-4.2, 0, 4.7), mat_euv, radius=0.28, depth=0.4)        # EUV 플라즈마 코어
g2 = add("uv_sphere", (0, 0, 6.5), mat_euv, radius=0.22)
add("cylinder", (4.4, 0, 2.9), mat_euv, radius=0.45, depth=0.04)            # 웨이퍼 노광 스팟
for i in range(7):                                                          # 배관·트레이
    add("cylinder", (-1.5 + i * 0.5, 1.9, 3.2), mat_body, radius=0.08, depth=3.0, rotation=(math.pi / 2, 0, 0))

# 조명 (light 프로퍼티 드라이버)
def lamp(kind, loc, color, peak, base, **kw):
    bpy.ops.object.light_add(type=kind, location=loc)
    L = bpy.context.active_object; L.data.color = color
    d = L.data.driver_add("energy").driver
    d.type = "SCRIPTED"; v = d.variables.new(); v.name = "v"; v.type = "SINGLE_PROP"
    v.targets[0].id = ctl; v.targets[0].data_path = '["light"]'
    d.expression = f"{base} + v*{peak}"
    for k, val in kw.items(): setattr(L.data, k, val)
    return L
lamp("AREA", (0, 0, 9.5), (0.85, 0.93, 1.0), 3500, 900, size=14)
lamp("POINT", (-4.2, 0, 4.7), (0.5, 0.3, 1.0), 4000, 0, shadow_soft_size=0.3)
lamp("POINT", (4.4, 0, 3.3), (0.45, 0.35, 1.0), 1500, 0, shadow_soft_size=0.3)

# 월드
sc.world = bpy.data.worlds.new("W"); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.02, 0.03, 0.05, 1); bg.inputs[1].default_value = 1.2

# 카메라 오빗 (전체 12초, 반경·고도 천천히 변화)
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 32
tgt = bpy.data.objects.new("T", None); tgt.location = (0, 0, 3.4); sc.collection.objects.link(tgt)
tc = cam.constraints.new("TRACK_TO"); tc.target = tgt; tc.track_axis = "TRACK_NEGATIVE_Z"; tc.up_axis = "UP_Y"
for f in range(1, TOTAL + 1, 6):
    t = (f - 1) / (TOTAL - 1)
    a = math.radians(-62 + 150 * t)
    r = 15.5 - 3.5 * t; h = 6.5 - 2.6 * t
    cam.location = (r * math.cos(a), r * math.sin(a), h)
    cam.keyframe_insert("location", frame=f)
f = TOTAL; t = 1.0
a = math.radians(-62 + 150); cam.location = (12 * math.cos(a), 12 * math.sin(a), 3.9); cam.keyframe_insert("location", frame=f)

# 렌더 설정
sc.render.engine = "CYCLES"
cy = sc.cycles; cy.device = "GPU"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"; prefs.get_devices()
for d in prefs.devices: d.use = d.type == "OPTIX"
cy.samples = SAMPLES; cy.use_denoising = True; cy.denoiser = "OPTIX"; cy.use_adaptive_sampling = True
cy.max_bounces = 6
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = 100
sc.view_settings.view_transform = "AgX"
sc.render.image_settings.file_format = "PNG"
os.makedirs(OUT, exist_ok=True)
sc.render.filepath = OUT + "/f_"

if TEST:   # 단계별 대표 프레임만
    for fr in (36, 108, 180, 252, 340):
        sc.frame_set(fr); sc.render.filepath = f"{OUT}/test_{fr:03d}.png"
        bpy.ops.render.render(write_still=True)
else:
    bpy.ops.render.render(animation=True)
