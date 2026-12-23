"""Cozy v2 pilot: 목조 창가 + ProcThreeTree 참나무. blender -b --python scene.py -- <season|all> [samples]"""
import sys, math, importlib.util, bpy, mathutils
from pathlib import Path
R = Path(r"D:/shorts-maker/Test/treegen"); CC0 = Path(r"D:/tools/3d-studio/assets_cc0")
OUT = Path(r"D:/shorts_preview/cozy_v2_pilot"); OUT.mkdir(parents=True, exist_ok=True)
args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
seasons = ["spring","autumn","winter"] if (not args or args[0]=="all") else [args[0]]
samples = int(args[1]) if len(args)>1 else 96
spec = importlib.util.spec_from_file_location("treegen", R/"_meta/plugins_blender_treegen.py")
tg = importlib.util.module_from_spec(spec); spec.loader.exec_module(tg)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
def mat_pbr(name, folder, prefix, scale=1.0, tint=(1,1,1,1), rough_k=1.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = next(x for x in n if x.type=="BSDF_PRINCIPLED")
    tc = n.new("ShaderNodeTexCoord"); mp = n.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value=(scale,scale,scale)
    l.new(tc.outputs["Object"], mp.inputs[0])
    def img(suffix, cs):
        t = n.new("ShaderNodeTexImage"); t.image = bpy.data.images.load(str(CC0/folder/f"{prefix}_{suffix}_2k.jpg"))
        t.image.colorspace_settings.name = cs; t.projection="BOX"; t.projection_blend=0.2
        l.new(mp.outputs[0], t.inputs[0]); return t
    d = img("diff","sRGB"); r = img("rough","Non-Color"); nm = img("nor_gl","Non-Color")
    mx = n.new("ShaderNodeMix"); mx.data_type="RGBA"; mx.blend_type="MULTIPLY"; mx.inputs[0].default_value=1
    mx.inputs[7].default_value = tint
    l.new(d.outputs[0], mx.inputs[6]); l.new(mx.outputs[2], b.inputs["Base Color"])
    l.new(r.outputs[0], b.inputs["Roughness"])
    nn = n.new("ShaderNodeNormalMap"); l.new(nm.outputs[0], nn.inputs["Color"]); l.new(nn.outputs[0], b.inputs["Normal"])
    return m
def flat(name, col, rough=.6):
    m = bpy.data.materials.new(name); m.use_nodes=True
    b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value=col; b.inputs["Roughness"].default_value=rough
    return m
def box(name, loc, size, mat):
    bpy.ops.mesh.primitive_cube_add(location=loc); o=bpy.context.object; o.name=name; o.scale=[s/2 for s in size]
    o.data.materials.append(mat); return o

wall = mat_pbr("wall_planks","wood_floor","wood_floor",scale=0.5,tint=(1.2,1.0,.8,1))
floor = mat_pbr("floor_oak","oak_veneer_01","oak_veneer_01",scale=0.7,tint=(1.1,.95,.8,1))
trim = mat_pbr("trim_oak","oak_veneer_01","oak_veneer_01",scale=1.2,tint=(.6,.42,.28,1))
# room: x -2.5..2.5, y -2.6..2.0, z 0..2.8; window opening x -0.9..0.9, z 0.9..2.3
W=5.0; H=2.8
box("floor",(0,-.3,-.05),(W,4.6,.1),floor); box("ceil",(0,-.3,H+.05),(W,4.6,.1),wall)
box("wallL",(-2.55,-.3,H/2),(.1,4.6,H),wall); box("wallR",(2.55,-.3,H/2),(.1,4.6,H),wall); box("wallBack",(0,-2.65,H/2),(W,.1,H),wall)
yw=2.05
box("wf_L",(-1.7,yw,H/2),(1.6,.1,H),wall); box("wf_R",(1.7,yw,H/2),(1.6,.1,H),wall)
box("wf_B",(0,yw,.45),(1.8,.1,.9),wall); box("wf_T",(0,yw,2.55),(1.8,.1,.5),wall)
for nm,loc,sz in [("fr_L",(-.9,yw-.02,1.6),(.08,.16,1.4)),("fr_R",(.9,yw-.02,1.6),(.08,.16,1.4)),("fr_T",(0,yw-.02,2.3),(1.88,.16,.08)),
                  ("fr_B",(0,yw-.02,.9),(1.88,.16,.08)),("mul_V",(0,yw-.02,1.6),(.05,.1,1.4)),("mul_H",(0,yw-.02,1.6),(1.8,.1,.05))]:
    box(nm,loc,sz,trim)
box("sill",(0,yw-.25,.88),(2.1,.5,.05),trim)
# pot plant on sill
pot=flat("terracotta",(.62,.28,.15,1),.7); leafm=flat("potleaf",(.12,.35,.08,1),.5); bloom=flat("bloom",(.95,.55,.65,1),.4)
bpy.ops.mesh.primitive_cone_add(vertices=24,radius1=.09,radius2=.13,depth=.17,location=(.55,yw-.3,.995)); p=bpy.context.object; p.data.materials.append(pot); bpy.ops.object.shade_smooth()
import random; random.seed(4)
for i in range(7):
    a=random.uniform(0,6.28); h=random.uniform(.18,.34); r=random.uniform(.03,.1)
    x,y=.55+math.cos(a)*r,yw-.3+math.sin(a)*r
    bpy.ops.mesh.primitive_cylinder_add(vertices=8,radius=.004,depth=h,location=(x,y,1.08+h/2)); s=bpy.context.object; s.data.materials.append(leafm)
    s.rotation_euler=(math.sin(a)*.25,-math.cos(a)*.25,0)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8,radius=.028,location=(x+math.cos(a)*h*.25,y+math.sin(a)*h*.25,1.08+h)); f=bpy.context.object
    f.scale=(1,1,.55); f.data.materials.append(bloom if i%2 else leafm); bpy.ops.object.shade_smooth()
