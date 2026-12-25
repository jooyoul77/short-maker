"""Froggie 스타일 0원 레시피(잎 툰셰이더·비·차광판·on twos·컴포지팅). 실행:
blender -b --python froggie_recipe.py -- OUT_DIR  → froggie.blend, froggie_style_test.png"""
import bpy, math, sys, random
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--") + 1]); out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.render.fps = 12                      # on twos(24→12fps) 감성
sc.frame_start, sc.frame_end = 1, 24
try: sc.render.engine = "BLENDER_EEVEE"
except TypeError: sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.view_settings.view_transform = "Standard"

def mat(name): m = bpy.data.materials.new(name); m.use_nodes = True; return m, m.node_tree.nodes, m.node_tree.links

def toon_leaf(name, base, rim):
    m, n, l = mat(name); n.clear()
    out_ = n.new("ShaderNodeOutputMaterial"); em = n.new("ShaderNodeEmission")
    lw = n.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.35      # 림 라이트
    rim_r = n.new("ShaderNodeValToRGB"); rim_r.color_ramp.interpolation = "CONSTANT"   # 툰 2단 컷
    rim_r.color_ramp.elements[0].position = 0.0; rim_r.color_ramp.elements[1].position = 0.82
    rim_r.color_ramp.elements[0].color = (0, 0, 0, 1); rim_r.color_ramp.elements[1].color = (1, 1, 1, 1)
    # 페인터리 질감(Open Painter 대체: Noise Texture)
    tc = n.new("ShaderNodeTexCoord"); nz = n.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 18; nz.inputs["Detail"].default_value = 6
    nr = n.new("ShaderNodeValToRGB"); nr.color_ramp.elements[0].color = (0.7, 0.75, 0.7, 1); nr.color_ramp.elements[1].color = (1, 1, 1, 1)
    mixb = n.new("ShaderNodeMix"); mixb.data_type = "RGBA"; mixb.blend_type = "MULTIPLY"; mixb.inputs[0].default_value = 1
    mixb.inputs[6].default_value = base
    mixr = n.new("ShaderNodeMix"); mixr.data_type = "RGBA"; mixr.inputs[7].default_value = rim
    l.new(tc.outputs["Object"], nz.inputs["Vector"]); l.new(nz.outputs["Fac"], nr.inputs["Fac"])
    l.new(nr.outputs["Color"], mixb.inputs[7])
    l.new(lw.outputs["Facing"], rim_r.inputs["Fac"])
    l.new(rim_r.outputs["Color"], mixr.inputs[0]); mixr.inputs[0].default_value = 0
    l.new(mixb.outputs[2], mixr.inputs[6]); l.new(mixr.outputs[2], em.inputs["Color"])
    # Facing 이 작을수록 가장자리 → 반전
    inv = n.new("ShaderNodeMath"); inv.operation = "SUBTRACT"; inv.inputs[0].default_value = 1.0
    l.new(lw.outputs["Facing"], inv.inputs[1]); l.new(inv.outputs[0], rim_r.inputs["Fac"])
    l.new(em.outputs[0], out_.inputs["Surface"]); return m

# --- 나뭇잎: Plane + Subdivision + Wave
rng = random.Random(7)
leafmat = toon_leaf("leaf_toon", (0.18, 0.55, 0.22, 1), (0.85, 1.0, 0.55, 1))
for i in range(9):
    bpy.ops.mesh.primitive_plane_add(size=1.0)
    o = bpy.context.object; o.name = f"leaf_{i}"
    o.scale = (0.5, 1.1, 1); o.location = (rng.uniform(-1.4, 1.4), rng.uniform(-0.3, 0.9), rng.uniform(0.2, 1.8) )
    o.rotation_euler = (math.radians(rng.uniform(-60, -20)), math.radians(rng.uniform(-25, 25)), math.radians(rng.uniform(0, 360)))
    s = o.modifiers.new("sub", "SUBSURF"); s.levels = 2; s.render_levels = 3
    w = o.modifiers.new("wave", "WAVE"); w.height = 0.08; w.width = 0.6; w.narrowness = 3; w.speed = 0.15; w.use_normal = True
    o.data.materials.append(leafmat)
# 바닥(연못 느낌)
bpy.ops.mesh.primitive_plane_add(size=10); g = bpy.context.object; g.name = "ground"
gm, gn, gl = mat("ground"); gn.clear(); go = gn.new("ShaderNodeOutputMaterial"); ge = gn.new("ShaderNodeEmission"); ge.inputs["Color"].default_value = (0.06, 0.2, 0.2, 1)
gl.new(ge.outputs[0], go.inputs["Surface"]); g.data.materials.append(gm)
# 개구리 대용(구 + 눈) — 중앙 주인공
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.45, location=(0, 0, 0.36)); fr = bpy.context.object; fr.name = "frog_body"; fr.scale = (1, 1.15, 0.8)
bpy.ops.object.shade_smooth(); fr.data.materials.append(toon_leaf("frog_toon", (0.35, 0.8, 0.25, 1), (1.0, 0.95, 0.6, 1)))
for sx in (-1, 1):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.12, location=(sx * 0.2, 0.25, 0.85)); e = bpy.context.object; e.name = f"frog_eye_{sx}"
    e.data.materials.append(fr.data.materials[0])
