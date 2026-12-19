"""레시피북 검증: 5.2.6 에서 NPR 머티리얼·월드·라이트·컴포지터(Glare/ColorBalance) 실제 생성·렌더. blender -b --factory-startup --python verify_recipes.py -- out.png"""
import bpy, sys, math
out = sys.argv[sys.argv.index("--")+1]
def sk(c,i): return next(x for x in c if x.identifier==i)
sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"
sc.render.resolution_x, sc.render.resolution_y = 540, 960
sc.eevee.taa_render_samples = 32
vt = [e.identifier for e in sc.view_settings.bl_rna.properties["view_transform"].enum_items]; print("VIEW_TRANSFORMS", vt)
print("LOOKS", [e.identifier for e in sc.view_settings.bl_rna.properties["look"].enum_items])
sc.view_settings.view_transform = "Standard"
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0,0,1)); ball = bpy.context.object
bpy.ops.mesh.primitive_plane_add(size=8); floor = bpy.context.object
m = bpy.data.materials.new("npr"); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
N = nt.nodes.new
d = N("ShaderNodeBsdfDiffuse"); s2r = N("ShaderNodeShaderToRGB"); cr = N("ShaderNodeValToRGB"); mix = N("ShaderNodeMix"); em = N("ShaderNodeEmission"); o = N("ShaderNodeOutputMaterial")
d.inputs["Color"].default_value = (1,1,1,1)
cr.color_ramp.interpolation = "CONSTANT"
cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = (0.45,0.35,0.6,1)
cr.color_ramp.elements[1].position = 0.45; cr.color_ramp.elements[1].color = (1.0,0.72,0.55,1)
e = cr.color_ramp.elements.new(0.8); e.color = (1.0,0.95,0.8,1)
mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"; sk(mix.inputs,"Factor_Float").default_value = 1.0
nz = N("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 6; nz.inputs["Detail"].default_value = 4
ml = nt.links.new
b2w = N("ShaderNodeRGBToBW")
ml(d.outputs["BSDF"], s2r.inputs["Shader"]); ml(s2r.outputs["Color"], b2w.inputs["Color"]); ml(b2w.outputs["Val"], cr.inputs["Fac"])
ml(cr.outputs["Color"], sk(mix.inputs,"A_Color")); ml(nz.outputs["Color"], sk(mix.inputs,"B_Color"))
ml(sk(mix.outputs,"Result_Color"), em.inputs["Color"]); ml(em.outputs["Emission"], o.inputs["Surface"])
ball.data.materials.append(m); floor.data.materials.append(m)
w = bpy.data.worlds.new("w"); w.use_nodes = True; sc.world = w
bg = w.node_tree.nodes["Background"]; bg.inputs["Color"].default_value = (0.35,0.28,0.5,1); bg.inputs["Strength"].default_value = 0.6
sun = bpy.data.lights.new("sun","SUN"); sun.energy = 3.0; sun.angle = math.radians(5); sun.color = (1,0.72,0.45)
so = bpy.data.objects.new("sun", sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(50),0,math.radians(30))
pl = bpy.data.lights.new("pt","POINT"); pl.energy = 800; pl.use_temperature = True; pl.temperature = 2700; pl.shadow_soft_size = 0.1
po = bpy.data.objects.new("pt", pl); sc.collection.objects.link(po); po.location = (1.5,-1.5,2.5)
cam = bpy.data.cameras.new("c"); cam.lens = 50; co = bpy.data.objects.new("c", cam); sc.collection.objects.link(co)
co.location = (0,-7,2.2); co.rotation_euler = (math.radians(82),0,0); sc.camera = co
# 컴포지터 5.x: scene.compositing_node_group + Group Output
ng = bpy.data.node_groups.new("comp","CompositorNodeTree"); sc.compositing_node_group = ng
print("COMP_IFACE_BEFORE", [(i.name,i.in_out) for i in ng.interface.items_tree])
ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
rl = ng.nodes.new("CompositorNodeRLayers"); gl = ng.nodes.new("CompositorNodeGlare"); cb = ng.nodes.new("CompositorNodeColorBalance"); go = ng.nodes.new("NodeGroupOutput")
print("GLARE_PROPS", [(p.identifier) for p in gl.bl_rna.properties if p.identifier not in ("rna_type","name","label","location","width","height","dimensions","select","inputs","outputs")])
print("GLARE_TYPE_ITEMS", [i.name for i in gl.inputs["Type"].enum_items] if hasattr(gl.inputs["Type"],"enum_items") else gl.inputs["Type"].default_value)
for k,v in (("Type","Bloom"),("Highlights Threshold",0.8),("Strength",0.6),("Size",0.5),("Saturation",1.0)):
    try: gl.inputs[k].default_value = v
    except Exception as ex: print("GLARE_SET_FAIL",k,repr(ex))
print("CB_TYPE_ITEMS", cb.inputs["Type"].default_value)
ng.links.new(rl.outputs["Image"], gl.inputs["Image"]); ng.links.new(gl.outputs["Image"], cb.inputs["Image"]); ng.links.new(cb.outputs["Image"], go.inputs[0])
sc.render.filepath = out; bpy.ops.render.render(write_still=True); print("RENDER_OK", out)
