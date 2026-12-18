"""Stage 1 - canyon_day_details: Yeouido street furniture + flat road paint (no emission).
part = markings | markings_yellow | signals | lamp_heads | trees_median | trees_sidewalk | flatten
(dashes 3 m/5 m, edge lines, stop bars, arrows, hatching; 4-lens signals; ginkgo trees; flatten clay boxes)."""
import math
import random

try:
    import bpy
except Exception:  # noqa: BLE001
    bpy = None

BLOCK = {
    "id": "s1.canyon_day_details",
    "stage": 1,
    "version": "1.0.0",
    "summary": "여의도 주간 가로 디테일: 평평한 도로 도색(황색 중앙선·흰 점선 3m/5m·가장자리선·정지선·방향 화살표·사선), 4구 신호등·보행자 신호, 가로등 LED 헤드, 은행나무 수관, 클레이 표시 납작화",
    "params_schema": {
        "type": "object",
        "properties": {
            "part": {"type": "string", "enum": ["markings", "markings_yellow", "signals", "lamp_heads", "trees_median", "trees_sidewalk", "flatten"], "default": "markings"},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4501},
            "y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": -170.0},
            "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 360.0},
            "road_half": {"type": "number", "minimum": 4.0, "maximum": 60.0, "default": 15.0},
            "median_half": {"type": "number", "minimum": 0.5, "maximum": 20.0, "default": 3.0},
            "lane_width": {"type": "number", "minimum": 2.0, "maximum": 6.0, "default": 3.0},
            "sidewalk_h": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.22},
            "crosswalks": {"type": "array", "maxItems": 12, "items": {"type": "number"}, "default": [-96.0, 12.0, 130.0, 258.0]},
            "crosswalk_w": {"type": "number", "minimum": 2.0, "maximum": 20.0, "default": 7.0},
            "median_gap": {"type": "number", "minimum": 0.0, "maximum": 30.0, "default": 5.0},
            "tree_spacing": {"type": "number", "minimum": 4.0, "maximum": 80.0, "default": 13.0},
            "lamp_spacing": {"type": "number", "minimum": 6.0, "maximum": 120.0, "default": 26.0},
            "dash_len": {"type": "number", "minimum": 0.5, "maximum": 10.0, "default": 3.0},
            "dash_gap": {"type": "number", "minimum": 0.5, "maximum": 20.0, "default": 5.0},
            "tree_h": {"type": "number", "minimum": 4.0, "maximum": 14.0, "default": 9.0},
            "remove_objects": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 80}, "default": []},
            "flatten_targets": {"type": "array", "maxItems": 8, "items": {"type": "string", "maxLength": 80}, "default": []},
            "collection": {"type": "string", "default": "LM_Street", "maxLength": 64},
        },
        "required": ["part"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 60,
}

PZ0, PZ1 = 0.10, 0.125  # paint layer on top of road (road top z = 0.10)


def _poly(V, F, pts, z0, z1):
    """Convex polygon prism (pts CCW)."""
    n, b = len(pts), len(V)
    for (x, y) in pts:
        V.append((x, y, z0))
    for (x, y) in pts:
        V.append((x, y, z1))
    F.append(tuple(range(b + n - 1, b - 1, -1)))
    F.append(tuple(range(b + n, b + 2 * n)))
    for i in range(n):
        j = (i + 1) % n
        F.append((b + i, b + j, b + n + j, b + n + i))


