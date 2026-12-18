"""Stage 4 — traffic_stream: smoothly move the street_detail vehicles (12~20) along
their lane heading with linear location keyframes (daylight scene: no emission lights).
Each vehicle root carries lm_heading_x / lm_heading_y written by s1.street_detail."""
BLOCK = {
    "id": "s4.traffic_stream",
    "stage": 4,
    "version": "1.0.0",
    "summary": "배치된 차량(veh_*)이 각자 차선 방향(ld_heading_x/y)을 따라 frames 구간에서 부드럽게 이동하는 위치 키프레임(선형/이징, 차량별 미세 속도차)",
    "params_schema": {
        "type": "object",
        "properties": {
            "target": {"type": ["string", "array"], "items": {"type": "string", "minLength": 1, "maxLength": 200}, "default": "veh_*"},
            "frames": {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": 100000},
                       "minItems": 2, "maxItems": 2, "default": [1, 120]},
            "distance_m": {"type": "number", "minimum": 0.1, "maximum": 1000.0, "default": 70.0},
            "meter_scale": {"type": "number", "minimum": 0.0001, "maximum": 100.0, "default": 0.05},
            "easing": {"type": "string", "enum": ["linear", "ease_in_out"], "default": "linear"},
            "speed_variation": {"type": "number", "minimum": 0.0, "maximum": 0.5, "default": 0.12},
            "mid_keys": {"type": "integer", "minimum": 0, "maximum": 8, "default": 2},
        },
        "additionalProperties": False,
    },
    "requires_macro_id": False,
    "mutates": True,
    "timeout_sec": 30,
}


def _hash01(text):
    h = 0
    for ch in str(text):
        h = (h * 131 + ord(ch)) % 1000003
    return (h % 1000) / 1000.0


def apply(api, params, ctx):
    from mathutils import Vector
    objs = api.resolve_objects(params["target"])
    roots = []
    for o in objs:
        if o.parent is not None:
            continue
        if o.get("lm_heading_x") is None or o.get("lm_heading_y") is None:
            continue
        roots.append(o)
    if not roots:
        raise api.error("E_TARGET", "no vehicle roots with lm_heading_x/y matched %r" % (params["target"],), path="target")
    f0, f1 = int(params["frames"][0]), int(params["frames"][1])
    if f1 <= f0:
        raise api.error("E_PARAMS", "frames[1] must be > frames[0]", path="frames")
    s = float(params["meter_scale"])
    dist = float(params["distance_m"]) * s
    var = float(params["speed_variation"])
    easing = params["easing"]
    mids = int(params.get("mid_keys", 2))
    moved = []
    total_fc = 0
    for o in roots:
        hx, hy = float(o["lm_heading_x"]), float(o["lm_heading_y"])
        hl = (hx * hx + hy * hy) ** 0.5 or 1.0
        hx, hy = hx / hl, hy / hl
        fac = 1.0 + var * (_hash01(o.name) * 2.0 - 1.0)
        start = Vector(o.location)
        delta = Vector((hx * dist * fac, hy * dist * fac, 0.0))
        api.remove_fcurves(o, "location", None)
        steps = max(1, mids + 1)
        for k in range(steps + 1):
            f = int(round(f0 + (f1 - f0) * (k / float(steps))))
            o.location = start + delta * (k / float(steps))
            o.keyframe_insert(data_path="location", frame=f)
        for fc in api.find_fcurves(o, "location", None):
            total_fc += 1
            for kp in fc.keyframe_points:
                if easing == "linear":
                    kp.interpolation = "LINEAR"
                else:
                    kp.interpolation = "SINE"
                    kp.easing = "EASE_IN_OUT"
            fc.update()
        o["lm_travel_m"] = round(float(params["distance_m"]) * fac, 2)
        moved.append(o.name)
    api.update()
    return {"vehicles": len(moved), "objects": moved[:8], "frames": [f0, f1], "distance_m": float(params["distance_m"]),
            "distance_units": round(dist, 4), "easing": easing, "fcurves": total_fc,
            "headings": {o.name: [round(float(o["lm_heading_x"]), 3), round(float(o["lm_heading_y"]), 3)] for o in roots[:6]}}
