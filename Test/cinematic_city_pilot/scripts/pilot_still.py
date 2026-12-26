"""blender -b -P pilot_still.py -- OUT_DIR  : 격리 파일럿. Ch5 색 랜덤화(부품별) + 깊이 패스 출력. 후처리는 post_haze_qa.py"""
import bpy, sys, math, random, os
out = sys.argv[sys.argv.index('--')+1]; os.makedirs(out, exist_ok=True)
W, H = 1280, 720
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.engine = 'BLENDER_EEVEE'
try: sc.eevee.taa_render_samples = 32
except Exception: pass
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True
bg = w.node_tree.nodes['Background']; bg.inputs[0].default_value = (0.35, 0.45, 0.65, 1); bg.inputs[1].default_value = 1.0
# Ch5: 부품별(오브젝트별) 미세 색 랜덤화 = Object Info.Random 으로 기준색의 명도·색조를 살짝 흔든다
def mat(name, base, spread=0.18, rough=0.7, emit=0):
    m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    o = nt.nodes.new('ShaderNodeObjectInfo'); mix = nt.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 1
    ramp = nt.nodes.new('ShaderNodeValToRGB')   # Random(0..1) -> 1±spread 톤 + 미세 색조
    ramp.color_ramp.elements[0].color = (1-spread, 1-spread*0.6, 1-spread*0.9, 1)
    ramp.color_ramp.elements[1].color = (1+spread*0.2, 1+spread*0.1, 1-spread*0.2, 1)
    nt.links.new(o.outputs['Random'], ramp.inputs[0])
    mix.inputs[6].default_value = base; nt.links.new(ramp.outputs[0], mix.inputs[7])
    b = nt.nodes.new('ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value = rough
    nt.links.new(mix.outputs[2], b.inputs['Base Color'])
    if emit:
        b.inputs['Emission Strength'].default_value = emit; nt.links.new(mix.outputs[2], b.inputs['Emission Color'])
    ob = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(b.outputs[0], ob.inputs[0]); return m
wall = mat('wall', (0.55, 0.50, 0.45, 1)); glass = mat('win', (0.9, 0.75, 0.45, 1), 0.3, 0.2, emit=2.5); road = mat('road', (0.08, 0.08, 0.09, 1), 0.05)
random.seed(7)
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 60, 0)); bpy.context.object.data.materials.append(road)
for ix in range(-4, 5):
    for iy in range(0, 14):
        if ix in (-1, 0, 1): continue  # 중앙 대로
        wd, dp, h = random.uniform(8, 12), random.uniform(10, 16), random.uniform(10, 55)
        x, y = ix*16 + random.uniform(-1, 1), iy*22
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, h/2)); o = bpy.context.object; o.scale = (wd, dp, h); o.data.materials.append(wall)
        # 창 띠: 부품(오브젝트)마다 Random 이 달라 색이 서로 다름
        for k in range(int(h//5)):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, 3+k*5)); s = bpy.context.object; s.scale = (wd+.1, dp+.1, 1.6); s.data.materials.append(glass)
sun = bpy.data.lights.new('sun', 'SUN'); sun.energy = 4; sun.color = (1, .78, .55)
so = bpy.data.objects.new('sun', sun); so.rotation_euler = (math.radians(78), 0, math.radians(200)); sc.collection.objects.link(so)
cam = bpy.data.cameras.new('c'); cam.lens = 50; co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
co.location = (0, -30, 6); co.rotation_euler = (math.radians(86), 0, 0)
sc.view_settings.view_transform = 'Standard'
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_depth = '16'
sc.render.filepath = os.path.join(out, 'beauty.png'); bpy.ops.render.render(write_still=True)
# 깊이 패스: 카메라 거리를 emission 으로 굽는 오버라이드 재질 (Z 패스 EXR 를 안 쓰고 PNG 16bit 로)
dm = bpy.data.materials.new('depth'); dm.use_nodes = True; nt = dm.node_tree; nt.nodes.clear()
cd = nt.nodes.new('ShaderNodeCameraData'); mp = nt.nodes.new('ShaderNodeMath'); mp.operation = 'DIVIDE'; mp.inputs[1].default_value = 400.0
em = nt.nodes.new('ShaderNodeEmission'); oo = nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(cd.outputs['View Distance'], mp.inputs[0]); nt.links.new(mp.outputs[0], em.inputs[0]); nt.links.new(em.outputs[0], oo.inputs[0])
sc.view_layers[0].material_override = dm; w.node_tree.nodes['Background'].inputs[0].default_value = (1, 1, 1, 1); w.node_tree.nodes['Background'].inputs[1].default_value = 1
sc.view_settings.view_transform = 'Raw'
sc.render.filepath = os.path.join(out, 'depth.png'); bpy.ops.render.render(write_still=True)
print('PILOT_DONE')
