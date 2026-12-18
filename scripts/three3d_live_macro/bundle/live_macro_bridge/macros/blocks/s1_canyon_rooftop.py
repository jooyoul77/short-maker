"""Stage 1 — canyon_rooftop: rooftop dressing for one canyon tower.

Roof deck + parapet wall, stair/lift bulkhead, HVAC boxes with fan cylinders,
optional water tank on legs, and an optional helipad (disc + rim + raised H).
All parts are clay geometry so the silhouette and shadows read from above.
"""
import math
import random

BLOCK = {
    "id": "s1.canyon_rooftop",
    "stage": 1,
    "version": "1.0.0",
    "summary": "옥상 파라펫·기계실(벌크헤드)·HVAC(팬 원통)·물탱크·헬리패드(원판+림+H)를 한 동 옥상에 seed 기반 배치",
    "params_schema": {
        "type": "object",
        "properties": {
            "center": {"type": "array", "items": {"type": "number", "minimum": -1000.0, "maximum": 1000.0},
                       "minItems": 2, "maxItems": 2},
            "size": {"type": "array", "items": {"type": "number", "minimum": 4.0, "maximum": 200.0},
                     "minItems": 2, "maxItems": 2},
            "z": {"type": "number", "minimum": 5.0, "maximum": 600.0},
            "parapet_h": {"type": "number", "minimum": 0.2, "maximum": 10.0, "default": 2.2},
            "parapet_t": {"type": "number", "minimum": 0.2, "maximum": 3.0, "default": 0.8},
            "deck_t": {"type": "number", "minimum": 0.05, "maximum": 2.0, "default": 0.5},
            "hvac_count": {"type": "integer", "minimum": 0, "maximum": 5, "default": 2},
            "bulkhead": {"type": "boolean", "default": True},
            "tank": {"type": "boolean", "default": False},
            "helipad": {"type": "boolean", "default": False},
            "pad_radius": {"type": "number", "minimum": 3.0, "maximum": 14.0, "default": 5.5},
            "pad_shift": {"type": "array", "items": {"type": "number", "minimum": -20.0, "maximum": 20.0},
                          "minItems": 2, "maxItems": 2, "default": [0.0, 0.0]},
            "collection": {"type": "string", "default": "LM_Roofs", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 7201},
        },
        "required": ["center", "size", "z"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 40,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_rooftop", macro_id=macro_id)
    cx, cy = float(params["center"][0]), float(params["center"][1])
    sx, sy = float(params["size"][0]), float(params["size"][1])
    z = float(params["z"])
    ph, pt, dt = float(params["parapet_h"]), float(params["parapet_t"]), float(params["deck_t"])
    col = params["collection"]
    rng = random.Random(int(params["seed"]) + int(abs(cx) * 7 + abs(cy) * 13))
    V, F, Vh, Fh = [], [], [], []
    zd = z + dt

    # roof deck + parapet ring (with coping)
    api.append_box(V, F, (cx, cy, z + dt / 2.0), (sx - 2.0 * pt, sy - 2.0 * pt, dt))
    for sy_ in (-1.0, 1.0):
        api.append_box(V, F, (cx, cy + sy_ * (sy / 2.0 - pt / 2.0), zd + ph / 2.0), (sx, pt, ph))
        api.append_box(V, F, (cx, cy + sy_ * (sy / 2.0 - pt / 2.0), zd + ph + 0.12), (sx + 0.25, pt + 0.25, 0.24))
    for sx_ in (-1.0, 1.0):
        api.append_box(V, F, (cx + sx_ * (sx / 2.0 - pt / 2.0), cy, zd + ph / 2.0), (pt, sy - 2.0 * pt, ph))
        api.append_box(V, F, (cx + sx_ * (sx / 2.0 - pt / 2.0), cy, zd + ph + 0.12), (pt + 0.25, sy - 2.0 * pt, 0.24))

    ux, uy = sx / 2.0 - pt - 1.3, sy / 2.0 - pt - 1.3
    heli = bool(params["helipad"])
    R = float(params["pad_radius"])
    pcx, pcy = cx + float(params["pad_shift"][0]), cy + (sy * 0.06 if heli else 0.0) + float(params["pad_shift"][1])
    px_off, py_off = pcx - cx, pcy - cy

    cand = []
    for fx in (-0.64, 0.0, 0.64):
        for fy in (-0.64, -0.24, 0.24, 0.64):
            px, py = fx * max(0.0, ux - 1.5), fy * max(0.0, uy - 1.5)
            if heli and math.hypot(px - px_off, py - py_off) < R + 7.5:
                continue
            cand.append((px, py))
    if heli:
        cand.sort(key=lambda q: -math.hypot(q[0] - px_off, q[1] - py_off))
    else:
        cand.sort(key=lambda q: -(q[0] * q[0] + q[1] * q[1]) * rng.uniform(0.85, 1.15))
    rng.shuffle(cand[:2])

    n_bulk = 0
    if params["bulkhead"] and cand:
        bx, by = cand.pop(0)
        bw, bd, bh = 6.4, 5.0, 4.6
        api.append_box(V, F, (cx + bx, cy + by, zd + bh / 2.0), (bw, bd, bh))
        api.append_box(V, F, (cx + bx, cy + by, zd + bh + 0.2), (bw + 0.5, bd + 0.5, 0.4))
        api.append_box(V, F, (cx + bx + bw * 0.5 + 0.4, cy + by, zd + 1.3), (0.8, 1.6, 2.6))
        n_bulk = 1

    n_hvac = 0
    for _ in range(int(params["hvac_count"])):
        if not cand:
            break
        px, py = cand.pop(0)
        w, d, h = rng.uniform(3.4, 4.4), rng.uniform(2.6, 3.6), rng.uniform(1.9, 2.6)
        api.append_box(V, F, (cx + px, cy + py, zd + h / 2.0), (w, d, h))
        api.append_box(V, F, (cx + px, cy + py, zd + h + 0.06), (w * 0.86, d * 0.86, 0.12))
        api.append_cylinder(V, F, (cx + px, cy + py, zd + h + 0.12), min(w, d) * 0.34, 0.40, segs=14)
        api.append_box(V, F, (cx + px, cy + py - d * 0.5 - 0.12, zd + h * 0.45), (w * 0.7, 0.25, h * 0.55))
        n_hvac += 1

    n_tank = 0
    if params["tank"] and cand:
        px, py = cand.pop(0)
        tx, ty, tr, leg = cx + px, cy + py, 2.2, 1.9
        for lx, ly in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            api.append_box(V, F, (tx + lx * tr * 0.62, ty + ly * tr * 0.62, zd + leg / 2.0), (0.45, 0.45, leg))
        api.append_cylinder(V, F, (tx, ty, zd + leg), tr, 3.4, segs=14)
        api.append_cylinder(V, F, (tx, ty, zd + leg + 3.4), tr * 1.08, 1.3, segs=14, top_radius=0.0)
        n_tank = 1

    if heli:
        base = zd + 0.02
        api.append_cylinder(Vh, Fh, (pcx, pcy, base), R + 1.1, 0.5, segs=40)
        api.append_cylinder(Vh, Fh, (pcx, pcy, base + 0.5), R, 0.75, segs=40)
        top = base + 1.25
        nrim = 28
        for i in range(nrim):
            a = 2.0 * math.pi * i / nrim
            api.append_box(Vh, Fh, (pcx + math.cos(a) * (R - 0.45), pcy + math.sin(a) * (R - 0.45), top + 0.14),
                           (2.0 * math.pi * (R - 0.45) / nrim * 0.92, 0.6, 0.28), rot_z=a + math.pi / 2.0)
        hw, hb, hh = 1.0, 4.9, 0.42
        api.append_box(Vh, Fh, (pcx - 1.55, pcy, top + hh / 2.0), (hw, hb, hh))
        api.append_box(Vh, Fh, (pcx + 1.55, pcy, top + hh / 2.0), (hw, hb, hh))
        api.append_box(Vh, Fh, (pcx, pcy, top + hh / 2.0), (4.1, hw, hh))

    objs = []
    if F:
        objs.append(api.mesh_object_from_pydata(macro_id + "_roof", V, F, col, macro_id=macro_id).name)
    if Fh:
        objs.append(api.mesh_object_from_pydata(macro_id + "_helipad", Vh, Fh, col, macro_id=macro_id).name)
    api.update()
    return {"objects": objs, "bulkheads": n_bulk, "hvacs": n_hvac, "tanks": n_tank,
            "helipad": heli, "pad_center": [round(pcx, 2), round(pcy, 2), round(zd + 1.25, 2)],
            "roof_z": z, "faces": len(F) + len(Fh)}
