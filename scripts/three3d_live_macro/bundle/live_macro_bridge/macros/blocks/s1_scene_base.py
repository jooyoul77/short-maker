"""Stage 1 — scene_base: base scene settings and LM_Stage1..4 collections."""
import bpy

BLOCK = {
    "id": "s1.scene_base",
    "stage": 1,
    "version": "1.0.0",
    "summary": "빈 베이스 정리: 단위(m)·fps·프레임 범위·해상도·EEVEE·LM_Stage1..4 컬렉션·월드 초기화",
    "params_schema": {
        "type": "object",
        "properties": {
            "resolution": {"type": "array", "items": {"type": "integer", "minimum": 16, "maximum": 8192},
                           "minItems": 2, "maxItems": 2, "default": [1080, 1920]},
            "fps": {"type": "integer", "minimum": 1, "maximum": 120, "default": 30},
            "frame_range": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 100000},
                            "minItems": 2, "maxItems": 2, "default": [1, 90]},
            "unit_scale": {"type": "number", "minimum": 0.001, "maximum": 1000.0, "default": 1.0},
            "engine": {"type": "string", "enum": ["BLENDER_EEVEE"], "default": "BLENDER_EEVEE"},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def apply(api, params, ctx):
    scene = bpy.context.scene
    res = params["resolution"]
    fs, fe = params["frame_range"]

    try:
        scene.unit_settings.system = "METRIC"
        scene.unit_settings.scale_length = float(params["unit_scale"])
    except Exception as e:  # noqa: BLE001
        api.warn("unit settings failed: %r" % (e,))

    r = scene.render
    r.engine = params["engine"]
    r.resolution_x = int(res[0])
    r.resolution_y = int(res[1])
    r.resolution_percentage = 100
    r.fps = int(params["fps"])
    r.fps_base = 1.0
    scene.frame_start = int(fs)
    scene.frame_end = int(fe)
    try:
        r.image_settings.media_type = "IMAGE"
    except Exception:
        pass
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"

    cols = []
    for name in ("LM_Stage1", "LM_Stage2", "LM_Stage3", "LM_Stage4"):
        api.ensure_collection(name)
        cols.append(name)

    if scene.world is None:
        world = bpy.data.worlds.get("LM_World")
        if world is None:
            world = bpy.data.worlds.new("LM_World")
            world.use_nodes = True
            try:
                bg = world.node_tree.nodes.get("Background")
                if bg is not None:
                    bg.inputs["Strength"].default_value = 0.05
                    bg.inputs["Color"].default_value = (0.02, 0.025, 0.035, 1.0)
            except Exception:
                pass
        scene.world = world

    return {
        "resolution": [r.resolution_x, r.resolution_y],
        "fps": r.fps,
        "frame_range": [scene.frame_start, scene.frame_end],
        "engine": r.engine,
        "collections": cols,
    }
