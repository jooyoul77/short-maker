import sys, os, json, time
ROOT = os.environ["PG_ROOT"]; OUT = os.environ["PG_OUT"]
sys.path.insert(0, ROOT)
import bpy, procgen_maps
procgen_maps.register()
s = bpy.context.scene; p = s.procgen_maps
p.preset = "KLEINSTADT"; p.seed = 4
res = {"blender": bpy.app.version_string}
t = time.time()
res["terrain"] = str(bpy.ops.procgen_maps.generate_terrain())
res["city"] = str(bpy.ops.procgen_maps.generate_city())
res["gen_s"] = round(time.time() - t, 1)
res["objects"] = p.stat_objects; res["vertices"] = p.stat_vertices
res["validate"] = str(bpy.ops.procgen_maps.validate_map()); res["validation_summary"] = p.validation_summary
p.export_directory = OUT; p.export_naming = "GODOT"
p.export_collision = True; p.export_walkable = True; p.export_lods = True
res["gltf"]="skipped (done in run 1)"
pass

res["files"]=os.listdir(OUT)
json.dump(res, open(os.path.join(OUT, "result.json"), "w"), indent=1)
print("RESULT", json.dumps(res))
