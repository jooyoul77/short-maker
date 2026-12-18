"""Stage 1 — canyon_street: stylised Yeouido canyon avenue in six build parts.

part = road | median | crosswalk | sidewalk | lamps | cars  (one command = one part)
Pure clay geometry (no textures): multi-lane road + lane marks & stop lines, raised
median with trees, zebra crosswalks, kerbed sidewalks with street trees, street
lamps and a handful of simple clay cars.
"""
import math
import random

BLOCK = {
    "id": "s1.canyon_street",
    "stage": 1,
    "version": "1.0.0",
    "summary": "여의도 협곡 거리(part 별 조립): 왕복 다차선 도로·차선/정지선, 중앙분리대(가로수), 횡단보도, 보도·가로수, 가로등, 클레이 차량",
    "params_schema": {
        "type": "object",
        "properties": {
            "part": {"type": "string", "enum": ["road", "median", "crosswalk", "sidewalk", "lamps", "cars"], "default": "road"},
            "y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": -170.0},
            "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 270.0},
            "road_half": {"type": "number", "minimum": 4.0, "maximum": 60.0, "default": 15.0},
            "median_half": {"type": "number", "minimum": 0.5, "maximum": 12.0, "default": 3.0},
            "lane_width": {"type": "number", "minimum": 1.5, "maximum": 6.0, "default": 3.0},
            "sidewalk_w": {"type": "number", "minimum": 1.0, "maximum": 30.0, "default": 6.5},
            "sidewalk_h": {"type": "number", "minimum": 0.05, "maximum": 1.5, "default": 0.22},
            "crosswalks": {"type": "array", "items": {"type": "number", "minimum": -1000.0, "maximum": 1000.0},
                           "maxItems": 8, "default": [-96.0, 12.0, 130.0]},
            "crosswalk_w": {"type": "number", "minimum": 2.0, "maximum": 20.0, "default": 7.0},
            "median_gap": {"type": "number", "minimum": 0.0, "maximum": 30.0, "default": 5.0},
            "tree_spacing": {"type": "number", "minimum": 4.0, "maximum": 80.0, "default": 13.0},
            "lamp_spacing": {"type": "number", "minimum": 6.0, "maximum": 120.0, "default": 26.0},
            "car_count": {"type": "integer", "minimum": 0, "maximum": 60, "default": 14},
            "collection": {"type": "string", "default": "LM_Street", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4201},
        },
        "required": ["part"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 40,
}


def _tree(api, V, F, x, y, z0, h, r, tiers=3, segs=7):
    api.append_cylinder(V, F, (x, y, z0), max(0.12, r * 0.12), h * 0.30, segs=6)
    for i in range(tiers):
        rr = r * (1.0 - 0.24 * i)
        zb = z0 + h * 0.22 + i * h * 0.24
        api.append_cylinder(V, F, (x, y, zb), rr, h * 0.34, segs=segs, top_radius=rr * 0.28)


def _median_spans(y0, y1, crosswalks, cw, gap):
    cuts = sorted((cy - cw / 2.0 - gap, cy + cw / 2.0 + gap) for cy in crosswalks)
    spans, cur = [], y0
    for a, b in cuts:
        if a > cur:
            spans.append((cur, min(a, y1)))
        cur = max(cur, b)
    if cur < y1:
        spans.append((cur, y1))
    return [(a, b) for a, b in spans if b - a > 1.0]


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_street", macro_id=macro_id)
    part = params["part"]
    y0, y1 = float(params["y0"]), float(params["y1"])
    rh = float(params["road_half"])
    mh = float(params["median_half"])
    lw = float(params["lane_width"])
    sw = float(params["sidewalk_w"])
    sh = float(params["sidewalk_h"])
    cws = [float(v) for v in params["crosswalks"]]
    cw_w = float(params["crosswalk_w"])
    col = params["collection"]
    rng = random.Random(int(params["seed"]))
    objs, faces = [], 0

    if part == "road":
        Vr, Fr, Vm, Fm = [], [], [], []
        api.append_box(Vr, Fr, (0.0, (y0 + y1) / 2.0, 0.05), (2.0 * rh, y1 - y0, 0.10))
        zt = 0.10
        for sgn in (-1.0, 1.0):
            api.append_box(Vm, Fm, (sgn * (mh + 0.55), (y0 + y1) / 2.0, zt + 0.14), (0.48, y1 - y0, 0.28))
            api.append_box(Vm, Fm, (sgn * (rh - 0.65), (y0 + y1) / 2.0, zt + 0.14), (0.48, y1 - y0, 0.28))
            k = 1
            while mh + k * lw < rh - 0.9:
                x = sgn * (mh + k * lw)
                y = y0 + 2.0
                while y < y1 - 4.0:
                    api.append_box(Vm, Fm, (x, y + 2.2, zt + 0.14), (0.50, 4.4, 0.28))
                    y += 9.5
                k += 1
            for cy in cws:
                ys = cy - cw_w / 2.0 - 1.1
                api.append_box(Vm, Fm, (sgn * (mh + (rh - mh) / 2.0), ys, zt + 0.15), (rh - mh - 0.9, 1.2, 0.30))
        o1 = api.mesh_object_from_pydata(macro_id, Vr, Fr, col, macro_id=macro_id)
        o2 = api.mesh_object_from_pydata(macro_id + "_marks", Vm, Fm, col, macro_id=macro_id)
        objs, faces = [o1.name, o2.name], len(Fr) + len(Fm)

    elif part == "median":
        Vm, Fm, Vt, Ft = [], [], [], []
        sp = float(params["tree_spacing"])
        for a, b in _median_spans(y0, y1, cws, cw_w, float(params["median_gap"])):
            L = b - a
            api.append_box(Vm, Fm, (0.0, (a + b) / 2.0, 0.30), (2.0 * mh, L, 0.60))
            api.append_box(Vm, Fm, (0.0, (a + b) / 2.0, 0.65), (2.0 * mh - 0.7, L - 0.7, 0.14))
            n = max(1, int(L // sp))
            for i in range(n):
                _tree(api, Vt, Ft, 0.0, a + (i + 0.5) * L / n, 0.72, 7.6, 2.3)
        o1 = api.mesh_object_from_pydata(macro_id, Vm, Fm, col, macro_id=macro_id)
        o2 = api.mesh_object_from_pydata(macro_id + "_trees", Vt, Ft, col, macro_id=macro_id, smooth=True)
        objs, faces = [o1.name, o2.name], len(Fm) + len(Ft)

    elif part == "crosswalk":
        Vx, Fx = [], []
        x_lo, x_hi = -(rh - 0.8), rh - 0.8
        n = max(6, int((x_hi - x_lo) / 2.0))
        for cy in cws:
            for i in range(n):
                x = x_lo + (i + 0.5) * (x_hi - x_lo) / n
                api.append_box(Vx, Fx, (x, cy, 0.35), (1.15, cw_w, 0.50))
        o1 = api.mesh_object_from_pydata(macro_id, Vx, Fx, col, macro_id=macro_id)
        objs, faces = [o1.name], len(Fx)

    elif part == "sidewalk":
        Vs, Fs, Vt, Ft = [], [], [], []
        sp = float(params["tree_spacing"]) * 2.0
        for sgn in (-1.0, 1.0):
            api.append_box(Vs, Fs, (sgn * (rh + sw / 2.0), (y0 + y1) / 2.0, sh / 2.0), (sw, y1 - y0, sh))
            api.append_box(Vs, Fs, (sgn * (rh + 0.22), (y0 + y1) / 2.0, (sh + 0.12) / 2.0),
                           (0.44, y1 - y0, sh + 0.12))
            n = max(1, int((y1 - y0) // sp))
            for i in range(n):
                y = y0 + (i + 0.5) * (y1 - y0) / n
                tx = sgn * (rh + 2.1)
                api.append_box(Vs, Fs, (tx, y, sh + 0.16), (1.8, 1.8, 0.32))
                _tree(api, Vt, Ft, tx, y, sh + 0.32, 6.2, 1.85)
        o1 = api.mesh_object_from_pydata(macro_id, Vs, Fs, col, macro_id=macro_id)
        o2 = api.mesh_object_from_pydata(macro_id + "_trees", Vt, Ft, col, macro_id=macro_id, smooth=True)
        objs, faces = [o1.name, o2.name], len(Fs) + len(Ft)

    elif part == "lamps":
        Vl, Fl = [], []
        sp = float(params["lamp_spacing"])
        n = max(1, int((y1 - y0) // sp))
        for sgn in (-1.0, 1.0):
            for i in range(n):
                y = y0 + (i + 0.5) * (y1 - y0) / n
                bx = sgn * (rh + 0.55)
                api.append_cylinder(Vl, Fl, (bx, y, sh), 0.16, 9.6, segs=6)
                api.append_box(Vl, Fl, (sgn * (rh + 0.55 - 1.45), y, sh + 9.35), (2.9, 0.22, 0.22))
                api.append_box(Vl, Fl, (sgn * (rh - 1.75), y, sh + 9.18), (1.0, 0.55, 0.24))
        o1 = api.mesh_object_from_pydata(macro_id, Vl, Fl, col, macro_id=macro_id)
        objs, faces = [o1.name], len(Fl)

    else:  # cars
        Vc, Fc = [], []
        lanes, k = [], 0
        while mh + (k + 0.5) * lw < rh - 0.6:
            lanes.append(mh + (k + 0.5) * lw)
            k += 1
        for i in range(int(params["car_count"])):
            sgn = -1.0 if (i % 2 == 0) else 1.0
            lx = sgn * rng.choice(lanes)
            y = rng.uniform(y0 + 14.0, y1 - 14.0)
            kind = rng.choice(["sedan", "sedan", "suv", "van", "bus"])
            if kind == "bus":
                w, l, h, cab = 2.55, 11.5, 3.0, None
            elif kind == "van":
                w, l, h, cab = 2.15, 5.8, 2.1, None
            elif kind == "suv":
                w, l, h, cab = 2.05, 5.0, 1.05, (1.85, 2.8, 0.76)
            else:
                w, l, h, cab = 1.95, 4.8, 0.78, (1.72, 2.4, 0.66)
            api.append_box(Vc, Fc, (lx, y, 0.10 + h / 2.0), (w, l, h))
            if cab:
                api.append_box(Vc, Fc, (lx, y - 0.15, 0.10 + h + cab[2] / 2.0), cab)
        o1 = api.mesh_object_from_pydata(macro_id, Vc, Fc, col, macro_id=macro_id)
        objs, faces = [o1.name], len(Fc)

    api.update()
    return {"part": part, "objects": objs, "faces": faces,
            "road_width": 2.0 * rh, "median_width": 2.0 * mh, "crosswalks": len(cws)}