# ground outside
snowmat=flat("snow",(.9,.93,1,1),.5)
grass=flat("grass",(.1,.22,.05,1),.9)
bpy.ops.mesh.primitive_plane_add(size=120,location=(0,40,-.02)); gr=bpy.context.object; gr.name="ground"; gr.data.materials.append(grass)
# tree
root = tg.grow(open(R/"oak/Oak.treegen","rb").read())
root.location=(1.5,17,0); root.rotation_euler=(0,0,math.radians(30)); root.scale=(1.3,1.3,1.3)
leaves=[o for o in bpy.data.objects if o.get("ptt_part")=="leaf" and not o.hide_render]
leafmat=leaves[0].data.materials[0]
nt=leafmat.node_tree; bsdf=next(x for x in nt.nodes if x.type=="BSDF_PRINCIPLED")
src=bsdf.inputs["Base Color"].links[0].from_socket
hs=nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs['Value'].default_value=1.7; nt.links.new(src,hs.inputs["Color"]); nt.links.new(hs.outputs[0],bsdf.inputs["Base Color"])
# 바람 흔들림 루프(72프레임 사인, 시작=끝)
sc.frame_start=1; sc.frame_end=72
for f in range(1,74,6):
    t=(f-1)/72*2*math.pi
    root.rotation_euler=(math.radians(1.2)*math.sin(t), math.radians(.8)*math.sin(2*t+1), math.radians(30)); root.keyframe_insert("rotation_euler",frame=f)
# camera
cam=bpy.data.cameras.new("cam"); cam.lens=26; co=bpy.data.objects.new("cam",cam); sc.collection.objects.link(co); sc.camera=co
co.location=(0,-.6,1.3); tgt=mathutils.Vector((0,yw,1.5)); co.rotation_euler=(tgt-co.location).to_track_quat("-Z","Y").to_euler()
# lights: warm interior lamp
ld=bpy.data.lights.new("lamp","POINT"); ld.energy=400; ld.color=(1,.62,.32); ld.shadow_soft_size=.15
lo=bpy.data.objects.new("lamp",ld); lo.location=(-1.8,-1.4,1.9); sc.collection.objects.link(lo)
aw=bpy.data.lights.new('win','AREA'); aw.shape='RECTANGLE'; aw.size=1.8; aw.size_y=1.4; aw.energy=120; aw.color=(1,.9,.75)
awo=bpy.data.objects.new('win',aw); awo.location=(0,yw-.3,1.6); awo.rotation_euler=(math.radians(-90),0,0); sc.collection.objects.link(awo)
# render
sc.render.engine="CYCLES"; sc.cycles.samples=samples; sc.cycles.use_denoising=True
try: sc.cycles.denoiser="OPENIMAGEDENOISE"
except Exception: pass
sc.cycles.device="GPU"
prefs=bpy.context.preferences.addons["cycles"].preferences; prefs.compute_device_type="OPTIX"; prefs.get_devices()
for d in prefs.devices: d.use = d.type=="OPTIX"
print("DEVICES",[(d.name,d.type,d.use) for d in prefs.devices])
sc.render.resolution_x=1080; sc.render.resolution_y=1920; sc.render.image_settings.file_format="PNG"
sc.view_settings.view_transform="AgX"
CFG={"spring":("kloofendal_48d_partly_cloudy_puresky_2k.hdr",.46,1.2,False,1.0,(.55,.9,.3,1)),
     "autumn":("autumn_field_puresky_2k.hdr",.25,1.4,False,.8,None),
     "winter":("kloofendal_48d_partly_cloudy_puresky_2k.hdr",.5,1,True,.7,None)}
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; wn=w.node_tree.nodes; wl=w.node_tree.links
env=wn.new("ShaderNodeTexEnvironment"); wl.new(env.outputs[0],wn["Background"].inputs[0])
for s in seasons:
    hdr,hue,sat,snow,strength,_=CFG[s]
    env.image=bpy.data.images.load(str(R/"hdri"/hdr)); wn["Background"].inputs[1].default_value=strength
    hs.inputs["Hue"].default_value=hue; hs.inputs["Saturation"].default_value=sat
    for o in leaves: o.hide_render=snow
    gr.data.materials[0]= snowmat if snow else grass
    if s=="autumn": lo.data.energy=260
    sc.frame_set(12)
    sc.render.filepath=str(OUT/f"cozy_v2_pilot_{s}.png"); bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=str(R/"out/cozy_v2_scene.blend"))
