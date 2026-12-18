"""Stage 4 — camera_orbit: slow signature camera arc around a center point."""
import math

import bpy
from mathutils import Vector

BLOCK = {
    "id": "s4.camera_orbit",
    "stage": 4,
    "version": "1.0.0",
    "summary": "카메라 궤도(중심·반지름·방위 시작/끝·고도·프레임 범위·easing) — 천천히 도는 시그니처 무빙",
    "params_schema": {
        "type": "object",
        "properties": {
            "camera": {"type": ["string", "null"], "maxLength": 200},
            "center": {"type": "array", "items": {"type": "number", "minimum": -100, "maximum": 100},
                       "minItems": 3, "maxItems": 3, "default": [0, 0, 0.95]},
            "radius": {"type": ["number", "null"], "minimum": 0.1, "maximum": 200.0},
            "azimuth_deg": {"type": "array", "items": {"type": "number", "minimum": -360, "maximum": 360},
                            "minItems": 2, "maxItems": 2},
            "elevation_deg": {"type": ["number", "null"], "minimum": -89.0, "maximum": 89.0},
            "frames": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 100000},
                       "minItems": 2, "maxItems": 2},
            "easing": {"type": "string", "enum": ["ease_in_out", "linear"], "default": "ease_in_out"},
        },
        "required": ["azimuth_deg", "frames"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}


def _pose(center, radius, el_deg, az_deg):
    el = math.radians(float(el_deg))
    az = math.radians(float(az_deg))
    pos = center + Vector((radius * math.cos(el) * math.sin(az),
                           -radius * math.cos(el) * math.cos(az),
                           radius * math.sin(el)))
    rot = (center - pos).to_track_quat("-Z", "Y").to_euler("XYZ")
    return pos, rot


def apply(api, params, ctx):
    scene = bpy.context.scene
    cam_obj = None
    if params.get("camera"):
        cam_obj = api.resolve_objects(params["camera"], types={"CAMERA"})[0]
    else:
        cam_obj = scene.camera
    if cam_obj is None or cam_obj.type != "CAMERA":
        raise api.error("E_TARGET", "no camera available for camera_orbit", path="camera")
    center = Vector([float(v) for v in params["center"]])
    f0, f1 = int(params["frames"][0]), int(params["frames"][1])
    if f1 <= f0:
        raise api.error("E_PARAMS", "frames[1] must be > frames[0]", path="frames")
    a0, a1 = float(params["azimuth_deg"][0]), float(params["azimuth_deg"][1])
    easing = params.get("easing", "ease_in_out")

    api.update()
    cur_pos = cam_obj.matrix_world.translation.copy()
    d = cur_pos - center
    r_cur = max(d.length, 1e-6)
    el_cur = math.degrees(math.asin(max(-1.0, min(1.0, d.z / r_cur))))
    radius = float(params["radius"]) if params.get("radius") is not None else r_cur
    el = float(params["elevation_deg"]) if params.get("elevation_deg") is not None else el_cur

    cam_obj.rotation_mode = "XYZ"
    cur_rot = cam_obj.rotation_euler.copy()
    api.remove_fcurves(cam_obj, "location", None)
    api.remove_fcurves(cam_obj, "rotation_euler", None)

    p0, r0 = _pose(center, radius, el, a0)
    p1, r1 = _pose(center, radius, el, a1)
    key_frames = []
    if f0 > 1:
        key_frames.append((1, cur_pos.copy(), cur_rot.copy()))
    key_frames.append((f0, p0, r0))
    key_frames.append((f1, p1, r1))

    orig_frame = scene.frame_current
    for frame, pos, rot in key_frames:
        cam_obj.location = pos
        cam_obj.rotation_euler = rot
        cam_obj.keyframe_insert(data_path="location", frame=frame)
        cam_obj.keyframe_insert(data_path="rotation_euler", frame=frame)

    for path in ("location", "rotation_euler"):
        for fc in api.find_fcurves(cam_obj, path, None):
            for kp in fc.keyframe_points:
                fr = int(round(kp.co[0]))
                if easing == "linear":
                    kp.interpolation = "LINEAR"
                elif fr == f0:
                    kp.interpolation = "SINE"
                    kp.easing = "EASE_IN_OUT"
                else:
                    kp.interpolation = "BEZIER"
                    try:
                        kp.handle_left_type = "AUTO_CLAMPED"
                        kp.handle_right_type = "AUTO_CLAMPED"
                    except Exception:
                        pass
            fc.update()
    api.update()
    try:
        scene.frame_set(orig_frame)
    except Exception:
        pass
    return {
        "camera": cam_obj.name,
        "center": list(center),
        "radius": round(radius, 4),
        "elevation_deg": round(el, 3),
        "azimuth_deg": [a0, a1],
        "frames": [int(k[0]) for k in key_frames],
        "pose_start": [round(v, 4) for v in p0],
        "pose_end": [round(v, 4) for v in p1],
        "easing": easing,
    }
