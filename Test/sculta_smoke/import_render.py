import bpy, sys, math
from mathutils import Vector
glb, blend, png = sys.argv[sys.argv.index("--")+1:][:3]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=glb)
objs=[o for o in bpy.context.scene.objects if o.type=='MESH']
bpy.ops.object.select_all(action='DESELECT')
for o in objs: o.select_set(True)
bpy.context.view_layer.objects.active=objs[0]
bpy.ops.object.join(); objs=[bpy.context.object]; objs[0].name="DeskLamp"
pts=[o.matrix_world@Vector(c) for o in objs for c in o.bound_box]
mn=Vector((min(p.x for p in pts),min(p.y for p in pts),min(p.z for p in pts)))
mx=Vector((max(p.x for p in pts),max(p.y for p in pts),max(p.z for p in pts)))
print("IMPORT meshes",len(objs),"bbox",tuple(mn),tuple(mx))
size=max(mx-mn); ctr=(mn+mx)/2
# floor
bpy.ops.mesh.primitive_plane_add(size=size*6, location=(ctr.x,ctr.y,mn.z)); bpy.context.object.name="Floor"
bpy.ops.object.light_add(type='AREA', location=(ctr.x+size, ctr.y-size, mx.z+size)); L=bpy.context.object; L.data.energy=size*size*900; L.data.size=size
L.rotation_euler=(math.radians(55),0,math.radians(40))
bpy.ops.object.light_add(type='SUN', location=(0,0,size*3)); bpy.context.object.data.energy=2.0
bpy.ops.object.camera_add(location=(ctr.x+size*1.6, ctr.y-size*1.9, ctr.z+size*0.5)); C=bpy.context.object
d=ctr-C.location; C.rotation_euler=d.to_track_quat('-Z','Y').to_euler(); bpy.context.scene.camera=C
w=bpy.data.worlds.new("w"); w.use_nodes=True; w.node_tree.nodes["Background"].inputs[0].default_value=(0.8,0.82,0.88,1); bpy.context.scene.world=w
s=bpy.context.scene; s.render.engine='BLENDER_EEVEE'; s.render.resolution_x=1080; s.render.resolution_y=1080; s.render.filepath=png
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=blend)
print("DONE")
