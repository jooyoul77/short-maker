"""blender -b -P scene_adapt.py -- OUT_DIR before|after
격리 평가용. cinematic_city_pilot 씬(복사)에 gary light.py 원리(2가지)를 최소 이식:
 (a) 태양 중립화 color(1,.905,.78)·에너지 3.7 / 화각 .7deg (그림자 가장자리 깔끔)
 (b) 월드: 카메라레이 하늘(sky) vs 조명용 하늘(sky*fill=2.3) 분리 -> 그림자가 1~2스톱만 어둡고 푸르게
after 는 Raw+노출 -3EV float npy 로 저장 -> post_adapt.py 가 후처리."""
import bpy, sys, math, random, os
out = sys.argv[sys.argv.index('--')+1]; mode = sys.argv[sys.argv.index('--')+2]; os.makedirs(out, exist_ok=True)
W, H = 1280, 720
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = W, H
sc.render.engine = 'BLENDER_EEVEE'
try: sc.eevee.taa_render_samples = 32
except Exception: pass
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; nt = w.node_tree
bg = nt.nodes['Background']
SKY = (0.35, 0.45, 0.65, 1)
if mode == 'before':
    bg.inputs[0].default_value = SKY; bg.inputs[1].default_value = 1.0
else:
    SKYS, FILL = 0.7, 2.3   # light.py: sky=.7(보이는 하늘), fill=2.3(조명용 천광 배수)
    bg.inputs[0].default_value = SKY
    lp = nt.nodes.new('ShaderNodeLightPath'); mx = nt.nodes.new('ShaderNodeMath'); mx.operation = 'MAXIMUM'
    nt.links.new(lp.outputs['Is Camera Ray'], mx.inputs[0]); nt.links.new(lp.outputs['Is Glossy Ray'], mx.inputs[1])
    st = nt.nodes.new('ShaderNodeMapRange'); st.inputs['To Min'].default_value = SKYS*FILL; st.inputs['To Max'].default_value = SKYS
    nt.links.new(mx.outputs[0], st.inputs['Value']); nt.links.new(st.outputs[0], bg.inputs[1])
def mat(name, base, spread=0.18, rough=0.7, emit=0):
    m = bpy.data.materials.new(name); m.use_nodes = True; n = m.node_tree; n.nodes.clear()
    o = n.nodes.new('ShaderNodeObjectInfo'); mix = n.nodes.new('ShaderNodeMix'); mix.data_type = 'RGBA'; mix.blend_type = 'MULTIPLY'; mix.inputs[0].default_value = 1
    ramp = n.nodes.new('ShaderNodeValToRGB')
    ramp.color_ramp.elements[0].color = (1-spread, 1-spread*0.6, 1-spread*0.9, 1); ramp.color_ramp.elements[1].color = (1+spread*0.2, 1+spread*0.1, 1-spread*0.2, 1)
    n.links.new(o.outputs['Random'], ramp.inputs[0]); mix.inputs[6].default_value = base; n.links.new(ramp.outputs[0], mix.inputs[7])
    b = n.nodes.new('ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value = rough; n.links.new(mix.outputs[2], b.inputs['Base Color'])
    if emit: b.inputs['Emission Strength'].default_value = emit; n.links.new(mix.outputs[2], b.inputs['Emission Color'])
    ob = n.nodes.new('ShaderNodeOutputMaterial'); n.links.new(b.outputs[0], ob.inputs[0]); return m
wall = mat('wall', (0.55, 0.50, 0.45, 1)); glass = mat('win', (0.9, 0.75, 0.45, 1), 0.3, 0.2, emit=2.5); road = mat('road', (0.08, 0.08, 0.09, 1), 0.05)
random.seed(7)
bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 60, 0)); bpy.context.object.data.materials.append(road)
for ix in range(-4, 5):
    for iy in range(0, 14):
        if ix in (-1, 0, 1): continue
        wd, dp, h = random.uniform(8, 12), random.uniform(10, 16), random.uniform(10, 55)
        x, y = ix*16 + random.uniform(-1, 1), iy*22
        bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, h/2)); o = bpy.context.object; o.scale = (wd, dp, h); o.data.materials.append(wall)
        for k in range(int(h//5)):
            bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, 3+k*5)); s = bpy.context.object; s.scale = (wd+.1, dp+.1, 1.6); s.data.materials.append(glass)
sun = bpy.data.lights.new('sun', 'SUN')
if mode == 'before': sun.energy = 4; sun.color = (1, .78, .55)
else: sun.energy = 3.7; sun.color = (1., .905, .78); sun.angle = math.radians(.7)
so = bpy.data.objects.new('sun', sun); so.rotation_euler = (math.radians(78), 0, math.radians(200)); sc.collection.objects.link(so)
cam = bpy.data.cameras.new('c'); cam.lens = 50; co = bpy.data.objects.new('c', cam); sc.collection.objects.link(co); sc.camera = co
co.location = (0, -30, 6); co.rotation_euler = (math.radians(86), 0, 0)
if mode == 'before': sc.view_settings.view_transform = 'Standard'
else: sc.view_settings.view_transform = 'Raw'
sc.render.image_settings.file_format = 'PNG'; sc.render.image_settings.color_depth = '16'
sc.render.filepath = os.path.join(out, f'{mode}_render.png'); bpy.ops.render.render(write_still=True)
if mode == 'after':   # 선형 float 원본을 npy 로 (PNG 8bit 읽힘 문제 회피)
    import numpy as np
    ex = os.path.join(out, 'after_tmp.exr'); bpy.data.images['Render Result'].save_render(ex, scene=sc) if False else None
    sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.image_settings.color_depth = '32'; sc.render.filepath = ex; bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(ex); im.colorspace_settings.name = 'Linear Rec.709'; buf = np.empty(W*H*4, np.float32); im.pixels.foreach_get(buf)
    np.save(os.path.join(out, 'after_linear.npy'), buf.reshape(H, W, 4)[::-1, :, :3].astype(np.float16))
print('ADAPT_DONE', mode)