def _bar(api, V, F, x0, y0, x1, y1, w, z0=PZ0, z1=PZ1):
    """Paint bar from (x0,y0) to (x1,y1) with width w (rotated box)."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1e-4:
        return
    rot = math.atan2(dy, dx) - math.pi / 2.0
    api.append_box(V, F, ((x0 + x1) / 2.0, (y0 + y1) / 2.0, (z0 + z1) / 2.0), (w, L, z1 - z0), rot_z=rot)


def _head(V, F, x, y, dx, dy, wid, ln, z0=PZ0, z1=PZ1):
    """Arrow head triangle with base centred at (x,y) pointing along (dx,dy)."""
    L = math.hypot(dx, dy)
    dx, dy = dx / L, dy / L
    px, py = -dy, dx
    _poly(V, F, [(x + px * wid / 2.0, y + py * wid / 2.0), (x + dx * ln, y + dy * ln), (x - px * wid / 2.0, y - py * wid / 2.0)], z0, z1)


def _arrow(api, V, F, x, y, d, kind):
    """Lane arrow at lane centre x, base y, travel direction d (+1/-1). kind straight|left|right."""
    if kind == "straight":
        _bar(api, V, F, x, y, x, y + d * 3.6, 0.42)
        _head(V, F, x, y + d * 3.6, 0.0, d, 1.25, 1.5)
        return
    # turn: shaft 2.6 m then 45-degree bar, head at the end. left = -x when d=+1
    sgn = -1.0 if kind == "left" else 1.0
    sgn *= d
    _bar(api, V, F, x, y, x, y + d * 2.6, 0.42)
    ex, ey = x + sgn * 1.0, y + d * 3.6
    _bar(api, V, F, x, y + d * 2.6, ex, ey, 0.42)
    _head(V, F, ex, ey, sgn, d, 1.15, 1.3)


def _median_spans(y0, y1, crosswalks, cw, gap):
    cuts = sorted((cy - cw / 2.0 - gap, cy + cw / 2.0 + gap) for cy in crosswalks)
    spans, cur = [], y0
    for a, b in cuts:
        if a > cur:
            spans.append((cur, min(a, y1)))
        cur = max(cur, b)
    if cur < y1:
        spans.append((cur, y1))
    return spans


def _blob(V, F, cx, cy, cz, rx, ry, rz, rng, segs=8, rings=4):
    base = len(V)
    V.append((cx + rng.uniform(-0.1, 0.1) * rx, cy + rng.uniform(-0.1, 0.1) * ry, cz - rz))
    for j in range(1, rings):
        lat = -math.pi / 2.0 + math.pi * j / rings
        cl, sl = math.cos(lat), math.sin(lat)
        for i in range(segs):
            a = 2.0 * math.pi * (i + 0.5 * (j % 2)) / segs
            jit = rng.uniform(0.80, 1.22)
            V.append((cx + rx * cl * math.cos(a) * jit, cy + ry * cl * math.sin(a) * jit,
                      cz + rz * sl * rng.uniform(0.88, 1.12)))
    top = len(V)
    V.append((cx + rng.uniform(-0.1, 0.1) * rx, cy + rng.uniform(-0.1, 0.1) * ry, cz + rz))
    for i in range(segs):
        F.append((base, base + 1 + (i + 1) % segs, base + 1 + i))
    for j in range(rings - 2):
        r0, r1 = base + 1 + j * segs, base + 1 + (j + 1) * segs
        for i in range(segs):
            i2 = (i + 1) % segs
            F.append((r0 + i, r0 + i2, r1 + i2, r1 + i))
    rl = base + 1 + (rings - 2) * segs
    F.extend((rl + i, rl + (i + 1) % segs, top) for i in range(segs))


def _ginkgo(api, V, F, x, y, z0, h, rng):
    """Ginkgo silhouette: straight trunk, ascending limbs, 9-12 irregular clumps in a tall conical-oval crown."""
    th = h * 0.30
    api.append_cylinder(V, F, (x, y, z0), 0.24, h * 0.78, segs=6, top_radius=0.07)
    nl = 6
    for i in range(nl):
        a = 2.0 * math.pi * i / nl + rng.uniform(-0.4, 0.4)
        lz = th + (h - th) * (i / float(nl)) * 0.8
        api.append_cylinder(V, F, (x + math.cos(a) * 0.12, y + math.sin(a) * 0.12, z0 + lz), 0.07, 1.6,
                            segs=4, top_radius=0.03)
    nb = 11
    for i in range(nb):
        t = (i + rng.uniform(-0.3, 0.3)) / float(nb - 1)
        t = min(max(t, 0.0), 1.0)
        zc = th + 0.5 + (h - th - 0.5) * t
        spread = 2.1 * (1.0 - 0.72 * t) + 0.2           # wide low, narrow high (conical oval)
        a = rng.uniform(0.0, 2.0 * math.pi)
        d = spread * rng.uniform(0.25, 0.85)
        rb = rng.uniform(0.9, 1.5) * (1.0 - 0.45 * t)
        _blob(V, F, x + math.cos(a) * d, y + math.sin(a) * d, z0 + zc, rb * 1.05, rb * 1.05, rb * rng.uniform(0.8, 1.15), rng)
    _blob(V, F, x + rng.uniform(-0.2, 0.2), y + rng.uniform(-0.2, 0.2), z0 + h - 0.9, 0.75, 0.75, 1.0, rng)


def _remove(names):
    objs = [bpy.data.objects.get(n) for n in names] if bpy is not None else []
    for o in [o for o in objs if o is not None]:
        bpy.data.objects.remove(o, do_unlink=True)
    return [n for n, o in zip(names, objs) if o is not None]


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_day_details", macro_id=macro_id)
    part = params["part"]
    y0, y1 = float(params["y0"]), float(params["y1"])
    rh, mh, lw = float(params["road_half"]), float(params["median_half"]), float(params["lane_width"])
    sh = float(params["sidewalk_h"])
    cws = [float(v) for v in params["crosswalks"]]
    cw_w = float(params["crosswalk_w"])
    col = params["collection"]
    rng = random.Random(int(params["seed"]))
    removed = _remove(params.get("remove_objects") or [])
    objs, faces = [], 0
    nlanes = 0
    while mh + (nlanes + 1) * lw <= rh - 0.9:
        nlanes += 1

    if part == "markings_yellow":
        V, F = [], []
        for sgn in (-1.0, 1.0):
            for off in (0.28, 0.58):
                x = sgn * (mh + off)
                for a, b in _median_spans(y0, y1, cws, cw_w, float(params["median_gap"]) * 0.0 + 1.0):
                    _bar(api, V, F, x, a, x, b, 0.13)
        o = api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id)
        objs, faces = [o.name], len(F)
    elif part == "markings":
        V, F = [], []
        dl, dg = float(params["dash_len"]), float(params["dash_gap"])
        for sgn in (-1.0, 1.0):
            _bar(api, V, F, sgn * (rh - 0.45), y0, sgn * (rh - 0.45), y1, 0.16)   # edge line
            for k in range(1, nlanes):                                              # lane dashes
                x = sgn * (mh + k * lw)
                y = y0 + 1.0
                while y < y1 - dl:
                    skip = any(abs(y + dl / 2.0 - cy) < cw_w / 2.0 + 14.0 for cy in cws)
                    if not skip:
                        _bar(api, V, F, x, y, x, y + dl, 0.15)
                    y += dl + dg
            d = 1.0 if sgn > 0 else -1.0
            x_in, x_out = mh + 0.3, rh - 0.9
            for cy in cws:
                ys = cy - d * (cw_w / 2.0 + 1.6)                                    # stop bar on approach side
                _bar(api, V, F, sgn * (x_in + x_out) / 2.0, ys, sgn * (x_in + x_out) / 2.0, ys - d * 0.55, x_out - x_in)
                for k in range(nlanes):                                             # lane arrows
                    kind = "straight"
                    if k == 0:
                        kind = "left"
                    elif k == nlanes - 1:
                        kind = "right"
                    _arrow(api, V, F, sgn * (mh + (k + 0.5) * lw), ys - d * 14.0, d, kind)
                    if k == 1:
                        _arrow(api, V, F, sgn * (mh + (k + 0.5) * lw), ys - d * 26.0, d, "straight")
        for cy in cws:                                                              # safety-zone hatching in median gaps
            for side in (-1.0, 1.0):
                yb = cy + side * (cw_w / 2.0 + 1.8)
                for i in range(7):
                    yy = yb + side * i * 0.75
                    _bar(api, V, F, -1.7, yy, 1.7, yy + side * 1.7, 0.2)
        o = api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id)
        objs, faces = [o.name], len(F)
    elif part == "signals":
        Vp, Fp, Vr, Fr, Va, Fa, Vg, Fg = [], [], [], [], [], [], [], []
        for cy in cws:
            for sgn in (-1.0, 1.0):
                d = 1.0 if sgn > 0 else -1.0
                px = sgn * (rh + 1.3)
                py = cy + d * (cw_w / 2.0 + 1.8)           # far side of crosswalk, facing approach
                api.append_cylinder(Vp, Fp, (px, py, sh), 0.13, 6.0, segs=8, top_radius=0.1)
                api.append_box(Vp, Fp, (px - sgn * 3.4, py, sh + 5.75), (6.8, 0.16, 0.16))      # arm over lanes
                hx = px - sgn * 6.2
                api.append_box(Vp, Fp, (hx, py, sh + 5.35), (1.75, 0.46, 0.62))               # 4-lens housing
                fy = py - d * 0.25
                for i, (V2, F2) in enumerate(((Vr, Fr), (Va, Fa), (Vg, Fg), (Vg, Fg))):
                    api.append_box(V2, F2, (hx - 0.62 + i * 0.41, fy, sh + 5.35), (0.3, 0.07, 0.3))
            for sgn in (-1.0, 1.0):
                px = sgn * (rh + 0.9)
                for e in (-1.0, 1.0):
                    py = cy + e * (cw_w / 2.0 + 0.5)
                    api.append_cylinder(Vp, Fp, (px, py, sh), 0.07, 2.9, segs=6)
                    api.append_box(Vp, Fp, (px, py - e * 0.0, sh + 2.55), (0.42, 0.22, 0.62))
                    api.append_box(Vg, Fg, (px - sgn * 0.215, py, sh + 2.55), (0.03, 0.17, 0.5))
        o1 = api.mesh_object_from_pydata(macro_id, Vp, Fp, col, macro_id=macro_id)
        o2 = api.mesh_object_from_pydata(macro_id + "_red", Vr, Fr, col, macro_id=macro_id)
        o3 = api.mesh_object_from_pydata(macro_id + "_amber", Va, Fa, col, macro_id=macro_id)
        o4 = api.mesh_object_from_pydata(macro_id + "_green", Vg, Fg, col, macro_id=macro_id)
        objs, faces = [o1.name, o2.name, o3.name, o4.name], len(Fp) + len(Fr) + len(Fa) + len(Fg)
    elif part == "lamp_heads":
        V, F = [], []
        sp = float(params["lamp_spacing"])
        n = max(1, int((y1 - y0) // sp))
        for sgn in (-1.0, 1.0):
            for i in range(n):
                y = y0 + (i + 0.5) * (y1 - y0) / n
                api.append_box(V, F, (sgn * (rh - 1.75), y, sh + 9.02), (0.95, 0.48, 0.05))
        o = api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id)
        objs, faces = [o.name], len(F)
    elif part == "trees_median":
        V, F = [], []
        sp = float(params["tree_spacing"])
        for a, b in _median_spans(y0, y1, cws, cw_w, float(params["median_gap"])):
            L = b - a
            n = max(1, int(L // sp))
            for i in range(n):
                _ginkgo(api, V, F, 0.0, a + (i + 0.5) * L / n, 0.72, float(params["tree_h"]) - 0.6, rng)
        o = api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id, smooth=True)
        objs, faces = [o.name], len(F)
    elif part == "trees_sidewalk":
        V, F = [], []
        sp = float(params["tree_spacing"]) * 2.0
        for sgn in (-1.0, 1.0):
            n = max(1, int((y1 - y0) // sp))
            for i in range(n):
                y = y0 + (i + 0.5) * (y1 - y0) / n
                _ginkgo(api, V, F, sgn * (rh + 2.1), y, sh + 0.32, float(params["tree_h"]) - 1.4, rng)
        o = api.mesh_object_from_pydata(macro_id, V, F, col, macro_id=macro_id, smooth=True)
        objs, faces = [o.name], len(F)
    else:  # flatten
        names = params.get("flatten_targets") or []
        for n in names:
            o = bpy.data.objects.get(n) if bpy is not None else None
            if o is None:
                api.warn("flatten target missing: %s" % n)
                continue
            o.scale = (o.scale[0], o.scale[1], 0.05)
            o.location = (o.location[0], o.location[1], PZ0 - 0.0)
            objs.append(o.name)
    api.update()
    return {"part": part, "objects": objs, "faces": faces, "removed": removed, "lanes": nlanes}
