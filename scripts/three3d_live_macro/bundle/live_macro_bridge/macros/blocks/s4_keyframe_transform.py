"""Stage 4 — keyframe_transform: location / rotation_euler / scale keyframes with easing."""
BLOCK = {
    "id": "s4.keyframe_transform",
    "stage": 4,
    "version": "1.0.0",
    "summary": "오브젝트/Empty의 위치·회전·스케일 키프레임(프레임·값 목록, 보간 BEZIER/LINEAR/SINE, easing, 바운스)",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}},
            "path": {"type": "string", "enum": ["location", "rotation_euler", "scale"]},
            "index": {"type": ["integer", "null"], "minimum": 0, "maximum": 2},
            "interpolation": {"type": "string", "enum": ["BEZIER", "LINEAR", "CONSTANT"], "default": "BEZIER"},
            "keys": {
                "type": "array",
                "minItems": 2,
                "maxItems": 200,
                "items": {
                    "type": "object",
                    "properties": {
                        "frame": {"type": "number", "minimum": 1, "maximum": 100000},
                        "value": {"type": ["number", "array"]},
                        "easing": {"type": ["string", "null"],
                                   "enum": ["ease_in_out", "ease_out", "ease_in", "linear", "bounce", None]},
                    },
                    "required": ["frame", "value"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["target", "path", "keys"],
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 20,
}

_EASE = {
    "ease_in_out": ("SINE", "EASE_IN_OUT"),
    "ease_out": ("SINE", "EASE_OUT"),
    "ease_in": ("SINE", "EASE_IN"),
    "bounce": ("BOUNCE", "EASE_OUT"),
}


def _style_kp(kp, easing, default_interp):
    if easing in _EASE:
        interp, ease = _EASE[easing]
        kp.interpolation = interp
        kp.easing = ease
    elif easing == "linear" or default_interp == "LINEAR":
        kp.interpolation = "LINEAR"
    elif default_interp == "CONSTANT":
        kp.interpolation = "CONSTANT"
    else:
        kp.interpolation = "BEZIER"
        try:
            kp.handle_left_type = "AUTO_CLAMPED"
            kp.handle_right_type = "AUTO_CLAMPED"
        except Exception:
            pass


def apply(api, params, ctx):
    targets = api.resolve_objects(params["target"])
    path = params["path"]
    index = params.get("index")
    interp = params.get("interpolation", "BEZIER")
    keys = params["keys"]
    indices = [int(index)] if index is not None else [0, 1, 2]
    out = []
    total_fcurves = 0
    for obj in targets:
        if path == "rotation_euler":
            obj.rotation_mode = "XYZ"
        api.remove_fcurves(obj, path, index)
        for idx in indices:
            for k in keys:
                frame = int(round(float(k["frame"])))
                val = k["value"]
                if index is not None:
                    if isinstance(val, (list, tuple)):
                        raise api.error("E_PARAMS", "scalar value required when index is set", path="keys")
                    if path == "rotation_euler":
                        val = float(val)  # radians
                    arr = getattr(obj, path)
                    arr[idx] = float(val)
                    obj.keyframe_insert(data_path=path, index=idx, frame=frame)
                else:
                    if not isinstance(val, (list, tuple)) or len(val) != 3:
                        raise api.error("E_PARAMS", "value must be [x,y,z] when index is null", path="keys")
                    setattr(obj, path, tuple(float(v) for v in val))
                    obj.keyframe_insert(data_path=path, index=idx, frame=frame)
        for idx in indices:
            for fc in api.find_fcurves(obj, path, idx):
                total_fcurves += 1
                for i, kp in enumerate(fc.keyframe_points):
                    if i < len(keys):
                        _style_kp(kp, keys[i].get("easing"), interp)
                fc.update()
        out.append(obj.name)
    api.update()
    return {"objects": out, "path": path, "index": index, "key_count": len(keys),
            "interpolation": interp, "fcurves": total_fcurves}
