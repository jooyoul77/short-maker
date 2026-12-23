import bpy, math, sys
from mathutils import Vector
base = r"D:/shorts-maker/Test/depth_pilot/"
out = sys.argv[sys.argv.index("--")+1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.samples = 64; sc.cycles.use_denoising = True
try:
    sc.cycles.device = 'GPU'
    p = bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type = 'OPTIX'; p.get_devices()
    for d in p.devices: d.use = True
except Exception as e: print("gpu fallback", e)
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.filepath = out
bpy.ops.mesh.primitive_plane_add(size=1)
pl = bpy.context.object; pl.scale = (3.0, 2.0, 1)
bpy.ops.object.transform_apply(scale=True)
sub = pl.modifiers.new("sub", 'SUBSURF'); sub.subdivision_type = 'SIMPLE'; sub.levels = 8; sub.render_levels = 8
def img(n, cs):
    i = bpy.data.images.load(base + n); i.colorspace_settings.name = cs; return i
dtex = bpy.data.textures.new("depth", 'IMAGE'); dtex.image = img("out/depth_disp16.png", "Non-Color")
dis = pl.modifiers.new("disp", 'DISPLACE'); dis.texture = dtex; dis.strength = 0.22; dis.mid_level = 0.3
dis.texture_coords = 'UV'
m = bpy.data.materials.new("m"); m.use_nodes = True; nt = m.node_tree
bsdf = nt.nodes["Principled BSDF"]; bsdf.inputs["Roughness"].default_value = 0.85
tc = nt.nodes.new("ShaderNodeTexImage"); tc.image = img("in_bed.jpg", "sRGB")
tn = nt.nodes.new("ShaderNodeTexImage"); tn.image = img("out/normal_map.png", "Non-Color")
nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 1.0
nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(tn.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
pl.data.materials.append(m)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam)
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 3.6; cam.location = (0, 0, 5); sc.camera = cam
# raking side light: low sun from the left
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN')); sc.collection.objects.link(sun)
sun.data.energy = 5.0; sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(0), math.radians(78), math.radians(0))  # tilt 78deg from vertical, light from +X side... flips below
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.06, 0.06, 0.07, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.4
bpy.ops.render.render(write_still=True)
