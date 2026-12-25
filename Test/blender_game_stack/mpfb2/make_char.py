"""MPFB2 headless: 기본 캐릭터 1체 + 리그 + 스틸. 격리 BLENDER_USER_RESOURCES 필요."""
import sys, os, json, importlib, addon_utils, bpy
OUT = os.environ["MP_OUT"]; PNG = os.environ["MP_PNG"]
res = {"blender": bpy.app.version_string}
import traceback
try:
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.mpfb"); ok = any(a.endswith("mpfb") for a in bpy.context.preferences.addons.keys())
except Exception: traceback.print_exc(); ok = False
res["mpfb_enabled"] = bool(ok)
try: bpy.ops.preferences.addon_enable(module="rigify"); res["rigify"] = "rigify" in bpy.context.preferences.addons
except Exception as e: res["rigify"] = str(e)
for o in list(bpy.data.objects): bpy.data.objects.remove(o)  # 기본 큐브·카메라·라이트 제거
def di(pkg, key):
    for m in sys.modules:
        if m.endswith(pkg):
            return getattr(importlib.import_module(m), key)
    raise ValueError(pkg)
HumanService = di("mpfb.services.humanservice", "HumanService")
base = HumanService.create_human()
res["basemesh_verts"] = len(base.data.vertices)
rig = HumanService.add_builtin_rig(base, "mixamo")  # Mixamo 호환 본 이름(mixamorig:*)

res["rig"] = rig.name; res["bones"] = len(rig.data.bones)
res["objects"] = [(o.name, o.type, [round(x,2) for x in o.dimensions], [round(x,2) for x in o.location]) for o in bpy.data.objects]
res["bone_sample"] = [b.name for b in rig.data.bones][:12]
# 렌더
s = bpy.context.scene
s.render.engine = "BLENDER_WORKBENCH"
s.render.resolution_x, s.render.resolution_y = 768, 1024
s.render.filepath = PNG
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); s.collection.objects.link(cam)
cam.location = (0, -4.4, 0.85); cam.rotation_euler = (1.5708, 0, 0); s.camera = cam
ld = bpy.data.lights.new("sun", "SUN"); lo = bpy.data.objects.new("sun", ld); s.collection.objects.link(lo); lo.rotation_euler = (0.8, 0, 0.6)
s.world = s.world or bpy.data.worlds.new("w"); s.world.color = (0.18, 0.2, 0.24)
s.display.shading.light = "STUDIO"
bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "mpfb2_char.blend"))
json.dump(res, open(os.path.join(OUT, "result.json"), "w"), indent=1)
print("RESULT", json.dumps(res))
