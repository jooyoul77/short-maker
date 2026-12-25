import bpy, sys, os, importlib.util
root=os.path.abspath("src/grit")
sp=importlib.util.spec_from_file_location("grit",root+"/__init__.py",submodule_search_locations=[root])
m=importlib.util.module_from_spec(sp); sys.modules["grit"]=m; sp.loader.exec_module(m); m.register()
from grit import materials
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_plane_add(size=12,location=(0,0,0)); fl=bpy.context.active_object
bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,1)); cu=bpy.context.active_object
bpy.ops.object.modifier_add(type='BEVEL'); cu.modifiers[-1].width=0.04; cu.modifiers[-1].segments=3
bpy.ops.object.shade_smooth()
for o in (fl,cu):
    bpy.context.view_layer.objects.active=o
    for x in bpy.context.selected_objects: x.select_set(False)
    o.select_set(True)
    if o is cu: bpy.ops.object.modifier_apply(modifier="Bevel") if False else None
    if o is fl:
        bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.subdivide(number_cuts=20); bpy.ops.object.mode_set(mode='OBJECT')
    ps=[k for k in materials.PRESETS]
    print("PRESETS",ps)
    bpy.ops.grit.apply_hard_surface(preset=ps[0] if o is cu else ps[-1])
bpy.ops.object.light_add(type='SUN',location=(4,-4,6)); L=bpy.context.active_object; L.data.energy=4; L.rotation_euler=(0.9,0.2,0.7)
bpy.ops.object.camera_add(location=(5,-5,3.5),rotation=(1.1,0,0.785)); bpy.context.scene.camera=bpy.context.active_object
sc=bpy.context.scene; sc.render.engine='CYCLES'; sc.cycles.samples=24; sc.cycles.device='CPU'
sc.render.resolution_x=1280; sc.render.resolution_y=720
sc.render.filepath="D:/shorts_preview/blender_detail_pack/detail_smoke.png"
bpy.ops.render.render(write_still=True); print("RENDER_OK")
