# mbuild_livingpick_window_v2 — 창가·주방 + 제품 1장 합성 (절차적, 외부 에셋 0, 제품 사진은 기존 kits 재사용)
import bpy, math, random, sys, os
from mathutils import Vector
a = sys.argv[sys.argv.index("--") + 1:]
MODE, OUT, PNG = a[0], a[1], a[2]          # sheet | video | probe
SAMPLES = int(a[3]) if len(a) > 3 else 64
os.makedirs(OUT, exist_ok=True); random.seed(7)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene
def mat(name, col, rough=0.6, metal=0.0, emit=None, st=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*col, 1); b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metal
    if emit: b.inputs["Emission Color"].default_value = (*emit, 1); b.inputs["Emission Strength"].default_value = st
    return m
def box(loc, size, m, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o = bpy.context.object; o.scale = size
    bpy.ops.object.transform_apply(scale=True); o.data.materials.append(m)
    if bevel:
        md = o.modifiers.new("b", "BEVEL"); md.width = bevel; md.segments = 3
    return o
def smooth(o):
    for p in o.data.polygons: p.use_smooth = True
wall = mat("wall", (0.78, 0.66, 0.5), 0.9); white = mat("frame", (0.92, 0.9, 0.86), 0.5)
RX0, RX1, RY0, RY1, H = -2.5, 2.5, -2.0, 3.0, 2.8
# 바닥(우드 판 — 밝게)
for i in range(25):
    c = random.choice([(0.5, 0.33, 0.18), (0.55, 0.37, 0.2), (0.47, 0.3, 0.16)])
    box((RX0 + i * 0.2 + 0.1, 0.5, -0.025), (0.196, 5.0, 0.05), mat("fl", c, 0.4))
# 뒷벽: 창 구멍(x -1.4..0.6, z 1.25..2.4), 왼벽: 햇빛창(y 0.6..2.4, z 1.0..2.5)
WX0, WX1, WZ0, WZ1 = -1.4, 0.6, 1.25, 2.4
box(((RX0 + WX0) / 2, RY1, H / 2), (WX0 - RX0, 0.2, H), wall); box(((WX1 + RX1) / 2, RY1, H / 2), (RX1 - WX1, 0.2, H), wall)
box(((WX0 + WX1) / 2, RY1, WZ0 / 2), (WX1 - WX0, 0.2, WZ0), wall); box(((WX0 + WX1) / 2, RY1, (WZ1 + H) / 2), (WX1 - WX0, 0.2, H - WZ1), wall)
LY0, LY1, LZ0, LZ1 = 0.6, 2.4, 1.0, 2.5
box((RX0, (RY0 + LY0) / 2, H / 2), (0.2, LY0 - RY0, H), wall); box((RX0, (LY1 + RY1) / 2, H / 2), (0.2, RY1 - LY1, H), wall)
box((RX0, (LY0 + LY1) / 2, LZ0 / 2), (0.2, LY1 - LY0, LZ0), wall); box((RX0, (LY0 + LY1) / 2, (LZ1 + H) / 2), (0.2, LY1 - LY0, H - LZ1), wall)
box((RX1, 0.5, H / 2), (0.2, 5.2, H), wall)
ceil = box((0, 0.5, H), (5.2, 5.2, 0.1), wall)
box((0, RY0, H / 2), (5.2, 0.2, H), wall).hide_render = True   # 카메라 뒤 벽: 렌더에서 숨김(광량은 world 가 채움)
# 창틀(십자)
for x in (WX0, WX1): box((x, RY1 - 0.02, (WZ0 + WZ1) / 2), (0.07, 0.14, WZ1 - WZ0 + 0.07), white)
for z in (WZ0, WZ1): box(((WX0 + WX1) / 2, RY1 - 0.02, z), (WX1 - WX0 + 0.07, 0.12, 0.07), white)
box(((WX0 + WX1) / 2, RY1 - 0.02, (WZ0 + WZ1) / 2), (0.04, 0.10, WZ1 - WZ0 - 0.07), white); box(((WX0 + WX1) / 2, RY1 - 0.02, (WZ0 + WZ1) / 2), (WX1 - WX0 - 0.07, 0.08, 0.04), white)
for y in (LY0, LY1): box((RX0 + 0.02, y, (LZ0 + LZ1) / 2), (0.14, 0.07, LZ1 - LZ0 + 0.07), white)
for z in (LZ0, LZ1): box((RX0 + 0.02, (LY0 + LY1) / 2, z), (0.12, LY1 - LY0 + 0.07, 0.07), white)
box((RX0 + 0.02, (LY0 + LY1) / 2, (LZ0 + LZ1) / 2), (0.10, 0.04, LZ1 - LZ0 - 0.07), white)
# 바깥 하늘 패널(창 밖이 하얗게 날아가지 않게 따뜻한 발광면)
sky_em = mat("skyem", (1, 1, 1), 1, emit=(1.0, 0.93, 0.8), st=2.2)
box(((WX0 + WX1) / 2, RY1 + 0.8, 1.9), (3.5, 0.02, 3.0), sky_em)
# 주방 카운터(뒷벽 아래, 높이 0.9) + 싱크
CT, CY0, CY1 = 0.9, 2.2, 2.9
cab = mat("cab", (0.38, 0.5, 0.4), 0.55); top = mat("top", (0.62, 0.45, 0.28), 0.3)
box((0, (CY0 + CY1) / 2, (CT - 0.04) / 2), (4.6, CY1 - CY0, CT - 0.04), cab, 0.005)
SX, SW, SD = -0.5, 0.7, 0.42
box((-1.6 / 2 - 0.55 / 2 + (SX - SW / 2) / 2 - 0.0, (CY0 + CY1) / 2, CT - 0.02), (0.01, 0.01, 0.01), top).hide_render = True
# 상판 4조각(싱크 구멍)
x0, x1 = -2.3, 2.3; sx0, sx1 = SX - SW / 2, SX + SW / 2; sy0, sy1 = (CY0 + CY1) / 2 - SD / 2, (CY0 + CY1) / 2 + SD / 2
box(((x0 + sx0) / 2, (CY0 + CY1) / 2, CT - 0.02), (sx0 - x0, CY1 - CY0 + 0.04, 0.04), top, 0.004)
box(((sx1 + x1) / 2, (CY0 + CY1) / 2, CT - 0.02), (x1 - sx1, CY1 - CY0 + 0.04, 0.04), top, 0.004)
box((SX, (CY0 - 0.02 + sy0) / 2, CT - 0.02), (SW, sy0 - CY0 + 0.02, 0.04), top, 0.004); box((SX, (sy1 + CY1 + 0.02) / 2, CT - 0.02), (SW, CY1 + 0.02 - sy1, 0.04), top, 0.004)
steel = mat("steel", (0.55, 0.57, 0.6), 0.25, 1.0)
box((SX, (sy0 + sy1) / 2, CT - 0.2), (SW, SD, 0.02), steel)
for dx in (-1, 1): box((SX + dx * (SW / 2 - 0.005), (sy0 + sy1) / 2, CT - 0.11), (0.01, SD, 0.2), steel)
for dy in (-1, 1): box((SX, (sy0 + sy1) / 2 + dy * (SD / 2 - 0.005), CT - 0.11), (SW, 0.01, 0.2), steel)
# 물: 밝은 유리 셰이더 + 잔물결 범프, 하늘을 반사
wm = bpy.data.materials.new("water"); wm.use_nodes = True; nt = wm.node_tree; b = nt.nodes["Principled BSDF"]
b.inputs["Base Color"].default_value = (0.55, 0.8, 1.0, 1); b.inputs["Roughness"].default_value = 0.03; b.inputs["IOR"].default_value = 1.33
b.inputs["Transmission Weight"].default_value = 0.9
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 60; nz.inputs["Detail"].default_value = 6
bu = nt.nodes.new("ShaderNodeBump"); bu.inputs["Strength"].default_value = 0.12
nt.links.new(nz.outputs["Fac"], bu.inputs["Height"]); nt.links.new(bu.outputs["Normal"], b.inputs["Normal"])
bpy.ops.mesh.primitive_plane_add(size=1, location=(SX, (sy0 + sy1) / 2, CT - 0.14)); w = bpy.context.object; w.scale = (SW - 0.03, SD - 0.03, 1); w.data.materials.append(wm)
# 수전 + 흐르는 물줄기
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.016, depth=0.3, location=(SX, CY1 - 0.1, CT + 0.15)); bpy.context.object.data.materials.append(steel)
bpy.ops.mesh.primitive_torus_add(major_radius=0.09, minor_radius=0.016, location=(SX, CY1 - 0.19, CT + 0.3), rotation=(math.pi / 2, 0, math.pi / 2)); tor = bpy.context.object; tor.data.materials.append(steel)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.007, depth=0.34, location=(SX, CY1 - 0.28, CT - 0.12 + 0.0)); st_ = bpy.context.object; st_.data.materials.append(wm)
st_.location.z = CT + 0.3 - 0.17 + 0.0 - 0.06
# 제품: 정면 사진 1장 합성(본체 박스 + 알파 컷아웃 정면판), 카운터 오른쪽
PW, PH, PD = 0.46, 0.46 / 0.7274, 0.4
PX, PY = 1.15, 2.5
body = mat("pbody", (0.1, 0.1, 0.11), 0.45)
box((PX, PY + PD / 2 - 0.01, CT + PH / 2), (PW - 0.01, PD, PH - 0.01), body, 0.015).name = "product_body"
pm = bpy.data.materials.new("product_front"); pm.use_nodes = True; pn = pm.node_tree; pb = pn.nodes["Principled BSDF"]
ti = pn.nodes.new("ShaderNodeTexImage"); ti.image = bpy.data.images.load(PNG); ti.interpolation = 'Cubic'
pn.links.new(ti.outputs["Color"], pb.inputs["Base Color"]); pn.links.new(ti.outputs["Alpha"], pb.inputs["Alpha"])
pb.inputs["Roughness"].default_value = 0.6; pb.inputs["Specular IOR Level"].default_value = 0.6
bpy.ops.mesh.primitive_plane_add(size=1, location=(PX, PY - 0.02, CT + PH / 2), rotation=(math.pi / 2, 0, 0)); pf = bpy.context.object; pf.name = "product_front"
pf.scale = (PW, PH, 1); pf.data.materials.append(pm)
# 소품: 화분, 머그, 도마
pot = mat("pot", (0.7, 0.36, 0.2), 0.7); leaf = mat("leaf", (0.2, 0.45, 0.12), 0.5)
PLX, PLY = 0.35, 2.6
bpy.ops.mesh.primitive_cone_add(vertices=24, radius1=0.07, radius2=0.095, depth=0.14, location=(PLX, PLY, CT + 0.07)); bpy.context.object.data.materials.append(pot)
for k in range(14):
    ang = random.random() * 6.28; r = random.uniform(0.015, 0.06); h = random.uniform(0.12, 0.26)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=1, location=(PLX + math.cos(ang) * r, PLY + math.sin(ang) * r, CT + 0.14 + h))
    l = bpy.context.object; l.scale = (0.014, 0.05, 0.1); l.rotation_euler = (math.radians(random.uniform(10, 40)), 0, ang + 1.57); l.data.materials.append(leaf); smooth(l)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.04, depth=0.09, location=(-1.45, 2.5, CT + 0.045)); bpy.context.object.data.materials.append(mat("mug", (0.95, 0.5, 0.35), 0.3))
