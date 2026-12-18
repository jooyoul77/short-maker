"""Stage 1 — canyon_plaza: one side of the canyon street level.

Raised forecourt slab with steps down to the sidewalk, planter boxes with layered
broadleaf trees, benches, a two-storey arcade podium (mass + canopy + columns) for
every building slot on that side (side=-1 left / side=+1 right), plus optional
protruding shopfront sign boxes on the 1F/2F arcade face (v2).
"""
import math
import random

BLOCK = {
    "id": "s1.canyon_plaza",
    "stage": 1,
    "version": "2.0.0",
    "summary": "협곡 좌/우 1층 광장·포디움: 단차 광장 슬래브·계단·화단·가로수·벤치 + 건물 슬롯별 2층 포디움 아케이드(매스·캐노피·기둥) + 1~2층 상가 간판 박스 돌출",
    "params_schema": {
        "type": "object",
        "properties": {
            "side": {"type": "integer", "enum": [-1, 1], "default": 1},
            "y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": -170.0},
            "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 270.0},
            "x_sidewalk": {"type": "number", "minimum": 1.0, "maximum": 100.0, "default": 21.5},
            "x_front": {"type": "number", "minimum": 1.0, "maximum": 150.0, "default": 29.0},
            "x_back": {"type": "number", "minimum": 1.0, "maximum": 200.0, "default": 55.0},
            "z_top": {"type": "number", "minimum": 0.0, "maximum": 10.0, "default": 1.0},
            "podium_h": {"type": "number", "minimum": 2.0, "maximum": 40.0, "default": 13.2},
            "slots": {"type": "array", "minItems": 0, "maxItems": 12,
                      "items": {"type": "object", "properties": {"y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0},
                                                                  "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0}},
                                "required": ["y0", "y1"], "additionalProperties": False}, "default": []},
            "col_spacing": {"type": "number", "minimum": 2.0, "maximum": 30.0, "default": 6.5},
            "tree_spacing": {"type": "number", "minimum": 5.0, "maximum": 80.0, "default": 15.0},
            "step_spacing": {"type": "number", "minimum": 5.0, "maximum": 120.0, "default": 26.0},
            "sign_boxes": {"type": "integer", "minimum": 0, "maximum": 3, "default": 0},
            "collection": {"type": "string", "default": "LM_Plaza", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 5101},
        },
        "required": ["side"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 60,
}


def _blob(V, F, cx, cy, cz, rx, ry, rz, rng, segs=7, rings=4):
    base = len(V)
    V.append((cx + rng.uniform(-0.12, 0.12) * rx, cy + rng.uniform(-0.12, 0.12) * ry, cz - rz))
    for j in range(1, rings):
        lat = -math.pi / 2.0 + math.pi * j / rings
        cl, sl = math.cos(lat), math.sin(lat)
        for i in range(segs):
            a = 2.0 * math.pi * (i + 0.5 * (j % 2)) / segs
            jit = rng.uniform(0.84, 1.18)
            V.append((cx + rx * cl * math.cos(a) * jit, cy + ry * cl * math.sin(a) * jit,
                      cz + rz * sl * rng.uniform(0.90, 1.10)))
    top = len(V)
    V.append((cx + rng.uniform(-0.10, 0.10) * rx, cy + rng.uniform(-0.10, 0.10) * ry, cz + rz))
    for i in range(segs):
        F.append((base, base + 1 + (i + 1) % segs, base + 1 + i))
    for j in range(rings - 2):
        r0, r1 = base + 1 + j * segs, base + 1 + (j + 1) * segs
        for i in range(segs):
            i2 = (i + 1) % segs
            F.append((r0 + i, r0 + i2, r1 + i2, r1 + i))
    rl = base + 1 + (rings - 2) * segs
    for i in range(segs):
        F.append((rl + i, rl + (i + 1) % segs, top))


def _tree(api, V, F, x, y, z0, h, r, rng):
    th = h * 0.40
    api.append_cylinder(V, F, (x, y, z0), max(0.14, r * 0.16), th, segs=6, top_radius=r * 0.085)
    for sgn in (-1.0, 1.0):
        api.append_cylinder(V, F, (x + sgn * r * 0.16, y + sgn * r * 0.10, z0 + th * 0.72),
                            max(0.08, r * 0.065), (h - th) * 0.52, segs=5, top_radius=r * 0.035)
    for i in range(5):
        a = 2.0 * math.pi * i / 5.0 + rng.uniform(-0.45, 0.45)
        rr = r * rng.uniform(0.52, 0.76)
        dd = r * (0.58 if i else 0.0)
        _blob(V, F, x + math.cos(a) * dd * 0.8, y + math.sin(a) * dd * 0.8,
              z0 + th + (h - th) * rng.uniform(0.32, 0.60), rr, rr * rng.uniform(0.85, 1.10),
              rr * rng.uniform(0.78, 1.02), rng)
    _blob(V, F, x + rng.uniform(-0.2, 0.2) * r, y + rng.uniform(-0.2, 0.2) * r,
          z0 + th + (h - th) * 0.78, r * 0.70, r * 0.70, r * 0.84, rng)


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_plaza", macro_id=macro_id)
    sd = int(params["side"])
    y0, y1 = float(params["y0"]), float(params["y1"])
    xs, xf, xb = float(params["x_sidewalk"]), float(params["x_front"]), float(params["x_back"])
    zt, ph = float(params["z_top"]), float(params["podium_h"])
    col = params["collection"]
    rng = random.Random(int(params["seed"]))
    Vs, Fs, Vt, Ft, Vp, Fp, Vsg, Fsg = [], [], [], [], [], [], [], []

    # raised forecourt slab (sidewalk edge -> under the tower front)
    xa, xb2 = sd * xs, sd * (xf + 0.6)
    api.append_box(Vs, Fs, ((xa + xb2) / 2.0, (y0 + y1) / 2.0, zt / 2.0), (abs(xb2 - xa), y1 - y0, zt))

    # steps down to the sidewalk
    ss = float(params["step_spacing"])
    n_st = max(1, int((y1 - y0) // ss))
    for i in range(n_st):
        yc = y0 + (i + 0.5) * (y1 - y0) / n_st
        for k in range(2):
            h = zt * (2 - k) / 3.0
            api.append_box(Vs, Fs, (sd * (xs - (k + 0.5) * 0.55), yc, h / 2.0), (0.55, 5.2, h))

    # planters + trees along the plaza edge, benches behind them
    sp = float(params["tree_spacing"])
    n_tr = max(1, int((y1 - y0) // sp))
    px = sd * (xs + 1.9)
    for i in range(n_tr):
        yc = y0 + (i + 0.5) * (y1 - y0) / n_tr
        api.append_box(Vs, Fs, (px, yc, zt + 0.32), (2.1, 6.2, 0.64))
        _tree(api, Vt, Ft, px, yc, zt + 0.64, 7.8, 2.45, rng)
    nb = max(1, n_tr // 2)
    for i in range(nb):
        yc = y0 + (i + 0.5) * (y1 - y0) / nb + 6.8
        if yc < y1 - 3.0:
            api.append_box(Vs, Fs, (sd * (xs + 4.6), yc, zt + 0.25), (2.4, 1.0, 0.5))

    # arcade podium per building slot
    cs = float(params["col_spacing"])
    cw = 7.6
    nsg = int(params["sign_boxes"])
    xin = sd * (xf - cw + 0.30)               # arcade front plane (toward the street)
    xout = -sd                                  # outward (street) direction
    for si, sl in enumerate(params["slots"]):
        a, b = float(sl["y0"]) - 1.2, float(sl["y1"]) + 1.2
        api.append_box(Vp, Fp, (sd * (xf + xb) / 2.0, (a + b) / 2.0, zt + ph / 2.0), (xb - xf, b - a, ph))
        cx0, cx1 = sd * (xf - cw + 0.4), sd * (xf + 0.6)
        api.append_box(Vp, Fp, ((cx0 + cx1) / 2.0, (a + b) / 2.0, zt + ph - 0.45),
                       (abs(cx1 - cx0), b - a + 1.6, 0.9))
        xcol = sd * (xf - cw + 1.0)
        ncol = max(2, int(round((b - a) / cs)) + 1)
        for i in range(ncol):
            yy = a + 1.0 + i * (b - a - 2.0) / (ncol - 1)
            api.append_box(Vp, Fp, (xcol, yy, zt + (ph - 0.9) / 2.0), (0.9, 0.9, ph - 0.9))
        # podium roof garden: planters + trees along the terrace front edge
        ng = max(1, int((b - a) // 8.0))
        for i in range(ng):
            yy = a + (i + 0.5) * (b - a) / ng
            api.append_box(Vp, Fp, (sd * (xf - 1.7), yy, zt + ph + 0.35), (1.9, 3.4, 0.70))
            _tree(api, Vt, Ft, sd * (xf - 1.7), yy, zt + ph + 0.70, 4.8, 1.45, rng)
        # 1F/2F shopfront sign boxes (fascia band + vertical blade sign)
        if nsg > 0 and (b - a) > 10.0:
            L = b - a
            sw1, sh1, dp = min(7.2, L * 0.34), 1.20, 0.55
            yc = a + L * (0.30 if si % 2 == 0 else 0.70)
            api.append_box(Vsg, Fsg, (xin + xout * dp * 0.30, yc, zt + 4.9), (dp, sw1, sh1))
            api.append_box(Vsg, Fsg, (xin + xout * (dp * 0.30 + 0.09), yc, zt + 4.9),
                           (dp + 0.18, sw1 * 0.84, sh1 * 0.64))
            if nsg >= 2:
                sw2, sh2 = min(4.8, L * 0.23), 1.0
                yc2 = a + L * (0.72 if si % 2 == 0 else 0.28)
                api.append_box(Vsg, Fsg, (xin + xout * dp * 0.28, yc2, zt + 7.6), (dp * 0.9, sw2, sh2))
                api.append_box(Vsg, Fsg, (xin + xout * (dp * 0.28 + 0.09), yc2, zt + 7.6),
                               (dp * 0.9 + 0.16, sw2 * 0.84, sh2 * 0.64))
            if nsg >= 3:
                by = b - 2.2
                api.append_box(Vsg, Fsg, (sd * (xf - cw + 0.9), by, zt + 6.4), (0.55, 1.15, 3.4))
                api.append_box(Vsg, Fsg, (sd * (xf - cw + 0.55), by, zt + 6.4), (0.30, 0.72, 2.9))

    objs = []
    if Fs:
        objs.append(api.mesh_object_from_pydata(macro_id + "_plaza", Vs, Fs, col, macro_id=macro_id).name)
    if Ft:
        objs.append(api.mesh_object_from_pydata(macro_id + "_trees", Vt, Ft, col, macro_id=macro_id, smooth=True).name)
    if Fp:
        objs.append(api.mesh_object_from_pydata(macro_id + "_podium", Vp, Fp, col, macro_id=macro_id).name)
    if Fsg:
        objs.append(api.mesh_object_from_pydata(macro_id + "_signs", Vsg, Fsg, col, macro_id=macro_id).name)
    api.update()
    return {"side": sd, "objects": objs, "slots": len(params["slots"]),
            "faces": [len(Fs), len(Ft), len(Fp)], "sign_faces": len(Fsg),
            "plaza_top": zt, "podium_top": round(zt + ph, 2)}
