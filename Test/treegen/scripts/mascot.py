import bpy, math, mathutils
from pathlib import Path
OUT=Path(r"D:/shorts-maker/Test/treegen/out"); 
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc=bpy.context.scene; sc.render.engine="CYCLES"; sc.cycles.samples=48; sc.cycles.device="GPU"
    p=bpy.context.preferences.addons["cycles"].preferences; p.compute_device_type="OPTIX"; p.get_devices()
    for d in p.devices: d.use=d.type=="OPTIX"
    sc.render.resolution_x=900; sc.render.resolution_y=1000; sc.view_settings.view_transform="Standard"
    w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; w.node_tree.nodes["Background"].inputs[0].default_value=(.96,.92,.85,1); w.node_tree.nodes["Background"].inputs[1].default_value=.7
    return sc
def mat(c,r=.55):
    m=bpy.data.materials.new("m"); m.use_nodes=True; b=m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value=c; b.inputs["Roughness"].default_value=r; return m
def sph(loc,sc_,m):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,location=loc); o=bpy.context.object; o.scale=sc_; o.data.materials.append(m); bpy.ops.object.shade_smooth(); return o
def cone(loc,r1,r2,d,rot,m):
    bpy.ops.mesh.primitive_cone_add(vertices=32,radius1=r1,radius2=r2,depth=d,location=loc,rotation=rot); o=bpy.context.object; o.data.materials.append(m); bpy.ops.object.shade_smooth(); return o
def mascotA(): # 몽이: 크림색 콩 + 머리 위 새싹
    cream=mat((.95,.86,.7,1),.7); dark=mat((.08,.05,.04,1),.3); blush=mat((.95,.55,.5,1)); leaf=mat((.25,.55,.15,1),.5); 
    sph((0,0,.62),(.6,.5,.62),cream)
    for s in(-1,1):
        sph((s*.2,-.44,.7),(.05,.03,.07),dark); sph((s*.33,-.42,.58),(.09,.03,.05),blush)
        sph((s*.5,0,.5),(.13,.16,.24),cream)  # 팔
        sph((s*.22,0,.06),(.17,.2,.1),cream)   # 발
    sph((0,-.47,.6),(.03,.02,.02),dark)
    cone((0,0,1.3),.015,.012,.2,(0,0,0),leaf)
    for s in(-1,1): sph((s*.1,0,1.42),(.12,.04,.06),leaf).rotation_euler=(0,s*.5,0)
def mascotB(): # 도토: 밤색 도토리 몸 + 베레 모자
    brown=mat((.55,.34,.2,1),.6); cap=mat((.8,.55,.3,1),.8); dark=mat((.06,.04,.03,1),.3); belly=mat((.9,.78,.6,1),.7); scarf=mat((.75,.2,.18,1),.8)
    sph((0,0,.55),(.5,.45,.55),brown); sph((0,-.1,.5),(.36,.3,.4),belly)
    sph((0,0,1.0),(.56,.52,.3),cap); sph((0,0,1.3),(.07,.07,.1),cap)
    for s in(-1,1):
        sph((s*.17,-.43,.72),(.045,.03,.065),dark); sph((s*.46,-.05,.4),(.1,.12,.2),brown); sph((s*.2,0,.04),(.14,.18,.08),brown)
    sph((0,-.45,.6),(.03,.02,.02),dark)
    bpy.ops.mesh.primitive_torus_add(major_radius=.47,minor_radius=.08,location=(0,-.02,.86)); t=bpy.context.object; t.scale=(1,.95,1); t.data.materials.append(scarf); bpy.ops.object.shade_smooth()
def shoot(name,view):
    sc=bpy.context.scene
    c=bpy.data.cameras.new("c"); c.type="ORTHO"; c.ortho_scale=2.1; co=bpy.data.objects.new("c",c); sc.collection.objects.link(co); sc.camera=co
    co.location=(0,-6,.75) if view=="front" else (6,0,.75); co.rotation_euler=(math.pi/2,0,0 if view=="front" else math.pi/2)
    for loc,e in(((2.5,-4,4),500),((-3,-3,2),150)):
        l=bpy.data.lights.new("l","AREA"); l.energy=e; l.size=3; lo=bpy.data.objects.new("l",l); lo.location=loc; sc.collection.objects.link(lo)
        lo.rotation_euler=(mathutils.Vector((0,0,.6))-lo.location).to_track_quat("-Z","Y").to_euler()
    bpy.ops.mesh.primitive_plane_add(size=20,location=(0,0,0)); g=bpy.context.object; g.data.materials.append(mat((.93,.88,.8,1),.9))
    sc.render.filepath=str(OUT/f"mascot_{name}_{view}.png"); bpy.ops.render.render(write_still=True)
for n,f in(("A",mascotA),("B",mascotB)):
    for v in("front","side"):
        reset(); f(); shoot(n,v)