box((-1.8, 2.55, CT + 0.01), (0.4, 0.28, 0.02), mat("board", (0.65, 0.45, 0.25), 0.5), 0.006)
# 조명: 낮은 따뜻한 해(왼쪽 창으로) — v1 보다 3배 이상 강하게
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 14.0; sun.data.angle = math.radians(2.5); sun.data.color = (1.0, 0.82, 0.58)
d = Vector((0.95, 0.28, -0.27)).normalized(); sun.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
# 정면 소프트 필(제품 정면 광량 + 광원 방향 일치용 은은한 보조)
fill = bpy.data.objects.new("fill", bpy.data.lights.new("fill", 'AREA')); sc.collection.objects.link(fill)
fill.data.shape = 'RECTANGLE'; fill.data.size = 2.5; fill.data.size_y = 1.5; fill.data.energy = 22; fill.data.color = (1.0, 0.92, 0.82)
fill.location = (-1.6, 0.0, 2.0); fill.rotation_euler = (Vector((0.55, 2.6, -1.0)) - Vector((-1.6, 0, 2.0))).normalized().to_track_quat('-Z', 'Y').to_euler()
# 월드: 따뜻한 하늘(밝게)
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True; wt = sc.world.node_tree
for n in list(wt.nodes): wt.nodes.remove(n)
sky = wt.nodes.new("ShaderNodeTexSky"); sky.sky_type = 'MULTIPLE_SCATTERING'; sky.sun_elevation = math.radians(14); sky.sun_rotation = math.radians(250); sky.sun_disc = False
bg = wt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.18; wo = wt.nodes.new("ShaderNodeOutputWorld")
wt.links.new(sky.outputs[0], bg.inputs[0]); wt.links.new(bg.outputs[0], wo.inputs[0])
# 햇살 줄기: 방 안 얇은 볼륨(빛 줄기 + 먼지)
bpy.ops.mesh.primitive_cube_add(size=1, location=((RX0 + RX1) / 2, 0.5, H / 2 - 0.05)); air = bpy.context.object; air.scale = (4.9, 4.9, 2.7); air.display_type = 'WIRE'
vm = bpy.data.materials.new("air"); vm.use_nodes = True; vn = vm.node_tree
for n in list(vn.nodes): vn.nodes.remove(n)
pv = vn.nodes.new("ShaderNodeVolumePrincipled"); pv.inputs["Density"].default_value = 0.02; pv.inputs["Anisotropy"].default_value = 0.55
vo = vn.nodes.new("ShaderNodeOutputMaterial"); vn.links.new(pv.outputs[0], vo.inputs["Volume"]); air.data.materials.append(vm)
# 렌더 설정
sc.render.engine = 'CYCLES'; sc.cycles.samples = SAMPLES; sc.cycles.use_denoising = True; sc.cycles.max_bounces = 8
sc.cycles.volume_bounces = 1; sc.cycles.volume_step_rate = 2.0
dev = os.environ.get("MB_DEVICE", "CPU"); sc.cycles.device = 'CPU'
if dev == "GPU":
    try:
        pr = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA"):
            try:
                pr.compute_device_type = t; pr.get_devices(); gp = [x for x in pr.devices if x.type == t]
                if gp:
                    for x in pr.devices: x.use = (x.type == t)
                    sc.cycles.device = 'GPU'; print("GPU", t); break
            except Exception as e: print("gpu fail", t, e)
    except Exception as e: print("gpu err", e)
