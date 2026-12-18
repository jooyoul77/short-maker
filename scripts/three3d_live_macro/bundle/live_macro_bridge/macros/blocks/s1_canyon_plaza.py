"""Stage 1 — canyon_plaza: one side of the canyon street level.

Raised forecourt slab with steps down to the sidewalk, planter boxes with trees,
benches, and a two-storey arcade podium (mass + canopy + columns) for every
building slot on that side (side=-1 left / side=+1 right).
"""
import math

BLOCK = {
    "id": "s1.canyon_plaza",
    "stage": 1,
    "version": "1.0.0",
    "summary": "협곡 좌/우 1층 광장·포디움: 단차 광장 슬래브·계단·화단·가로수·벤치 + 건물 슬롯별 2층 포디움 아케이드(매스·캐노피·기둥)",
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
                      "items": {"type": "object",
                                "properties": {"y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0},
                                               "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0}},
                                "required": ["y0", "y1"], "additionalProperties": False},
                      "default": []},
            "col_spacing": {"type": "number", "minimum": 2.0, "maximum": 30.0, "default": 6.5},
            "tree_spacing": {"type": "number", "minimum": 5.0, "maximum": 80.0, "default": 15.0},
            "step_spacing": {"type": "number", "minimum": 5.0, "maximum": 120.0, "default": 26.0},
            "collection": {"type": "string", "default": "LM_Plaza", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 5101},
        },
        "required": ["side"],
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


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_plaza", macro_id=macro_id)
    sd = int(params["side"])
    y0, y1 = float(params["y0"]), float(params["y1"])
    xs, xf, xb = float(params["x_sidewalk"]), float(params["x_front"]), float(params["x_back"])
    zt, ph = float(params["z_top"]), float(params["podium_h"])
    col = params["collection"]
    Vs, Fs, Vt, Ft, Vp, Fp = [], [], [], [], [], []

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
        _tree(api, Vt, Ft, px, yc, zt + 0.64, 7.8, 2.45)
    nb = max(1, n_tr // 2)
    for i in range(nb):
        yc = y0 + (i + 0.5) * (y1 - y0) / nb + 6.8
        if yc < y1 - 3.0:
            api.append_box(Vs, Fs, (sd * (xs + 4.6), yc, zt + 0.25), (2.4, 1.0, 0.5))

    # arcade podium per building slot
    cs = float(params["col_spacing"])
    for sl in params["slots"]:
        a, b = float(sl["y0"]) - 1.2, float(sl["y1"]) + 1.2
        api.append_box(Vp, Fp, (sd * (xf + xb) / 2.0, (a + b) / 2.0, zt + ph / 2.0), (xb - xf, b - a, ph))
        cw = 7.6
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
            _tree(api, Vt, Ft, sd * (xf - 1.7), yy, zt + ph + 0.70, 4.8, 1.45)

    objs = []
    if Fs:
        objs.append(api.mesh_object_from_pydata(macro_id + "_plaza", Vs, Fs, col, macro_id=macro_id).name)
    if Ft:
        objs.append(api.mesh_object_from_pydata(macro_id + "_trees", Vt, Ft, col, macro_id=macro_id, smooth=True).name)
    if Fp:
        objs.append(api.mesh_object_from_pydata(macro_id + "_podium", Vp, Fp, col, macro_id=macro_id).name)
    api.update()
    return {"side": sd, "objects": objs, "slots": len(params["slots"]),
            "faces": [len(Fs), len(Ft), len(Fp)], "plaza_top": zt, "podium_top": round(zt + ph, 2)}
