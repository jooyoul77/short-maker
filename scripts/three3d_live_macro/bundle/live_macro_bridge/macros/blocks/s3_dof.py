"""Stage 3 — dof: camera depth of field (focus target or distance, f-stop, bokeh).

If no camera exists yet (Stage 4 creates it), the settings are stored on the
scene as pending DOF and applied when s4.camera creates the camera.
"""
import json

import bpy

BLOCK = {
    "id": "s3.dof",
    "stage": 3,
    "version": "1.0.0",
    "summary": "카메라 DOF: focus object/distance, fstop, bokeh_max_size (카메라가 아직 없으면 보류 저장 후 s4.camera가 적용)",
    "params_schema": {
        "type": "object",
        "properties": {
            "camera": {"type": ["string", "null"], "maxLength": 200},
            "focus_target": {"type": ["string", "null"], "maxLength": 200},
            "focus_distance_m": {"type": ["number", "null"], "minimum": 0.05, "maximum": 200.0},
            "fstop": {"type": "number", "minimum": 0.7, "maximum": 22.0, "default": 2.8},
            "bokeh_max_size": {"type": "number", "minimum": 1.0, "maximum": 512.0, "default": 64.0},
            "aperture_blades": {"type": "integer", "minimum": 3, "maximum": 16, "default": 6},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    scene = bpy.context.scene
    cam_obj = None
    if params.get("camera"):
        cam_obj = api.resolve_objects(params["camera"], types={"CAMERA"})[0]
    else:
        cam_obj = scene.camera
    if cam_obj is None:
        pending = {
            "focus_target": params.get("focus_target"),
            "focus_distance_m": params.get("focus_distance_m"),
            "fstop": float(params["fstop"]),
            "bokeh_max_size": float(params["bokeh_max_size"]),
            "aperture_blades": int(params["aperture_blades"]),
        }
        scene["lm_pending_dof"] = json.dumps(pending)
        return {"pending": True, "reason": "no camera yet; stored on scene lm_pending_dof", **pending}
    res = api.configure_dof(cam_obj, focus_target_name=params.get("focus_target"),
                            focus_distance_m=params.get("focus_distance_m"),
                            fstop=params["fstop"], bokeh_max_size=params["bokeh_max_size"],
                            aperture_blades=params["aperture_blades"])
    try:
        if scene.get("lm_pending_dof"):
            del scene["lm_pending_dof"]
    except Exception:
        pass
    return {"pending": False, **res}
