"""Create the empty live base template:

    blender -b --factory-startup --python make_base_blend.py -- --out <stage0.blend>

Result: Scene with LM_Stage1..4 collections, EEVEE, 1080x1920, 30 fps, frames
1..90, no objects / camera / lights / world.
"""
import json
import os
import sys

import bpy


def _args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    out = None
    i = 0
    while i < len(argv):
        if argv[i] == "--out" and i + 1 < len(argv):
            out = argv[i + 1]
            i += 2
        else:
            i += 1
    return out


def main():
    out = _args()
    if not out:
        raise SystemExit("missing --out <path>")
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for name in ("meshes", "materials", "curves", "lights", "cameras", "worlds", "actions", "node_groups"):
        coll = getattr(bpy.data, name, None)
        if coll is None:
            continue
        for d in list(coll):
            try:
                if d.users == 0:
                    coll.remove(d)
            except Exception:
                pass

    for name in ("LM_Stage1", "LM_Stage2", "LM_Stage3", "LM_Stage4"):
        col = bpy.data.collections.new(name)
        scene.collection.children.link(col)

    scene.name = "Scene"
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    r = scene.render
    r.engine = "BLENDER_EEVEE"
    r.resolution_x = 1080
    r.resolution_y = 1920
    r.resolution_percentage = 100
    r.fps = 30
    r.fps_base = 1.0
    scene.frame_start = 1
    scene.frame_end = 90
    scene.frame_set(1)
    try:
        r.image_settings.media_type = "IMAGE"
    except Exception:
        pass
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.film_transparent = True
    scene.world = None
    scene.camera = None

    bpy.ops.wm.save_as_mainfile(filepath=out, check_existing=False, compress=False)
    res = {
        "ok": bool(os.path.exists(out) and os.path.getsize(out) > 0),
        "out": out,
        "bytes": os.path.getsize(out) if os.path.exists(out) else 0,
        "collections": [c.name for c in scene.collection.children],
        "objects": len(scene.objects),
        "engine": r.engine,
    }
    print("BASE_BLEND_RESULT " + json.dumps(res, ensure_ascii=True, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