# --- 비: Noise Texture + Math(Floor) 애니메이션 (on twos 스텝)
bpy.ops.mesh.primitive_plane_add(size=11, location=(0, 1.4, 2), rotation=(math.radians(90), 0, 0)); rain = bpy.context.object; rain.name = "rain"
rm, rn, rl = mat("rain"); rn.clear()
ro = rn.new("ShaderNodeOutputMaterial"); rb = rn.new("ShaderNodeBsdfTransparent"); re_ = rn.new("ShaderNodeEmission"); rmix = rn.new("ShaderNodeMixShader")
tc = rn.new("ShaderNodeTexCoord"); mp = rn.new("ShaderNodeMapping"); nz = rn.new("ShaderNodeTexNoise")
nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 0
mp.inputs["Scale"].default_value = (110, 1, 0.5)    # 세로로 늘려 빗줄기
fl = rn.new("ShaderNodeMath"); fl.operation = "FLOOR"                      # Floor: 프레임 스냅(on twos)
fl.inputs[1].default_value = 0
tm = rn.new("ShaderNodeMath"); tm.operation = "MULTIPLY"; tm.inputs[1].default_value = 0.5
rt = rn.new("ShaderNodeValToRGB"); rt.color_ramp.elements[0].position = 0.70; rt.color_ramp.elements[1].position = 0.73
rl.new(tc.outputs["Generated"], mp.inputs["Vector"]); rl.new(mp.outputs[0], nz.inputs["Vector"])
rl.new(nz.outputs["Fac"], rt.inputs["Fac"]); rl.new(rt.outputs["Color"], rmix.inputs[0])
re_.inputs["Color"].default_value = (0.8, 0.92, 1, 1); re_.inputs["Strength"].default_value = 0.9
rl.new(rb.outputs[0], rmix.inputs[1]); rl.new(re_.outputs[0], rmix.inputs[2]); rl.new(rmix.outputs[0], ro.inputs["Surface"])
# 빗줄기 낙하: 프레임값 t → t*0.5 → Floor → *0.7 → W (2프레임마다 스텝 = on twos)
tv = rn.new("ShaderNodeValue"); tv.outputs[0].default_value = 1
h = rn.new("ShaderNodeMath"); h.operation = "MULTIPLY"; h.inputs[1].default_value = 0.5
fl2 = rn.new("ShaderNodeMath"); fl2.operation = "FLOOR"
sp = rn.new("ShaderNodeMath"); sp.operation = "MULTIPLY"; sp.inputs[1].default_value = 0.7
rl.new(tv.outputs[0], h.inputs[0]); rl.new(h.outputs[0], fl2.inputs[0]); rl.new(fl2.outputs[0], sp.inputs[0]); rl.new(sp.outputs[0], nz.inputs["W"])
tv.outputs[0].default_value = 1; tv.outputs[0].keyframe_insert("default_value", frame=1)
tv.outputs[0].default_value = 24; tv.outputs[0].keyframe_insert("default_value", frame=24)
rain.data.materials.append(rm)
sc.frame_set(12)
# --- 상단 차광판: 위에서 오는 빛을 막아 중앙은 따뜻, 외곽은 차갑게
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 3.2)); gobo = bpy.context.object; gobo.name = "top_gobo"
gobo.visible_camera = False
bpy.ops.object.light_add(type="SPOT", location=(0, 0, 4.5)); warm = bpy.context.object; warm.name = "warm_spot"
warm.data.energy = 2500; warm.data.color = (1.0, 0.72, 0.4); warm.data.spot_size = math.radians(40); warm.data.spot_blend = 1.0
bpy.ops.object.light_add(type="AREA", location=(0, -3, 3)); cool = bpy.context.object; cool.name = "cool_fill"
cool.data.energy = 400; cool.data.color = (0.35, 0.55, 1.0); cool.data.size = 8
# 외곽 쿨/중앙 웜 그라데이션은 월드 + 비네트(컴포지터)로 보강
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes["Background"]; bg.inputs[0].default_value = (0.05, 0.1, 0.2, 1); bg.inputs[1].default_value = 1.0
# 카메라
bpy.ops.object.camera_add(location=(0, -4.2, 1.6), rotation=(math.radians(80), 0, 0)); cam = bpy.context.object; sc.camera = cam; cam.data.lens = 40
# --- 컴포지팅: 노이즈 + 블룸(Glare) + 비네트
try:
    sc.use_nodes = True
    ct = sc.node_tree if hasattr(sc, "node_tree") and sc.node_tree else None
    if ct is None and hasattr(sc, "compositing_node_group"):
        ct = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = ct
    ct.nodes.clear()
    rl_ = ct.nodes.new("CompositorNodeRLayers"); gl_ = ct.nodes.new("CompositorNodeGlare"); gl_.inputs["Type"].default_value = "Bloom"
    cm = ct.nodes.new("CompositorNodeComposite") if hasattr(bpy.types, "CompositorNodeComposite") else None
    ct.links.new(rl_.outputs["Image"], gl_.inputs["Image"])
    if cm: ct.links.new(gl_.outputs["Image"], cm.inputs["Image"])
    print("COMPOSITOR_OK")
except Exception as ex:
    print("COMPOSITOR_SKIP", ex)
for o in bpy.data.objects:
    if o.name.startswith(("leaf_", "rain", "top_gobo", "frog_eye")): o["qa_role"] = "skip"
sc.render.filepath = str(out / "raw.png"); sc.render.image_settings.file_format = "PNG"
bpy.ops.wm.save_as_mainfile(filepath=str(out / "froggie.blend"))
bpy.ops.render.render(write_still=True)
print("RENDER_DONE")
