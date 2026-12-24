import bpy, math, sys, time
from mathutils import Vector

base = r"D:/shorts-maker/Test/depth_pilot/kitchen/"
out = sys.argv[sys.argv.index("--")+1]

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.engine = 'CYCLES'; sc.cycles.samples = 128; sc.cycles.use_denoising = True
sc.cycles.denoiser = 'OPENIMAGEDENOISE'; sc.cycles.denoising_prefilter = 'FAST'

try:
    sc.cycles.device = 'GPU'
    p = bpy.context.preferences.addons['cycles'].preferences
    p.compute_device_type = 'OPTIX'; p.get_devices()
    for d in p.devices: d.use = True
except Exception as e: 
    print("gpu fallback", e)

sc.render.resolution_x, sc.render.resolution_y = 1920, 1280
sc.render.filepath = out

bpy.ops.mesh.primitive_plane_add(size=1)
pl = bpy.context.object; pl.scale = (3.0, 2.0, 1)
bpy.ops.object.transform_apply(scale=True)

sub = pl.modifiers.new("sub", 'SUBSURF')
sub.subdivision_type = 'SIMPLE'
sub.levels = 8
sub.render_levels = 8

def img(n, cs):
    i = bpy.data.images.load(base + n); i.colorspace_settings.name = cs; return i

dtex = bpy.data.textures.new("depth", 'IMAGE')
dtex.image = img("out/depth16.png", "Non-Color")

dis = pl.modifiers.new("disp", 'DISPLACE')
dis.texture = dtex
dis.strength = 0.09
dis.mid_level = 0.3
dis.texture_coords = 'UV'

m = bpy.data.materials.new("m")
m.use_nodes = True
nt = m.node_tree

bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = 0.85

tc = nt.nodes.new("ShaderNodeTexImage")
tc.image = img("in_kitchen.jpg", "sRGB")

tn = nt.nodes.new("ShaderNodeTexImage")
tn.image = img("out/normal.png", "Non-Color")

nm = nt.nodes.new("ShaderNodeNormalMap")
nm.inputs["Strength"].default_value = 1.0

nt.links.new(tc.outputs["Color"], bsdf.inputs["Base Color"])
nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

pl.data.materials.append(m)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
cam.data.type = 'ORTHO'
cam.data.ortho_scale = 2.85
cam.location = (0, 0, 5)
sc.camera = cam

# raking side light: low sun from the left
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
sc.collection.objects.link(sun)
sun.data.energy = 5.5
sun.data.angle = math.radians(3)
sun.rotation_euler = (math.radians(0), math.radians(78), math.radians(0))

# stronger backlight
backlight = bpy.data.objects.new("backlight", bpy.data.lights.new("backlight", 'SUN'))
sc.collection.objects.link(backlight)
backlight.data.energy = 6.0
backlight.data.color = (1.0, 0.95, 0.88)
backlight.rotation_euler = (math.radians(60), 0, math.radians(200))

sc.world = bpy.data.worlds.new("w")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.85, 0.85, 0.85, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.6

try:
    sc.view_settings.view_transform = 'AgX'
    print('looks', [l.identifier for l in sc.view_settings.bl_rna.properties['look'].enum_items])
    sc.view_settings.look = 'Medium High Contrast'
except:
    pass
sc.view_settings.exposure = -0.05

# Add a weak glare/bloom via compositor
try:
    tree = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
    sc.compositing_node_group = tree
    tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')

    nodes = tree.nodes
    links = tree.links

    # Clear existing nodes
    for node in nodes:
        nodes.remove(node)

    rl = nodes.new("CompositorNodeRLayers")
    glare = nodes.new("CompositorNodeGlare")
    sharpen = nodes.new("CompositorNodeFilter")
    out = nodes.new("NodeGroupOutput")

    links.new(rl.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], sharpen.inputs["Image"])
    links.new(sharpen.outputs["Image"], out.inputs[0])

    glare.inputs['Type'].default_value = 'Fog Glow'
    for name, val in [('Threshold', 2.5), ('Strength', 0.06), ('Size', 0.5)]:
        if name in glare.inputs:
            glare.inputs[name].default_value = val

    sharpen.inputs['Type'].default_value = 'Box Sharpen'
    glare.inputs['Type'].default_value = 'Fog Glow'
    if 'Factor' in sharpen.inputs:
        sharpen.inputs['Factor'].default_value = 0.35

except Exception as e:
    print("glare skipped", e)

start_time = time.time()
bpy.ops.render.render(write_still=True)
end_time = time.time()

print(f"Render took {end_time - start_time:.2f} seconds")
