"""현재 Blender 의 실제 노드 소켓 스키마 추출 → blender_node_schema.json (소켓 환각 방지)."""
import bpy, json, sys
out = sys.argv[sys.argv.index("--") + 1]
trees = {"GeometryNodeTree": bpy.data.node_groups.new("_t", "GeometryNodeTree"),
         "ShaderNodeTree": bpy.data.node_groups.new("_s", "ShaderNodeTree")}
res = {"blender": bpy.app.version_string, "trees": {}}
def sock(s): return {"name": s.name, "id": s.identifier, "type": s.bl_idname}
for tname, tree in trees.items():
    nodes = {}
    prefix = "GeometryNode" if tname == "GeometryNodeTree" else "ShaderNode"
    for nm in dir(bpy.types):
        if not nm.startswith(prefix) or nm.endswith("Tree"): continue
        c = getattr(bpy.types, nm)
        if True:
            bid = nm
            if not bid or bid in nodes: continue
            try: n = tree.nodes.new(bid)
            except Exception: continue
            nodes[bid] = {"label": n.bl_label, "inputs": [sock(s) for s in n.inputs],
                          "outputs": [sock(s) for s in n.outputs]}
            tree.nodes.remove(n)
    res["trees"][tname] = nodes
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("NODES", {k: len(v) for k, v in res["trees"].items()})
