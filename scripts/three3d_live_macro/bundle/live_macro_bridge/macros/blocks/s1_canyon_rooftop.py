"""Stage 1 — canyon_rooftop: rooftop dressing for one canyon tower.

Roof deck + parapet wall, stair/lift bulkhead, HVAC boxes with fan cylinders,
optional water tank on legs, optional helipad (disc + rim + raised H) plus
v2 extras: rooftop pipe network (elbows/hangers), comms/lightning masts,
a lattice tower, a skyline crown frame and restrained facade sign boxes.
All parts are clay geometry so the silhouette and shadows read from above.
"""
import math
import random

BLOCK = {
    "id": "s1.canyon_rooftop",
    "stage": 1,
    "version": "2.0.0",
    "summary": "옥상 파라펫·기계실·HVAC·물탱크·헬리패드(H) + v2: 루프탑 배관망(엘보·행거), 통신/피뢰침 안테나·래티스 타워, 스카이라인 크라운 프레임, 절제된 상부 외벽 간판 박스",
    "params_schema": {
        "type": "object",
        "properties": {
            "center": {"type": "array", "items": {"type": "number", "minimum": -1000.0, "maximum": 1000.0}, "minItems": 2, "maxItems": 2},
            "size": {"type": "array", "items": {"type": "number", "minimum": 4.0, "maximum": 200.0}, "minItems": 2, "maxItems": 2},
            "z": {"type": "number", "minimum": 5.0, "maximum": 600.0},
            "parapet_h": {"type": "number", "minimum": 0.2, "maximum": 10.0, "default": 2.2},
            "parapet_t": {"type": "number", "minimum": 0.2, "maximum": 3.0, "default": 0.8},
            "deck_t": {"type": "number", "minimum": 0.05, "maximum": 2.0, "default": 0.5},
            "hvac_count": {"type": "integer", "minimum": 0, "maximum": 5, "default": 2},
            "bulkhead": {"type": "boolean", "default": True},
            "tank": {"type": "boolean", "default": False},
            "helipad": {"type": "boolean", "default": False},
            "pad_radius": {"type": "number", "minimum": 3.0, "maximum": 14.0, "default": 5.5},
            "pad_shift": {"type": "array", "items": {"type": "number", "minimum": -20.0, "maximum": 20.0}, "minItems": 2, "maxItems": 2, "default": [0.0, 0.0]},
            "pipes": {"type": "boolean", "default": False},
            "antenna": {"type": "integer", "minimum": 0, "maximum": 3, "default": 0},
            "lattice": {"type": "boolean", "default": False},
            "lattice_h": {"type": "number", "minimum": 4.0, "maximum": 25.0, "default": 11.0},
            "crown": {"type": "boolean", "default": False},
            "crown_h": {"type": "number", "minimum": 1.0, "maximum": 10.0, "default": 3.2},
            "sign_boxes": {"type": "integer", "minimum": 0, "maximum": 2, "default": 0},
            "sign_w": {"type": "number", "minimum": 2.0, "maximum": 24.0, "default": 8.0},
            "sign_h": {"type": "number", "minimum": 0.5, "maximum": 4.0, "default": 1.25},
            "sign_drop": {"type": "number", "minimum": 1.0, "maximum": 20.0, "default": 4.0},
            "sign_out": {"type": "number", "minimum": 0.0, "maximum": 5.0, "default": 0.0},
            "collection": {"type": "string", "default": "LM_Roofs", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 7201},
        },
        "required": ["center", "size", "z"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 60,
}


def _bar(V, F, a, b, width, thick):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    L = math.sqrt(ux * ux + uy * uy + uz * uz)
    if L < 1e-6:
        return
    ux, uy, uz = ux / L, uy / L, uz / L
    rx, ry, rz = (1.0, 0.0, 0.0) if abs(ux) < 0.9 else (0.0, 1.0, 0.0)
    vx, vy, vz = uy * rz - uz * ry, uz * rx - ux * rz, ux * ry - uy * rx
    vl = math.sqrt(vx * vx + vy * vy + vz * vz) or 1.0
    vx, vy, vz = vx / vl, vy / vl, vz / vl
    wx, wy, wz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    hw, ht, base = width / 2.0, thick / 2.0, len(V)
    for p in (a, b):
        for sv, st in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            V.append((p[0] + vx * hw * sv + wx * ht * st, p[1] + vy * hw * sv + wy * ht * st,
                      p[2] + vz * hw * sv + wz * ht * st))
    for q in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        F.append(tuple(base + i for i in q))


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

    # ---- v2 rooftop details -------------------------------------------------
    n_pipes = 0
    if params["pipes"]:
        px0, py0 = sx / 2.0 - pt - 1.55, sy / 2.0 - pt - 1.55
        if px0 > 2.5 and py0 > 2.5:
            pz, ps = zd + 0.36, 0.44
            for sx_ in (-1.0, 1.0):
                api.append_box(V, F, (cx + sx_ * px0, cy, pz), (ps, py0 * 2.0, ps))
                api.append_box(V, F, (cx, cy + sx_ * py0, pz), (px0 * 2.0, ps, ps))
                n = max(2, int((2.0 * py0) // 5.0))
                for i in range(n):
                    api.append_box(V, F, (cx + sx_ * px0, cy - py0 + (i + 0.5) * 2.0 * py0 / n, zd + 0.14), (0.2, 0.2, 0.28))
                n = max(2, int((2.0 * px0) // 5.0))
                for i in range(n):
                    api.append_box(V, F, (cx - px0 + (i + 0.5) * 2.0 * px0 / n, cy + sx_ * py0, zd + 0.14), (0.2, 0.2, 0.28))
            for sx_ in (-1.0, 1.0):
                for sy_ in (-1.0, 1.0):
                    api.append_box(V, F, (cx + sx_ * px0, cy + sy_ * py0, pz), (ps + 0.30, ps + 0.30, ps + 0.26))
            for by in (-py0 * 0.42, py0 * 0.42):
                for sx_ in (-1.0, 1.0):
                    api.append_box(V, F, (cx + sx_ * px0 * 0.70, cy + by, pz), (px0 * 0.60, ps * 0.86, ps * 0.86))
                    api.append_box(V, F, (cx + sx_ * px0 * 0.42, cy + by, pz), (0.30, ps + 0.14, ps + 0.14))
            n_pipes = 1

    spots = [(cx + sx_ * (sx / 2.0 - pt - 1.5), cy + sy_ * (sy / 2.0 - pt - 1.5)) for sx_ in (-1.0, 1.0) for sy_ in (-1.0, 1.0)]
    if heli:
        spots = [s for s in spots if math.hypot(s[0] - pcx, s[1] - pcy) > R + 2.0]
    rng.shuffle(spots)
    na = int(params["antenna"])
    n_ant = 0
    for k in range(min(na, len(spots))):
        ax, ay = spots[k]
        ah = rng.uniform(5.5, 9.5)
        api.append_cylinder(V, F, (ax, ay, zd), 0.16, ah, segs=8, top_radius=0.07)
        api.append_cylinder(V, F, (ax, ay, zd + ah), 0.05, 2.4, segs=6, top_radius=0.02)
        api.append_box(V, F, (ax, ay, zd + 0.25), (0.7, 0.7, 0.5))
        for j in range(3):
            zz = zd + ah * (0.55 + 0.14 * j)
            api.append_box(V, F, (ax, ay, zz), (1.9 - 0.4 * j, 0.11, 0.11))
            api.append_box(V, F, (ax, ay, zz - 0.45), (0.11, 1.5 - 0.3 * j, 0.11))
        if k % 2 == 0:
            api.append_box(V, F, (ax + 0.35, ay, zd + ah * 0.86), (0.75, 0.22, 0.72))
        n_ant += 1

    n_lat = 0
    used = spots[:min(na, len(spots))]
    lc = next((s for s in spots if s not in used), None)
    if params["lattice"] and lc:
        lx0, ly0 = lc
        lh, hb = float(params["lattice_h"]), 0.95
        for sx_ in (-1.0, 1.0):
            for sy_ in (-1.0, 1.0):
                _bar(V, F, (lx0 + sx_ * hb, ly0 + sy_ * hb, zd), (lx0 + sx_ * 0.32, ly0 + sy_ * 0.32, zd + lh), 0.24, 0.24)
        nlev = max(2, int(lh // 2.2))
        for k in range(1, nlev + 1):
            t = k / float(nlev + 0.35)
            b, zz = hb - (hb - 0.32) * t, zd + lh * t
            for s_ in (-1.0, 1.0):
                api.append_box(V, F, (lx0, ly0 + s_ * b, zz), (2.0 * b, 0.12, 0.12))
                api.append_box(V, F, (lx0 + s_ * b, ly0, zz), (0.12, 2.0 * b, 0.12))
            if k % 2 == 0:
                t0 = (k - 2) / float(nlev + 0.35) if k >= 2 else 0.0
                b0, z0_ = hb - (hb - 0.32) * t0, zd + lh * t0
                for s_ in (-1.0, 1.0):
                    _bar(V, F, (lx0 - b0, ly0 + s_ * b0, z0_), (lx0 + b, ly0 + s_ * b, zz), 0.12, 0.12)
                    _bar(V, F, (lx0 + b0, ly0 + s_ * b0, z0_), (lx0 - b, ly0 + s_ * b, zz), 0.12, 0.12)
        api.append_box(V, F, (lx0, ly0, zd + lh + 0.12), (1.15, 1.15, 0.24))
        api.append_cylinder(V, F, (lx0, ly0, zd + lh + 0.24), 0.06, 3.2, segs=6, top_radius=0.02)
        api.append_box(V, F, (lx0, ly0, zd + lh + 0.7), (0.30, 0.30, 0.34))
        for a_ in (0.0, 2.094, 4.189):
            api.append_box(V, F, (lx0 + math.cos(a_) * 0.7, ly0 + math.sin(a_) * 0.7, zd + lh * 0.80),
                           (0.35, 0.5, 1.1), rot_z=a_)
        n_lat = 1

    n_crown = 0
    if params["crown"]:
        ch2 = float(params["crown_h"])
        bx, by = sx / 2.0 - pt * 0.55, sy / 2.0 - pt * 0.55
        zb, ztop = zd + ph - 0.2, zd + ph + ch2
        for sx_ in (-1.0, 1.0):
            for sy_ in (-1.0, 1.0):
                api.append_box(V, F, (cx + sx_ * bx, cy + sy_ * by, (zb + ztop) / 2.0), (0.62, 0.62, ch2 + 0.2))
        nb = max(1, int(round(2.0 * bx / 7.0)))
        for i in range(1, nb):
            xx = cx - bx + i * 2.0 * bx / nb
            for sy_ in (-1.0, 1.0):
                api.append_box(V, F, (xx, cy + sy_ * by, (zb + ztop) / 2.0), (0.42, 0.42, ch2 + 0.2))
        nb2 = max(1, int(round(2.0 * by / 7.0)))
        for j in range(1, nb2):
            yy = cy - by + j * 2.0 * by / nb2
            for sx_ in (-1.0, 1.0):
                api.append_box(V, F, (cx + sx_ * bx, yy, (zb + ztop) / 2.0), (0.42, 0.42, ch2 + 0.2))
        for zz, bh2 in ((ztop - 0.25, 0.50), (zb + ch2 * 0.42, 0.30)):
            for sy_ in (-1.0, 1.0):
                api.append_box(V, F, (cx, cy + sy_ * by, zz), (2.0 * bx + 0.5, 0.50, bh2))
            for sx_ in (-1.0, 1.0):
                api.append_box(V, F, (cx + sx_ * bx, cy, zz), (0.50, 2.0 * by - 0.5, bh2))
        n_crown = 1

    n_sign = 0
    nsg = int(params["sign_boxes"])
    if nsg > 0:
        sw, sh2 = float(params["sign_w"]), float(params["sign_h"])
        dep, so = 0.85, float(params["sign_out"])
        sdir = 1.0 if cx <= 0 else -1.0
        sz = z - float(params["sign_drop"]) - sh2 / 2.0
        fx = cx + sdir * (sx / 2.0 + so + dep / 2.0 - 0.12)
        api.append_box(V, F, (fx, cy, sz), (dep, sw, sh2))
        api.append_box(V, F, (fx + sdir * 0.09, cy, sz), (dep + 0.18, sw * 0.86, sh2 * 0.68))
        for oy in (-sw * 0.34, sw * 0.34):
            api.append_box(V, F, (cx + sdir * (sx / 2.0 + so + 0.05), cy + oy, sz + sh2 * 0.38), (0.5, 0.22, 0.18))
        n_sign = 1
        if nsg >= 2:
            sw2, sh3 = min(sw, sx * 0.66), sh2 * 0.9
            fy = cy - sy / 2.0 - so - dep / 2.0 + 0.12
            api.append_box(V, F, (cx, fy, sz), (sw2, dep, sh3))
            api.append_box(V, F, (cx, fy - 0.09, sz), (sw2 * 0.86, dep + 0.18, sh3 * 0.68))
            n_sign = 2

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
            "roof_z": z, "faces": len(F) + len(Fh), "pipes": n_pipes, "antennas": n_ant,
            "lattice": n_lat, "crown": n_crown, "signs": n_sign}
