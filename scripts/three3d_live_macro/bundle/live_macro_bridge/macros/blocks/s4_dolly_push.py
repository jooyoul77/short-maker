"""Stage 4 — dolly_push: camera push between two locations over a frame range."""
import bpy
from mathutils import Vector

BLOCK = {
    "id": "s4.dolly_push",
    "stage": 4,
    "version": "1.0.0",
    "summary": "카메라 전진(초점 유지): from_to 두 위치 사이를 frames 구간에서 이동",
    "params_schema": {
        "type": "object",
        "properties": {
            "camera": {"type": ["string", "null"], "maxLength": 200},
            "from_to": {"type": "array", "minItems": 2, "maxItems": 2,
                        "items": {"type": "array", "items": {"type": "number", "minimum": -1000, "maximum": 1000},
                                  "minItems": 3, "maxItems": 3}},
            "frames": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 100000},
                       "minItems": 2, "maxItems": 2},
            "easing": {"type": "string", "enum": ["ease_in_out", "linear"], "default": "ease_in_out"},
        },
        "required": ["from_to", "frames"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 15,
}


def apply(api, params, ctx):
    scene = bpy.context.scene
    cam_obj = api.resolve_objects(params["camera"], types={"CAMERA"})[0] if params.get("camera") else scene.camera
    if cam_obj is None or cam_obj.type != "CAMERA":
        raise api.error("E_TARGET", "no camera available for dolly_push", path="camera")
    f0, f1 = int(params["frames"][0]), int(params["frames"][1])
    if f1 <= f0:
        raise api.error("E_PARAMS", "frames[1] must be > frames[0]", path="frames")
    p0 = Vector([float(v) for v in params["from_to"][0]])
    p1 = Vector([float(v) for v in params["from_to"][1]])
    api.remove_fcurves(cam_obj, "location", None)
    for frame, pos in ((f0, p0), (f1, p1)):
        cam_obj.location = pos
        cam_obj.keyframe_insert(data_path="location", frame=frame)
    easing = params.get("easing", "ease_in_out")
    for fc in api.find_fcurves(cam_obj, "location", None):
        for kp in fc.keyframe_points:
            if easing == "linear":
                kp.interpolation = "LINEAR"
            else:
                kp.interpolation = "SINE"
                kp.easing = "EASE_IN_OUT"
        fc.update()
    api.update()
    return {"camera": cam_obj.name, "frames": [f0, f1],
            "from": [round(v, 4) for v in p0], "to": [round(v, 4) for v in p1], "easing": easing}
