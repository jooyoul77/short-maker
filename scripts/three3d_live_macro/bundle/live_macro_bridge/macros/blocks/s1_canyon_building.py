"""Stage 1 — canyon_building: one high-rise of the Yeouido clay canyon.

Geometry = recessed core (glass mass, pulled in by `recess`) + real protruding
facade parts: vertical mullions, one horizontal spandrel band per floor and
corner piers. Styles: grid / mega (mega frame + columns) / diagrid (X bracing
on all four faces) / stepped (setback crown) / parc1_exo (Parc.1-style exterior
mega-columns + horizontal mega belts + X-braced exoskeleton tiers). No textures.
"""
import math

BLOCK = {
    "id": "s1.canyon_building",
    "stage": 1,
    "version": "2.0.0",
    "summary": "협곡 고층 빌딩 1동(클레이): 후퇴 코어 + 돌출 멀리언·스팬드럴·코어 피어, 스타일 grid/mega/diagrid/stepped/parc1_exo(모서리 메가 기둥+층간 대형 수평 보+2~4층 X자 외골격 브레이싱)",
    "params_schema": {
        "type": "object",
        "properties": {
            "center": {"type": "array", "items": {"type": "number", "minimum": -1000.0, "maximum": 1000.0},
                       "minItems": 2, "maxItems": 2},
            "size": {"type": "array", "items": {"type": "number", "minimum": 4.0, "maximum": 300.0},
                     "minItems": 2, "maxItems": 2},
            "z_base": {"type": "number", "minimum": 0.0, "maximum": 200.0, "default": 11.4},
            "z_top": {"type": "number", "minimum": 10.0, "maximum": 600.0, "default": 100.0},
            "floor_h": {"type": "number", "minimum": 2.0, "maximum": 12.0, "default": 4.4},
            "recess": {"type": "number", "minimum": 0.1, "maximum": 3.0, "default": 0.70},
            "proj": {"type": "number", "minimum": 0.05, "maximum": 2.0, "default": 0.45},
            "mullion_spacing": {"type": "number", "minimum": 1.0, "maximum": 20.0, "default": 2.7},
            "mullion_w": {"type": "number", "minimum": 0.15, "maximum": 2.0, "default": 0.55},
            "spandrel_h": {"type": "number", "minimum": 0.2, "maximum": 4.0, "default": 1.10},
            "pier": {"type": "number", "minimum": 0.3, "maximum": 4.0, "default": 1.45},
            "pier_proj": {"type": "number", "minimum": 0.0, "maximum": 2.0, "default": 0.30},
            "style": {"type": "string", "enum": ["grid", "mega", "diagrid", "stepped", "parc1_exo"], "default": "grid"},
            "step_h": {"type": "number", "minimum": 4.0, "maximum": 120.0, "default": 18.0},
            "exo_tier": {"type": "integer", "minimum": 2, "maximum": 8, "default": 4},
            "exo_col": {"type": "number", "minimum": 1.0, "maximum": 8.0, "default": 3.0},
            "exo_proj": {"type": "number", "minimum": 0.2, "maximum": 3.5, "default": 1.30},
            "exo_bay": {"type": "number", "minimum": 4.0, "maximum": 30.0, "default": 9.5},
            "collection": {"type": "string", "default": "LM_Towers", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 6101},
        },
        "required": ["center", "size", "z_top"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 60,
}


def _ring(api, V, F, cx, cy, sx, sy, zc, bh, t, r, p):
    for sy_ in (-1.0, 1.0):
        api.append_box(V, F, (cx, cy + sy_ * (sy / 2.0 + p - t / 2.0), zc), (sx + 2.0 * p, t, bh))
    for sx_ in (-1.0, 1.0):
        api.append_box(V, F, (cx + sx_ * (sx / 2.0 + p - t / 2.0), cy, zc), (t, sy - 2.0 * r, bh))


def _bar(V, F, a, b, width, thick):
    ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    L = math.sqrt(ux * ux + uy * uy + uz * uz)
    if L < 1e-6:
        return
    ux, uy, uz = ux / L, uy / L, uz / L
    rx, ry, rz = (1.0, 0.0, 0.0) if abs(ux) < 0.9 else (0.0, 1.0, 0.0)
    vx, vy, vz = uy * rz - uz * ry, uz * rx - ux * rz, ux * ry - uy * rx
    vl = math.sqrt(vx * vx + vy * vy + vz * vz)
    vx, vy, vz = vx / vl, vy / vl, vz / vl
    wx, wy, wz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    hw, ht = width / 2.0, thick / 2.0
    base = len(V)
    for p in (a, b):
        for sv, st in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            V.append((p[0] + vx * hw * sv + wx * ht * st, p[1] + vy * hw * sv + wy * ht * st,
                      p[2] + vz * hw * sv + wz * ht * st))
    for q in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        F.append(tuple(base + i for i in q))


def _shell(api, Vc, Fc, Vd, Fd, cx, cy, sx, sy, z0, z1, p):
    r, pr = float(p["recess"]), float(p["proj"])
    msp, mw = float(p["mullion_spacing"]), float(p["mullion_w"])
    bh, pier = float(p["spandrel_h"]), float(p["pier"])
    H = z1 - z0
    info = {"bands": 0, "mullions": 0, "bars": 0}
    api.append_box(Vc, Fc, (cx, cy, (z0 + z1) / 2.0), (sx - 2.0 * r, sy - 2.0 * r, H))
    nf = max(1, int(round(H / float(p["floor_h"]))))
    fh = H / nf
    t = r + pr
    for k in range(nf):
        _ring(api, Vd, Fd, cx, cy, sx, sy, z0 + k * fh + bh / 2.0, bh, t, r, pr)
        info["bands"] += 1
    n1 = max(2, int(round(sx / msp)))
    for i in range(1, n1):
        x = cx - sx / 2.0 + i * sx / n1
        for sy_ in (-1.0, 1.0):
            api.append_box(Vd, Fd, (x, cy + sy_ * (sy / 2.0 + pr - t / 2.0), (z0 + z1) / 2.0), (mw, t, H))
            info["mullions"] += 1
    n2 = max(2, int(round(sy / msp)))
    for j in range(1, n2):
        y = cy - sy / 2.0 + j * sy / n2
        for sx_ in (-1.0, 1.0):
            api.append_box(Vd, Fd, (cx + sx_ * (sx / 2.0 + pr - t / 2.0), y, (z0 + z1) / 2.0), (t, mw, H))
            info["mullions"] += 1
    pp = float(p["pier_proj"])
    for sx_ in (-1.0, 1.0):
        for sy_ in (-1.0, 1.0):
            api.append_box(Vd, Fd, (cx + sx_ * (sx / 2.0 + pp - pier / 2.0),
                                    cy + sy_ * (sy / 2.0 + pp - pier / 2.0), (z0 + z1) / 2.0), (pier, pier, H))
    return info, nf, fh


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.canyon_building", macro_id=macro_id)
    cx, cy = float(params["center"][0]), float(params["center"][1])
    sx, sy = float(params["size"][0]), float(params["size"][1])
    z0, z1 = float(params["z_base"]), float(params["z_top"])
    style = params["style"]
    col = params["collection"]
    Vc, Fc, Vd, Fd = [], [], [], []
    info = {"bands": 0, "mullions": 0, "bars": 0}
    top_size = [sx, sy]
    nf, fh = 0, 0.0
    if style == "stepped":
        sh = float(params["step_h"])
        zm = z1 - sh
        i1, nf, fh = _shell(api, Vc, Fc, Vd, Fd, cx, cy, sx, sy, z0, zm, params)
        s2 = 0.80
        zc = zm + sh * 0.55
        i2, _, _ = _shell(api, Vc, Fc, Vd, Fd, cx, cy, sx * s2, sy * s2, zm, zc, params)
        i3, _, _ = _shell(api, Vc, Fc, Vd, Fd, cx, cy, sx * s2 * 0.76, sy * s2 * 0.76, zc, z1, params)
        for ix in (i1, i2, i3):
            for k in ("bands", "mullions", "bars"):
                info[k] += ix[k]
        top_size = [round(sx * s2 * 0.76, 2), round(sy * s2 * 0.76, 2)]
    else:
        info, nf, fh = _shell(api, Vc, Fc, Vd, Fd, cx, cy, sx, sy, z0, z1, params)
        H = z1 - z0
        if style == "mega":
            pm, bhm = 0.95, 2.2
            t = float(params["recess"]) + pm
            r = float(params["recess"])
            k = 0
            while k <= nf:
                zk = min(z0 + k * fh + bhm / 2.0, z1 - bhm / 2.0)
                _ring(api, Vd, Fd, cx, cy, sx, sy, zk, bhm, t, r, pm)
                info["bands"] += 1
                k += 6
            cm = float(params["pier"]) + 0.9
            for sx_ in (-1.0, 1.0):
                for sy_ in (-1.0, 1.0):
                    api.append_box(Vd, Fd, (cx + sx_ * (sx / 2.0 + 0.65 - cm / 2.0),
                                            cy + sy_ * (sy / 2.0 + 0.65 - cm / 2.0), (z0 + z1) / 2.0), (cm, cm, H))
            for sy_ in (-1.0, 1.0):
                api.append_box(Vd, Fd, (cx, cy + sy_ * (sy / 2.0 + 0.65 - (r + 0.65) / 2.0), (z0 + z1) / 2.0),
                               (1.5, r + 0.65, H))
        elif style == "diagrid":
            bay, tier = float(params["mullion_spacing"]) * 4.0, fh * 3.0
            barw, bart = 0.95, 0.6
            off = float(params["recess"]) + float(params["proj"]) + 0.28
            nb = max(1, int(round(sx / bay)))
            bw = sx / nb
            nt = max(1, int(round(H / tier)))
            for sy_ in (-1.0, 1.0):
                yy = cy + sy_ * (sy / 2.0 + off)
                for k in range(nt):
                    za, zb = z0 + k * H / nt, z0 + (k + 1) * H / nt
                    for i in range(nb):
                        xa = cx - sx / 2.0 + i * bw
                        _bar(Vd, Fd, (xa, yy, za), (xa + bw, yy, zb), barw, bart)
                        _bar(Vd, Fd, (xa + bw, yy, za), (xa, yy, zb), barw, bart)
                        info["bars"] += 2
            nb2 = max(1, int(round(sy / bay)))
            bw2 = sy / nb2
            for sx_ in (-1.0, 1.0):
                xx = cx + sx_ * (sx / 2.0 + off)
                for k in range(nt):
                    za, zb = z0 + k * H / nt, z0 + (k + 1) * H / nt
                    for j in range(nb2):
                        ya = cy - sy / 2.0 + j * bw2
                        _bar(Vd, Fd, (xx, ya, za), (xx, ya + bw2, zb), barw, bart)
                        _bar(Vd, Fd, (xx, ya + bw2, za), (xx, ya, zb), barw, bart)
                        info["bars"] += 2
        elif style == "parc1_exo":
            tier = max(1, int(params["exo_tier"]))
            ec, ep, eb = float(params["exo_col"]), float(params["exo_proj"]), float(params["exo_bay"])
            dz = tier * fh
            nt = max(1, int(round(H / dz)))
            col2 = ec * 0.55
            nbx, nby = max(1, int(round(sx / eb))), max(1, int(round(sy / eb)))
            bwid, bdep = sx / nbx, sy / nby
            # 1) thick corner mega-columns (with caps) + mid-face vertical mega fins
            for sx_ in (-1.0, 1.0):
                for sy_ in (-1.0, 1.0):
                    ccx, ccy = cx + sx_ * (sx / 2.0 + ec * 0.22), cy + sy_ * (sy / 2.0 + ec * 0.22)
                    api.append_box(Vd, Fd, (ccx, ccy, (z0 + z1) / 2.0), (ec, ec, H))
                    api.append_box(Vd, Fd, (ccx, ccy, z1 + 0.6), (ec + 0.6, ec + 0.6, 1.6))
            for i in range(1, nbx):
                x = cx - sx / 2.0 + i * bwid
                for sy_ in (-1.0, 1.0):
                    api.append_box(Vd, Fd, (x, cy + sy_ * (sy / 2.0 + ep - col2 / 2.0), (z0 + z1) / 2.0),
                                   (col2, col2, H))
            for j in range(1, nby):
                y = cy - sy / 2.0 + j * bdep
                for sx_ in (-1.0, 1.0):
                    api.append_box(Vd, Fd, (cx + sx_ * (sx / 2.0 + ep - col2 / 2.0), y, (z0 + z1) / 2.0),
                                   (col2, col2, H))
            # 2) large horizontal belts at every tier line + slimmer mid belts
            r0 = float(params["recess"])
            for k in range(nt + 1):
                zk = min(z0 + k * dz, z1 - 1.2)
                _ring(api, Vd, Fd, cx, cy, sx, sy, zk + 1.1, 2.2, ep + 0.75, r0, ep + 0.1)
                info["bands"] += 1
            # 3) X-braced exterior skeleton (each bay, each tier, all four faces)
            off = ep + 0.30
            for k in range(nt):
                za, zb = z0 + k * dz, z0 + (k + 1) * dz
                _ring(api, Vd, Fd, cx, cy, sx, sy, (za + zb) / 2.0, 1.05, ep + 0.35, r0, ep * 0.55)
                for sy_ in (-1.0, 1.0):
                    yy = cy + sy_ * (sy / 2.0 + off)
                    for i in range(nbx):
                        xa = cx - sx / 2.0 + i * bwid
                        _bar(Vd, Fd, (xa, yy, za), (xa + bwid, yy, zb), 1.40, 1.15)
                        _bar(Vd, Fd, (xa + bwid, yy, za), (xa, yy, zb), 1.40, 1.15)
                        info["bars"] += 2
                for sx_ in (-1.0, 1.0):
                    xx = cx + sx_ * (sx / 2.0 + off)
                    for j in range(nby):
                        ya = cy - sy / 2.0 + j * bdep
                        _bar(Vd, Fd, (xx, ya, za), (xx, ya + bdep, zb), 1.40, 1.15)
                        _bar(Vd, Fd, (xx, ya + bdep, za), (xx, ya, zb), 1.40, 1.15)
                        info["bars"] += 2

    o1 = api.mesh_object_from_pydata(macro_id + "_core", Vc, Fc, col, macro_id=macro_id)
    o2 = api.mesh_object_from_pydata(macro_id + "_frame", Vd, Fd, col, macro_id=macro_id)
    api.update()
    return {"objects": [o1.name, o2.name], "style": style, "floors": nf,
            "bands": info["bands"], "mullions": info["mullions"], "bars": info["bars"],
            "height_m": round(z1 - z0, 2), "top_z": z1, "top_size": top_size,
            "faces": [len(Fc), len(Fd)]}