sc.view_settings.view_transform = 'AgX'; sc.view_settings.look = 'AgX - Base Contrast'; sc.view_settings.exposure = -0.7
cam = bpy.data.cameras.new("c"); co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co); sc.camera = co
T = Vector((0.3, 2.5, 1.2))
def aim(pos, tgt, lens):
    cam.lens = lens; co.location = pos; co.rotation_euler = (tgt - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
def shot(name, pos, tgt=T, lens=30):
    aim(pos, tgt, lens); sc.render.filepath = os.path.join(OUT, name + ".png"); bpy.ops.render.render(write_still=True)
ceil.hide_render = True
if MODE in ("sheet", "probe"):
    sc.render.resolution_x, sc.render.resolution_y = 960, 540
    shot("front", (0.35, 0.3, 1.3), Vector((0.35, 2.5, 1.1)), 28)
    if MODE == "sheet":
        shot("right", (2.2, 1.0, 1.5), T, 28); shot("left", (-1.6, 0.9, 1.5), T, 28)
        shot("top", (0.2, 1.6, 2.7), Vector((0.2, 2.5, 0.9)), 30)
        sc.render.resolution_x, sc.render.resolution_y = 960, 960; shot("closeup", (0.9, 1.4, 1.35), Vector((1.1, 2.5, 1.15)), 32)
else:
    sc.render.resolution_x, sc.render.resolution_y = 540, 960
    FPS, SEC = 10, 8; n = FPS * SEC; sc.frame_start, sc.frame_end = 1, n
    p0, p1 = Vector((-0.2, 0.1, 1.45)), Vector((0.75, 1.25, 1.3)); t0, t1 = Vector((0.1, 2.5, 1.25)), Vector((1.1, 2.5, 1.18))
    for f in range(1, n + 1):
        u = (f - 1) / (n - 1); u = u * u * (3 - 2 * u)
        aim(p0.lerp(p1, u), t0.lerp(t1, u), 34 + 6 * u)
        co.keyframe_insert("location", frame=f); co.keyframe_insert("rotation_euler", frame=f); cam.keyframe_insert("lens", frame=f)
        sun.rotation_euler = (d + Vector((0, 0.04 * math.sin(f / n * 6.28), 0.01 * u))).normalized().to_track_quat('-Z', 'Y').to_euler(); sun.keyframe_insert("rotation_euler", frame=f)
    sc.render.image_settings.file_format = 'PNG'; sc.render.filepath = os.path.join(OUT, "f_")
    bpy.ops.render.render(animation=True)
tris = 0; dg = bpy.context.evaluated_depsgraph_get()
for ob in sc.objects:
    if ob.type == 'MESH' and not ob.hide_render:
        e = ob.evaluated_get(dg); m = e.to_mesh(); m.calc_loop_triangles(); tris += len(m.loop_triangles); e.to_mesh_clear()
open(os.path.join(OUT, "stats.txt"), "w").write(f"tris={tris}\n")
if MODE != "video": bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "kitchen_v2.blend"))
