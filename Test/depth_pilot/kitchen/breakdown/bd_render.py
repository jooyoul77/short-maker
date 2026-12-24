import bpy, math, sys
base = r"D:/shorts-maker/Test/depth_pilot/kitchen/"
mode = sys.argv[sys.argv.index("--")+1]; out = sys.argv[sys.argv.index("--")+2]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine='CYCLES'; sc.cycles.samples = 48 if mode=='clay' else 16; sc.cycles.use_denoising=True
try:
    sc.cycles.device='GPU'; p=bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type='OPTIX'; p.get_devices()
    for d in p.devices: d.use=True
except Exception as e: print("gpu fallback", e)
sc.render.resolution_x, sc.render.resolution_y = 1920,1280
sc.render.filepath = out
bpy.ops.mesh.primitive_plane_add(size=1)
pl=bpy.context.object; pl.scale=(3.0,2.0,1); bpy.ops.object.transform_apply(scale=True)
lv = 6 if mode=='wire' else 8
sub=pl.modifiers.new("sub",'SUBSURF'); sub.subdivision_type='SIMPLE'; sub.levels=lv; sub.render_levels=lv
dtex=bpy.data.textures.new("depth",'IMAGE')
i=bpy.data.images.load(base+"out/depth16.png"); i.colorspace_settings.name="Non-Color"; dtex.image=i
dis=pl.modifiers.new("disp",'DISPLACE'); dis.texture=dtex
dis.strength=0.09; dis.mid_level=0.3; dis.texture_coords='UV'   # 원본 씬과 동일
if mode=='wire':
    dis.strength=0.09
m=bpy.data.materials.new("m"); m.use_nodes=True; nt=m.node_tree
for n in list(nt.nodes): nt.nodes.remove(n)
outn=nt.nodes.new("ShaderNodeOutputMaterial")
if mode=='clay':
    b=nt.nodes.new("ShaderNodeBsdfDiffuse"); b.inputs["Color"].default_value=(0.62,0.62,0.62,1); b.inputs["Roughness"].default_value=0.9
    nt.links.new(b.outputs[0], outn.inputs["Surface"])
else:
    wf=nt.nodes.new("ShaderNodeWireframe"); wf.use_pixel_size=True; wf.inputs["Size"].default_value=1.6
    geo=nt.nodes.new("ShaderNodeNewGeometry"); sep=nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Position"], sep.inputs[0])
    mr=nt.nodes.new("ShaderNodeMapRange"); mr.inputs[1].default_value=-0.03; mr.inputs[2].default_value=0.06
    nt.links.new(sep.outputs["Z"], mr.inputs[0])
    cr=nt.nodes.new("ShaderNodeValToRGB")
    cr.color_ramp.elements[0].color=(0.10,0.35,0.9,1); cr.color_ramp.elements[1].color=(1.0,0.85,0.35,1)
    nt.links.new(mr.outputs[0], cr.inputs[0])
    em=nt.nodes.new("ShaderNodeEmission"); em.inputs["Strength"].default_value=2.0
    nt.links.new(cr.outputs[0], em.inputs["Color"])
    bg=nt.nodes.new("ShaderNodeBsdfDiffuse"); bg.inputs["Color"].default_value=(0.01,0.012,0.02,1)
    mix=nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(wf.outputs["Fac"], mix.inputs[0]); nt.links.new(bg.outputs[0], mix.inputs[1]); nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], outn.inputs["Surface"])
pl.data.materials.append(m)
cam=bpy.data.objects.new("cam",bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.type='ORTHO'; cam.data.ortho_scale=2.85; cam.location=(0,0,5); sc.camera=cam
sc.world=bpy.data.worlds.new("w"); sc.world.use_nodes=True
bgn=sc.world.node_tree.nodes["Background"]
if mode=='clay':
    sun=bpy.data.objects.new("sun",bpy.data.lights.new("sun",'SUN')); sc.collection.objects.link(sun)
    sun.data.energy=7.0; sun.data.angle=math.radians(3); sun.rotation_euler=(0,math.radians(84),0)
    bgn.inputs[0].default_value=(0.9,0.9,0.9,1); bgn.inputs[1].default_value=0.22
    sc.view_settings.view_transform='AgX'
else:
    bgn.inputs[0].default_value=(0.01,0.012,0.02,1); bgn.inputs[1].default_value=1.0
    sc.view_settings.view_transform='Standard'
bpy.ops.render.render(write_still=True)
