import sys, importlib.util, bpy, json
spec = importlib.util.spec_from_file_location("treegen", r"D:/shorts-maker/Test/treegen/_meta/plugins_blender_treegen.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
root = m.grow(open(r"D:/shorts-maker/Test/treegen/oak/Oak.treegen","rb").read())
for o in bpy.data.objects:
    if o.type=="MESH" and "ptt_part" in o.keys(): print("OBJ",o.name,o.hide_render,len(o.data.vertices),[round(x,2) for x in o.dimensions], o["ptt_part"])
print(root["profile"], json.loads(root["ProcThreeTree"]).get("species"))
