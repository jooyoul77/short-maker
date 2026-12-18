"""Stage 1 — canyon_night_glow: night-only emissive geometry added on top of the
canyon clay v2 layout. part = lamps | headlights | taillights | signs.

- lamps: thin glowing bulb plates tucked under every street-lamp head (warm glow
  later assigned by s2.canyon_night_surface); returns lamp world positions so the
  stage-3 recipe can place warm point lights at the same spots.
- headlights / taillights: front white / rear red light boxes parented to each
  canyon car object (street_cars_01..18) so the lights drive with the car
  keyframes (frames 1..150).
- signs: glowing plate panels for the rooftop facade sign boxes (centres and
  sizes passed in from the recipe generator).
"""
import math

BLOCK = {
    "id": "s1.canyon_night_glow",
    "stage": 1,
    "version": "1.0.0",
    "summary": "야경 발광 지오메트리(part 별): 가로등 전구판(위치 목록 반환)·차량 부모-자식 전면 헤드라이트/후면 테일램프 박스·옥상 간판 발광 패널",
    "params_schema": {
        "type": "object",
        "properties": {
            "part": {"type": "string", "enum": ["lamps", "headlights", "taillights", "signs"], "default": "lamps"},
            "y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": -170.0},
            "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 360.0},
            "road_half": {"type": "number", "minimum": 4.0, "maximum": 60.0, "default": 15.0},
            "sidewalk_h": {"type": "number", "minimum": 0.05, "maximum": 1.5, "default": 0.22},
            "lamp_spacing": {"type": "number", "minimum": 6.0, "maximum": 120.0, "default": 26.0},
            "lamp_height": {"type": "number", "minimum": 4.0, "maximum": 16.0, "default": 9.35},
            "lamp_x_inset": {"type": "number", "minimum": 0.5, "maximum": 6.0, "default": 1.75},
            "car_macro": {"type": "string", "minLength": 1, "maxLength": 64, "default": "street_cars"},
            "panels": {
                "type": "array", "minItems": 0, "maxItems": 64, "default": [],
                "items": {
                    "type": "object",
                    "properties": {
                        "center": {"type": "array", "items": {"type": "number", "minimum": -2000.0, "maximum": 2000.0},
                                   "minItems": 3, "maxItems": 3},
                        "size": {"type": "array", "items": {"type": "number", "minimum": 0.02, "maximum": 100.0},
                                 "minItems": 3, "maxItems": 3},
                    },
                    "required": ["center", "size"], "additionalProperties": False,
                },
            },
            "collection": {"type": "string", "default": "LM_Street", "maxLength": 64},
        },
        "required": ["part"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 30,
}

# (body width, body length, ground clearance, body height) — same table as
# s1_canyon_street._car, before its model-scale (1.22 xy, 1.18 z).
_CAR_DIMS = {
    "sedan": (1.86, 4.7, 0.30, 0.58),
    "suv": (1.95, 4.9, 0.30, 0.72),
    "van": (2.05, 5.6, 0.28, 1.15),
    "bus": (2.55, 11.6, 0.42, 1.50),
}


def _lamps(api, params, macro_id, col):
    y0, y1 = float(params["y0"]), float(params["y1"])
    rh, sh = float(params["road_half"]), float(params["sidewalk_h"])
    sp, lh = float(params["lamp_spacing"]), float(params["lamp_height"])
    inset = float(params["lamp_x_inset"])
    n = max(1, int((y1 - y0) // sp))
    V, F, positions = [], [], []
    for sgn in (-1.0, 1.0):
        for i in range(n):
            y = y0 + (i + 0.5) * (y1 - y0) / n
            bx = sgn * (rh - inset)
            bz = sh + lh - 0.17
            api.append_box(V, F, (bx, y, bz), (1.04, 0.58, 0.10))
            positions.append([round(bx, 2), round(y, 2), round(bz - 0.18, 2)])
    o = api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id)
    api.update()
    return {"part": "lamps", "objects": [o.name], "bulbs": len(positions),
            "positions": positions, "faces": len(F)}


def _car_lights(api, params, macro_id, col, head):
    cars = api.resolve_objects("macro/" + params["car_macro"])
    objs = []
    for car in cars:
        kind = str(car.get("lm_vehicle_kind") or "sedan")
        w, l, clr, bh = _CAR_DIMS.get(kind, _CAR_DIMS["sedan"])
        d = float(car.get("lm_heading_y") or 1.0)
        d = 1.0 if d >= 0.0 else -1.0
        w2 = w * 1.22
        zc = 0.10 + (clr + bh * (0.72 if head else 0.66)) * 1.18
        if head:
            yc = d * ((l / 2.0 + 0.04) * 1.22)
            dep = 0.16
        else:
            yc = d * (-(l / 2.0 + 0.03) * 1.22)
            dep = 0.14
        V, F = [], []
        for sx in (-1.0, 1.0):
            api.append_box(V, F, (sx * w2 * 0.30, yc, zc), (w2 * 0.24, dep, 0.19))
        idx = car.name.rsplit("_", 1)[-1]
        o = api.mesh_object_from_pydata("%s_%s" % (macro_id, idx), V, F, col, macro_id=macro_id)
        o.parent = car
        o.matrix_parent_inverse.identity()
        o.location = (0.0, 0.0, 0.0)
        o["lm_car"] = car.name
        o["lm_light"] = "head" if head else "tail"
        objs.append(o.name)
    api.update()
    return {"part": "headlights" if head else "taillights", "objects": objs,
            "cars": len(objs), "faces": len(objs) * 12}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_night_glow", macro_id=macro_id)
    part = params["part"]
    col = params["collection"]
    if part == "lamps":
        return _lamps(api, params, macro_id, col)
    if part in ("headlights", "taillights"):
        return _car_lights(api, params, macro_id, col, part == "headlights")
    panels = params.get("panels") or []
    V, F = [], []
    for pn in panels:
        api.append_box(V, F, pn["center"], pn["size"])
    objs = []
    if F:
        objs.append(api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id).name)
    api.update()
    return {"part": "signs", "objects": objs, "panels": len(panels), "faces": len(F)}
