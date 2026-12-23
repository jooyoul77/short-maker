exec(open("llm_gen.py").read().split("t0 = time.time()")[0])
src = open("out/v2_blender_depth.py", encoding="utf-8").read()
p = f"""Blender 5.2 error: AttributeError: 'Scene' object has no attribute 'node_tree' in the compositor glare block (sc.use_nodes / sc.node_tree removed in Blender 5).
Fix ONLY the compositor block for Blender 5 API: 
  tree = bpy.data.node_groups.new("Comp", "CompositorNodeTree"); sc.compositing_node_group = tree
  tree.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
  nodes: CompositorNodeRLayers, CompositorNodeGlare, NodeGroupOutput. Link rl.outputs['Image'] -> glare.inputs['Image'] ; glare.outputs['Image'] -> out.inputs[0].
  Set glare.glare_type='FOG_GLOW' and set threshold/size/mix by sockets if they exist: for name,val in [('Threshold',0.9),('Strength',0.3),('Size',0.5)]: if name in glare.inputs: glare.inputs[name].default_value=val.
Wrap the whole block in try/except Exception as e: print("glare skipped", e). Output ONLY the full script in one ```python block.
```python
{src}```"""
open("out/v2_blender_depth.py", "w", encoding="utf-8").write(code(ask(p)))
