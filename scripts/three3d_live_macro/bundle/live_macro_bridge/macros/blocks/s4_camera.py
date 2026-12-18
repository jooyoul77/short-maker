"""Stage 4 — camera: create / replace the scene camera with look_at aim."""
import math

import bpy

BLOCK = {
    "id": "s4.camera",
    "stage": 4,
    "version": "1.0.0",
    "summary": "카메라 생성·교체: 위치, look_at 조준(또는 rotation_deg), 렌즈 mm, 클리핑, 씬 카메라 지정",
    "params_schema": {
        "type": "object",
        "properties": {
            "location": {"type": "array", "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                         "minItems": 3, "maxItems": 3, "default": [0, -4.6, 2.35]},
            "look_at": {"type": ["array", "null"], "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                        "minItems": 3, "maxItems": 3},
            "rotation_deg": {"type": ["array", "null"], "items": {"type": "number", "minimum": -3600, "maximum": 3600},
                             "minItems": 3, "maxItems": 3},
            "lens_mm": {"type": "number", "minimum": 10.0, "maximum": 300.0, "default": 50.0},
            "roll_deg": {"type": "number", "minimum": -180.0, "maximum": 180.0, "default": 0.0},
            "clip_start": {"type": "number", "minimum": 0.001, "maximum": 100.0, "default": 0.01},
            "clip_end": {"type": "number", "minimum": 1.0, "maximum": 10000.0, "default": 100.0},
            "sensor_width": {"type": "number", "minimum": 10.0, "maximum": 100.0, "default": 36.0},
            "set_scene_camera": {"type": "boolean", "default": True},
            "collection": {"type": "string", "default": "LM_Stage4", "maxLength": 64},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s4.camera", macro_id=macro_id)
    data = bpy.data.cameras.new(macro_id + "_cam")
    data.lens = float(params["lens_mm"])
    data.sensor_width = float(params.get("sensor_width", 36.0))
    data.sensor_fit = "AUTO"
    data.clip_start = float(params["clip_start"])
    data.clip_end = float(params["clip_end"])
    obj = bpy.data.objects.new(macro_id, data)
    col = api.ensure_collection(params.get("collection", "LM_Stage4"))
    api.link_object(obj, col)
    obj.location = tuple(float(v) for v in params["location"])
    if params.get("look_at") is not None:
        api.aim(obj, params["look_at"])
    elif params.get("rotation_deg") is not None:
        obj.rotation_euler = tuple(math.radians(float(v)) for v in params["rotation_deg"])
    roll = float(params.get("roll_deg", 0.0))
    if abs(roll) > 1e-9:
        obj.rotation_euler.rotate_axis("Z", math.radians(roll))
    if params.get("set_scene_camera", True):
        bpy.context.scene.camera = obj
    api.tag_new_object(obj, macro_id=macro_id)
    api.update()

    dof_info = None
    pending = bpy.context.scene.get("lm_pending_dof")
    if pending:
        import json
        try:
            pd = json.loads(pending)
            if params.get("set_scene_camera", True):
                dof_info = api.configure_dof(
                    obj, focus_target_name=pd.get("focus_target"),
                    focus_distance_m=pd.get("focus_distance_m"),
                    fstop=pd.get("fstop", 2.8), bokeh_max_size=pd.get("bokeh_max_size", 64.0),
                    aperture_blades=pd.get("aperture_blades", 6))
                del bpy.context.scene["lm_pending_dof"]
        except Exception as e:  # noqa: BLE001
            api.warn("pending DOF apply failed: %r" % (e,))
    return {
        "objects": [obj.name],
        "location": [round(v, 4) for v in obj.location],
        "lens_mm": float(data.lens),
        "scene_camera": bpy.context.scene.camera.name if bpy.context.scene.camera else None,
        "dof_use": bool(data.dof.use_dof),
        "dof": dof_info,
    }
