import bpy, sys
a=sys.argv[sys.argv.index("--")+1:]; src,dst=a
bpy.ops.wm.read_factory_settings(use_empty=True)
sc=bpy.context.scene
im=bpy.data.images.load(src); w,h=im.size
sc.render.resolution_x,sc.render.resolution_y=w,h; sc.render.resolution_percentage=100
sc.render.image_settings.file_format='PNG'; sc.render.image_settings.color_depth='16'; sc.render.image_settings.color_mode='RGB'
sc.view_settings.view_transform='Standard'
sc.use_nodes=True if hasattr(sc,'use_nodes') else None
if hasattr(sc,'compositing_node_group') and not getattr(sc,'node_tree',None):
    ng=bpy.data.node_groups.new("c",'CompositorNodeTree'); sc.compositing_node_group=ng; nt=ng
else: nt=sc.node_tree
for n in list(nt.nodes): nt.nodes.remove(n)
i=nt.nodes.new('CompositorNodeImage'); i.image=im
d=nt.nodes.new("CompositorNodeDenoise")
try: pass
except Exception as e: print(e)
try:
    o=nt.nodes.new('CompositorNodeComposite')
    nt.links.new(i.outputs[0],d.inputs[0]); nt.links.new(d.outputs[0],o.inputs[0])
except Exception as e:
    print("no composite",e); o=nt.nodes.new('NodeGroupOutput')
    nt.interface.new_socket("Image",in_out='OUTPUT',socket_type='NodeSocketColor')
    nt.links.new(i.outputs[0],d.inputs[0]); nt.links.new(d.outputs[0],o.inputs[0])
sc.render.filepath=dst
bpy.ops.render.render(write_still=True)
print("DONE")
