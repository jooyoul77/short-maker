"""Stage 1 — canyon_street: stylised Yeouido canyon avenue in six build parts.

part = road | median | crosswalk | sidewalk | lamps | cars  (one command = one part)
Pure clay geometry (no textures): multi-lane road + lane marks & stop lines, raised
median with layered broadleaf trees, zebra crosswalks, kerbed sidewalks with street
trees, street lamps and model-like clay vehicles (sedan/SUV/van/bus with sloped
cabin glass, wheel arches and headlight recesses). Cars are separate objects that
drive along their lane (linear location keyframes, frames 1..car_anim_frames).
"""
import math
import random

BLOCK = {
    "id": "s1.canyon_street",
    "stage": 1,
    "version": "2.0.0",
    "summary": "여의도 협곡 거리(part 별 조립): 왕복 다차선 도로·차선/정지선, 중앙분리대(덩어리 수관 가로수), 횡단보도, 보도·가로수, 가로등, 실물형 클레이 차량(세단/SUV/밴/버스) + 차선 주행 키프레임",
    "params_schema": {
        "type": "object",
        "properties": {
            "part": {"type": "string", "enum": ["road", "median", "crosswalk", "sidewalk", "lamps", "cars"], "default": "road"}, "y0": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": -170.0},
            "y1": {"type": "number", "minimum": -1000.0, "maximum": 1000.0, "default": 270.0}, "road_half": {"type": "number", "minimum": 4.0, "maximum": 60.0, "default": 15.0},
            "median_half": {"type": "number", "minimum": 0.5, "maximum": 12.0, "default": 3.0}, "lane_width": {"type": "number", "minimum": 1.5, "maximum": 6.0, "default": 3.0},
            "sidewalk_w": {"type": "number", "minimum": 1.0, "maximum": 30.0, "default": 6.5}, "sidewalk_h": {"type": "number", "minimum": 0.05, "maximum": 1.5, "default": 0.22},
            "crosswalks": {"type": "array", "items": {"type": "number", "minimum": -1000.0, "maximum": 1000.0}, "maxItems": 8, "default": [-96.0, 12.0, 130.0]}, "crosswalk_w": {"type": "number", "minimum": 2.0, "maximum": 20.0, "default": 7.0},
            "median_gap": {"type": "number", "minimum": 0.0, "maximum": 30.0, "default": 5.0}, "tree_spacing": {"type": "number", "minimum": 4.0, "maximum": 80.0, "default": 13.0},
            "lamp_spacing": {"type": "number", "minimum": 6.0, "maximum": 120.0, "default": 26.0}, "car_count": {"type": "integer", "minimum": 0, "maximum": 60, "default": 16},
            "car_anim": {"type": "boolean", "default": True}, "car_speed": {"type": "number", "minimum": 0.0, "maximum": 40.0, "default": 11.0},
            "car_anim_frames": {"type": "integer", "minimum": 2, "maximum": 1000, "default": 150}, "collection": {"type": "string", "default": "LM_Street", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4201},
        },
        "required": ["part"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 60,
}

def _blob(V, F, cx, cy, cz, rx, ry, rz, rng, segs=7, rings=4):
    """One lumpy low-poly canopy clump (jittered UV ellipsoid)."""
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
    """Street tree: trunk + forked limbs + several irregular canopy clumps."""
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

def _taper(V, F, cx, cy, z0, z1, w0, l0, w1, l1, dy=0.0):
    """Tapered box (sloped windshield/rear glass prism)."""
    b = len(V)
    for sx, sy, z, hw, hl, oy in ((-1, -1, z0, w0 / 2.0, l0 / 2.0, 0.0), (1, -1, z0, w0 / 2.0, l0 / 2.0, 0.0),
                                  (1, 1, z0, w0 / 2.0, l0 / 2.0, 0.0), (-1, 1, z0, w0 / 2.0, l0 / 2.0, 0.0),
                                  (-1, -1, z1, w1 / 2.0, l1 / 2.0, dy), (1, -1, z1, w1 / 2.0, l1 / 2.0, dy),
                                  (1, 1, z1, w1 / 2.0, l1 / 2.0, dy), (-1, 1, z1, w1 / 2.0, l1 / 2.0, dy)):
        V.append((cx + sx * hw, cy + sy * hl + oy, z))
    for q in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        F.append(tuple(b + i for i in q))

def _wheel(V, F, x, y, z, r, w, segs=12):
    """Upright wheel = short cylinder with its axis along X."""
    base, n = len(V), segs
    for sx in (x - w / 2.0, x + w / 2.0):
        for i in range(n):
            a = 2.0 * math.pi * i / n
            V.append((sx, y + math.cos(a) * r, z + math.sin(a) * r))
    for i in range(n):
        j = (i + 1) % n
        F.append((base + i, base + j, base + n + j, base + n + i))
    F.append(tuple(base + i for i in reversed(range(n))))
    F.append(tuple(base + n + i for i in range(n)))

def _car(api, kind):
    """One clay vehicle, local coords: road z=0, front = +y."""
    v, f = [], []
    _S = {"sedan": (1.86, 4.7, .36, .26, .58, 1.25, .16, .95, .20, 2.55, .58, -.10, 1.50, .92),
          "suv": (1.95, 4.9, .43, .30, .72, 1.15, .18, .45, .16, 2.95, .66, -.28, 1.62, 1.02),
          "van": (2.05, 5.6, .40, .28, 1.15, .9, .14, 0.0, 0.0, 4.55, .92, -.30, 1.82, .98),
          "bus": (2.55, 11.6, .52, .34, 1.50, 0, 0, 0, 0, 0, 0, 0, 0, 1.70)}
    w, l, wr, ww, bh, hl, hh, tl, th, cl, ch, cy, cwt, aw = _S[kind]
    clr = 0.30 if kind != "bus" else 0.42
    zt = clr + bh
    api.append_box(v, f, (0, 0, clr + bh / 2.0), (w, l, bh))
    if kind == "bus":
        _taper(v, f, 0.0, -0.15, zt, zt + 1.10, w * 0.97, l * 0.95, w * 0.90, l * 0.90)
        api.append_box(v, f, (0, -l * 0.16, zt + 1.26), (w * 0.66, l * 0.30, 0.32))
        api.append_box(v, f, (0, l / 2.0 + 0.02, zt + 0.72), (1.95, 0.12, 0.46))
        for sx in (-1.0, 1.0):
            api.append_box(v, f, (sx * (w / 2.0 + 0.02), 0.15, zt + 0.05), (0.10, l * 0.80, 0.78))
    else:
        api.append_box(v, f, (0, l / 2.0 - hl / 2.0, zt + hh / 2.0 - 0.04), (w * 0.94, hl, hh + 0.08))
        if kind != "van":
            api.append_box(v, f, (0, -l / 2.0 + tl / 2.0, zt + th / 2.0 - 0.04), (w * 0.94, tl, th + 0.08))
        _taper(v, f, 0.0, cy, zt + 0.02, zt + ch, w * 0.92, cl, cwt, cl * 0.66, dy=-0.20)
        for sx in (-1.0, 1.0):
            api.append_box(v, f, (sx * (w * 0.46), cy, zt + ch * 0.55), (0.06, cl * 0.62, ch * 0.44))
            if kind == "suv":
                api.append_box(v, f, (sx * 0.70, cy - 0.1, zt + ch + 0.03), (0.07, cl * 0.55, 0.07))
    api.append_box(v, f, (0, l / 2.0 - 0.02, clr + 0.16), (w * 0.96, 0.28, 0.30))
    api.append_box(v, f, (0, l / 2.0 + 0.02, clr + bh * 0.62), (min(1.0, w * 0.45), 0.08, 0.20))
    for sx in (-1.0, 1.0):
        api.append_box(v, f, (sx * w * 0.30, l / 2.0 + 0.02, clr + bh * 0.72), (w * 0.20, 0.08, 0.16))
        if kind != "bus":
            api.append_box(v, f, (sx * (w / 2.0 + 0.05), -0.2, zt + 0.36), (0.20, 0.10, 0.10))
    axles = (-l * 0.30, l * 0.30)
    for sx in (-1.0, 1.0):
        for ay in axles:
            _wheel(v, f, sx * (w / 2.0 - 0.04), ay, wr, wr, ww)
            api.append_box(v, f, (sx * (w / 2.0 + 0.03), ay, wr + 0.06), (0.13, aw, wr * 1.50))
    return v, f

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
    rh, mh, lw = float(params["road_half"]), float(params["median_half"]), float(params["lane_width"])
    sw, sh = float(params["sidewalk_w"]), float(params["sidewalk_h"])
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
                x, y = sgn * (mh + k * lw), y0 + 2.0
                while y < y1 - 4.0:
                    api.append_box(Vm, Fm, (x, y + 2.2, zt + 0.14), (0.50, 4.4, 0.28))
                    y += 9.5
                k += 1
            for cy in cws:
                api.append_box(Vm, Fm, (sgn * (mh + (rh - mh) / 2.0), cy - cw_w / 2.0 - 1.1, zt + 0.15),
                               (rh - mh - 0.9, 1.2, 0.30))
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
                _tree(api, Vt, Ft, 0.0, a + (i + 0.5) * L / n, 0.72, 7.6, 2.3, rng)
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
                _tree(api, Vt, Ft, tx, y, sh + 0.32, 6.2, 1.85, rng)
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
        ncar = int(params["car_count"])
        speed = float(params["car_speed"])
        anim = bool(params["car_anim"])
        f_end = int(params["car_anim_frames"])
        lanes, k = [], 0
        while mh + (k + 0.5) * lw < rh - 0.6:
            lanes.append(mh + (k + 0.5) * lw)
            k += 1
        kinds = {}
        moved, total_faces = 0, 0
        for i in range(ncar):
            sgn = -1.0 if (i % 2 == 0) else 1.0
            d = 1.0 if sgn > 0 else -1.0          # right-hand traffic: x>0 goes +y
            lx = sgn * rng.choice(lanes)
            kind = rng.choice(["sedan", "sedan", "sedan", "suv", "suv", "van", "bus"])
            kinds[kind] = kinds.get(kind, 0) + 1
            fac = 1.0 + 0.20 * (rng.random() * 2.0 - 1.0)
            dist = speed * (f_end - 1) / 30.0 * fac if anim else 0.0
            lo = y0 + 14.0 + max(0.0, -d * dist)
            hi = y1 - 14.0 - max(0.0, d * dist)
            if i % 3 == 0:
                a0, b0 = max(lo, y0 + 112.0), min(hi, y0 + 218.0)
                y = rng.uniform(min(a0, b0), max(a0, b0))
            else:
                y = rng.uniform(min(lo, hi), max(lo, hi))
            lv, lf = _car(api, kind)
            V = [(px * 1.22, d * py * 1.22, 0.10 + pz * 1.18) for (px, py, pz) in lv]
            F = [tuple(fc) for fc in lf]
            o = api.mesh_object_from_pydata("%s_%02d" % (macro_id, i + 1), V, F, col, macro_id=macro_id)
            o.location = (lx, y, 0.0)
            o["lm_heading_x"], o["lm_heading_y"] = 0.0, d
            o["lm_vehicle_kind"] = kind
            o["lm_travel_m"] = round(abs(dist), 2)
            if anim and dist > 0.01:
                api.remove_fcurves(o, "location", None)
                o.keyframe_insert(data_path="location", frame=1)
                o.location = (lx, y + d * dist, 0.0)
                o.keyframe_insert(data_path="location", frame=f_end)
                o.location = (lx, y, 0.0)
                for fc in api.find_fcurves(o, "location", None):
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"
                    fc.update()
                moved += 1
            objs.append(o.name)
            total_faces += len(F)
        faces = total_faces
        api.update()
        return {"part": part, "objects": objs, "faces": faces, "cars": ncar, "car_kinds": kinds,
                "car_moved": moved, "car_frames": [1, f_end], "car_speed_mps": speed,
                "car_travel_m": [round(speed * (f_end - 1) / 30.0 * 0.8, 1),
                                 round(speed * (f_end - 1) / 30.0 * 1.2, 1)],
                "road_width": 2.0 * rh, "median_width": 2.0 * mh, "crosswalks": len(cws)}

    api.update()
    return {"part": part, "objects": objs, "faces": faces,
            "road_width": 2.0 * rh, "median_width": 2.0 * mh, "crosswalks": len(cws)}
