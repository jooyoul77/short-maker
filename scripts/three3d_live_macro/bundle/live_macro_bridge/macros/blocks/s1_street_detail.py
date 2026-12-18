"""Stage 1 — street_detail: real OSM road ribbons + lane markings + crosswalk decals +
real GLB/FBX vehicles (kenney_car-kit taxi/sedan/van/suv, quaternius Bus) placed on lanes.
Road data: cached OSM roads JSON, © OpenStreetMap contributors (ODbL-1.0)."""
import math
import random

_P2 = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
BLOCK = {
    "id": "s1.street_detail",
    "stage": 1,
    "version": "1.0.0",
    "summary": "OSM 도로 JSON → 여의대로·국제금융로 도로 리본·차선·횡단보도 데칼 + 실제 GLB/FBX 차량(택시·승용차·밴·SUV·버스) 차선 배치",
    "params_schema": {
        "type": "object",
        "properties": {
            "source": {"type": "string", "minLength": 3, "maxLength": 300},
            "meter_scale": {"type": "number", "minimum": 0.001, "maximum": 100.0, "default": 0.05},
            "center_shift_m": {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2, "default": [0.0, 0.0]},
            "road_names": {"type": "array", "items": {"type": "string", "minLength": 1, "maxLength": 60}, "default": ["여의대로", "국제금융로"]},
            "max_roads": {"type": "integer", "minimum": 1, "maximum": 500, "default": 90},
            "focus": dict(_P2, default=[0.0, 0.0]),
            "detail_radius": {"type": "number", "minimum": 2.0, "maximum": 500.0, "default": 42.0},
            "z_road": {"type": "number", "minimum": -10.0, "maximum": 10.0, "default": 0.02},
            "road_width_scale": {"type": "number", "minimum": 0.3, "maximum": 3.0, "default": 1.0},
            "markings": {"type": "boolean", "default": True},
            "marking_width_m": {"type": "number", "minimum": 0.1, "maximum": 1.2, "default": 0.35},
            "dash_length_m": {"type": "number", "minimum": 0.5, "maximum": 30.0, "default": 5.0},
            "dash_gap_m": {"type": "number", "minimum": 0.5, "maximum": 30.0, "default": 7.0},
            "crosswalks": {
                "type": "array", "maxItems": 24, "default": [],
                "items": {
                    "type": "object",
                    "properties": {
                        "center": _P2,
                        "angle_deg": {"type": "number", "minimum": -360.0, "maximum": 360.0},
                        "span_m": {"type": "number", "minimum": 2.0, "maximum": 120.0, "default": 30.0},
                        "depth_m": {"type": "number", "minimum": 1.0, "maximum": 20.0, "default": 4.5},
                    },
                    "required": ["center", "angle_deg"], "additionalProperties": False,
                },
            },
            "vehicle_plan": {
                "type": "array", "maxItems": 12, "default": [],
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "minLength": 1, "maxLength": 60},
                        "count": {"type": "integer", "minimum": 0, "maximum": 60},
                        "near": _P2,
                        "radius": {"type": "number", "minimum": 1.0, "maximum": 120.0, "default": 24.0},
                    },
                    "required": ["name", "count", "near"], "additionalProperties": False,
                },
            },
            "vehicle_models": {"type": "array", "items": {"type": "string", "minLength": 3, "maxLength": 80}, "default": []},
            "collection": {"type": "string", "default": "STREET", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 5218},
        },
        "required": ["source"], "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 120,
}

VEHICLE_LEN_M = {"taxi": 4.8, "sedan": 4.7, "van": 5.3, "suv": 4.8, "hatchback-sports": 4.3, "Bus": 11.0}
VEHICLE_FORWARD = {"quaternius": "-X"}


def _clip_runs(pts, focus, radius):
    runs, cur = [], []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        mx, my = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
        if (mx - focus[0]) ** 2 + (my - focus[1]) ** 2 <= radius * radius:
            if not cur:
                cur = [a]
            cur.append(b)
        else:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs

def _run_frames(run):
    n, tang, norm, cum = len(run), [], [], [0.0]
    for i in range(n - 1):
        dx, dy = run[i + 1][0] - run[i][0], run[i + 1][1] - run[i][1]
        d = math.hypot(dx, dy) or 1e-9
        tang.append((dx / d, dy / d))
        cum.append(cum[-1] + d)
    for i in range(n):
        if i == 0:
            t = tang[0]
        elif i == n - 1:
            t = tang[-1]
        else:
            sx, sy = tang[i - 1][0] + tang[i][0], tang[i - 1][1] + tang[i][1]
            sd = math.hypot(sx, sy) or 1e-9
            t = (sx / sd, sy / sd)
        norm.append((-t[1], t[0]))
    return tang, norm, cum

def _ribbon_run(V, F, UV, run, halfw, z, uv_tile_m, meters_per_unit):
    tang, norm, cum = _run_frames(run)
    base = len(V)
    for i, p in enumerate(run):
        nx, ny = norm[i]
        V.append((p[0] + nx * halfw, p[1] + ny * halfw, z))
        V.append((p[0] - nx * halfw, p[1] - ny * halfw, z))
    for i in range(len(run) - 1):
        a, b = base + i * 2, base + (i + 1) * 2
        F.append((a, a + 1, b + 1, b))
        u1 = (2.0 * halfw * meters_per_unit) / uv_tile_m
        v0, v1 = cum[i] * meters_per_unit / uv_tile_m, cum[i + 1] * meters_per_unit / uv_tile_m
        UV.append([(0.0, v0), (u1, v0), (u1, v1), (0.0, v1)])

def _strip_quads(V, F, run, tang, norm, cum, offset, z, halfw, dash_len, dash_gap):
    total = cum[-1]
    if dash_len <= 0.0:
        spans = [(0.0, total)]
    else:
        spans, s = [], 0.0
        while s < total - 1e-6:
            spans.append((s, min(total, s + dash_len)))
            s += dash_len + dash_gap
    for (s0, s1) in spans:
        i = 0
        while i < len(run) - 1 and cum[i + 1] > s0:
            a0, a1 = max(s0, cum[i]), min(s1, cum[i + 1])
            if a1 > a0 + 1e-9:
                seg = cum[i + 1] - cum[i]
                f0, f1 = (a0 - cum[i]) / seg, (a1 - cum[i]) / seg
                p0 = (run[i][0] + (run[i + 1][0] - run[i][0]) * f0, run[i][1] + (run[i + 1][1] - run[i][1]) * f0)
                p1 = (run[i][0] + (run[i + 1][0] - run[i][0]) * f1, run[i][1] + (run[i + 1][1] - run[i][1]) * f1)
                nx, ny = norm[i]
                ox, oy = nx * offset, ny * offset
                base = len(V)
                V.extend([(p0[0] + ox - nx * halfw, p0[1] + oy - ny * halfw, z),
                          (p0[0] + ox + nx * halfw, p0[1] + oy + ny * halfw, z),
                          (p1[0] + ox + nx * halfw, p1[1] + oy + ny * halfw, z),
                          (p1[0] + ox - nx * halfw, p1[1] + oy - ny * halfw, z)])
                F.append((base, base + 1, base + 2, base + 3))
            i += 1

def _sample_run(run, tang, cum, d):
    for i in range(len(run) - 1):
        if d <= cum[i + 1] or i == len(run) - 2:
            f = max(0.0, min(1.0, (d - cum[i]) / max(1e-9, cum[i + 1] - cum[i])))
            p = (run[i][0] + (run[i + 1][0] - run[i][0]) * f, run[i][1] + (run[i + 1][1] - run[i][1]) * f)
            return p, tang[i]
    return run[-1], tang[-1]


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.street_detail", macro_id=macro_id)
    data = api.json_read(params["source"])
    s = float(params["meter_scale"])
    cs = params.get("center_shift_m") or data.get("center_shift_m") or [0.0, 0.0]
    org = data.get("origin") or {"lat": 37.527, "lon": 126.927}
    names = set(params["road_names"])
    focus = (float(params["focus"][0]), float(params["focus"][1]))
    radius, z0, rw_scale = float(params["detail_radius"]), float(params["z_road"]), float(params["road_width_scale"])
    col, uv_tile = params.get("collection", "STREET"), 8.0
    ways = []
    for r in data.get("roads") or []:
        if r.get("name") not in names or str(r.get("highway") or "").endswith("_link"):
            continue
        pts = []
        for c in r.get("coords") or []:
            x, y = api.geo_project(c[1], c[0], org["lat"], org["lon"])
            pts.append(((x - cs[0]) * s, (y - cs[1]) * s))
        runs = _clip_runs(pts, focus, radius)
        if not runs:
            continue
        ways.append({"r": r, "runs": runs, "pts": pts, "width_m": float(r.get("width_m") or 10.0) * rw_scale})
        if len(ways) >= int(params["max_roads"]):
            break
    if not ways:
        raise api.error("E_DATA", "no roads matched %s near %s" % (sorted(names), focus), path="road_names")

    objects, V, F, UV = [], [], [], []
    for idx, w in enumerate(ways):
        w["z"] = z0 + idx * 0.0004
        for run in w["runs"]:
            _ribbon_run(V, F, UV, run, w["width_m"] * 0.5 * s, w["z"], uv_tile, 1.0 / s)
    objects.append(api.mesh_object_from_pydata("street_road", V, F, col, macro_id=macro_id, uvs=UV).name)
    road_quads, mark_quads = len(F), 0

    if params.get("markings", True):
        Vw, Fw, Vy, Fy = [], [], [], []
        mw = float(params["marking_width_m"]) * s * 0.5
        dash, gap = float(params["dash_length_m"]) * s, float(params["dash_gap_m"]) * s
        for w in ways:
            lanes, ow = max(1, int(w["r"].get("lanes") or 1)), int(w["r"].get("oneway") or 0)
            hw = w["width_m"] * 0.5 * s
            lane_w, z = (2.0 * hw) / lanes, w["z"] + 0.008
            for run in w["runs"]:
                tang, norm, cum = _run_frames(run)
                for sgn in (-1.0, 1.0):
                    _strip_quads(Vw, Fw, run, tang, norm, cum, sgn * (hw - mw * 1.5), z, mw, 0.0, 0.0)
                if ow == 0:
                    _strip_quads(Vy, Fy, run, tang, norm, cum, 0.0, z + 0.0004, mw, 0.0, 0.0)
                    for k in range(1, max(1, lanes // 2)):
                        _strip_quads(Vw, Fw, run, tang, norm, cum, k * lane_w, z, mw, dash, gap)
                        _strip_quads(Vw, Fw, run, tang, norm, cum, -k * lane_w, z, mw, dash, gap)
                else:
                    for k in range(1, lanes):
                        _strip_quads(Vw, Fw, run, tang, norm, cum, -hw + k * lane_w, z, mw, dash, gap)
        if Fw:
            objects.append(api.mesh_object_from_pydata("street_lanes", Vw, Fw, col, macro_id=macro_id).name)
        if Fy:
            objects.append(api.mesh_object_from_pydata("street_lanes_yellow", Vy, Fy, col, macro_id=macro_id).name)
        mark_quads = len(Fw) + len(Fy)

    n_cw, Vc, Fc, UVc = 0, [], [], []
    z_cw = z0 + max(0, len(ways) - 1) * 0.0004 + 0.03
    for cw in params.get("crosswalks") or []:
        cx, cy = float(cw["center"][0]), float(cw["center"][1])
        ang = math.radians(float(cw["angle_deg"]))
        ux, uy = math.cos(ang), math.sin(ang)
        along, across = float(cw["depth_m"]) * s * 0.5, float(cw["span_m"]) * s * 0.5
        v_tile = max(1.0, round(float(cw["span_m"]) / 14.0))
        base = len(Vc)
        for (du, dv) in ((-along, -across), (along, -across), (along, across), (-along, across)):
            Vc.append((cx + ux * du - uy * dv, cy + uy * du + ux * dv, z_cw))
        Fc.append((base, base + 1, base + 2, base + 3))
        UVc.append([(0.0, 0.0), (1.0, 0.0), (1.0, v_tile), (0.0, v_tile)])
        n_cw += 1
    if Fc:
        objects.append(api.mesh_object_from_pydata("street_crosswalks", Vc, Fc, col, macro_id=macro_id, uvs=UVc).name)

    rng, models, veh_names, k = random.Random(int(params["seed"])), params.get("vehicle_models") or [], [], 0
    for ent in params.get("vehicle_plan") or []:
        cnt, nm = int(ent["count"]), ent["name"]
        if cnt <= 0 or not models:
            continue
        nf = ent.get("near") or [focus[0], focus[1]]
        rad = float(ent.get("radius", 24.0))
        cands = []
        for w in ways:
            if w["r"].get("name") != nm or w["r"].get("highway") not in ("trunk", "primary", "secondary", "tertiary", "residential"):
                continue
            for run in _clip_runs(w["pts"], (float(nf[0]), float(nf[1])), rad):
                rlen = sum(math.hypot(run[i + 1][0] - run[i][0], run[i + 1][1] - run[i][1]) for i in range(len(run) - 1))
                if rlen > 0.05:
                    cands.append((w, run, rlen))
        if not cands:
            api.warn("no road runs for vehicle plan %s" % nm)
            continue
        if len(cands) > cnt:
            cands.sort(key=lambda c: -c[2])
            cands = cands[:cnt]
            alloc = [1] * cnt
        else:
            total_len = sum(c[2] for c in cands)
            alloc = [max(1, int(round(cnt * c[2] / total_len))) for c in cands]
            while sum(alloc) < cnt:
                alloc[max(range(len(cands)), key=lambda i: cands[i][2])] += 1
            while sum(alloc) > cnt:
                idx = max((i for i in range(len(cands)) if alloc[i] > 1), key=lambda i: alloc[i], default=None)
                if idx is None:
                    break
                alloc[idx] -= 1
        for ci, (w, run, rlen) in enumerate(cands):
            tang, norm, cum = _run_frames(run)
            lanes, ow, width = max(1, int(w["r"].get("lanes") or 1)), int(w["r"].get("oneway") or 0), w["width_m"] * s
            for j in range(alloc[ci]):
                frac = (j + 0.5 + (rng.random() - 0.5) * 0.5) / alloc[ci]
                pos, td = _sample_run(run, tang, cum, max(0.0, min(rlen - 1e-4, frac * rlen)))
                sign = 1.0 if ow > 0 else (-1.0 if ow < 0 else (1.0 if j % 2 == 0 else -1.0))
                hx, hy = td[0] * sign, td[1] * sign
                nx, ny = -td[1], td[0]
                if lanes <= 1:
                    lat = 0.0
                elif ow == 0:
                    ld = max(1, lanes // 2)
                    lat = sign * (0.25 * width + (((j // 2) % ld) - (ld - 1) / 2.0) * (width / (2.0 * ld)))
                else:
                    lat = (-0.5 * width + (((j + k) % lanes) + 0.5) * (width / lanes)) * 0.86
                asset_id = models[(k + int(params["seed"])) % len(models)]
                tlen = VEHICLE_LEN_M.get(asset_id.rsplit("_", 1)[-1], 4.8) * s
                fwd = VEHICLE_FORWARD.get("quaternius" if "quaternius" in asset_id else "kenney")
                res = api.import_vehicle_asset(asset_id, "veh_%02d" % k, col, (pos[0] + nx * lat, pos[1] + ny * lat),
                                               math.atan2(hy, hx), tlen, z_ground=w["z"] + 0.002, forward=fwd, macro_id=macro_id)
                root = res["root"]
                root["lm_heading_x"], root["lm_heading_y"] = round(hx, 5), round(hy, 5)
                root["lm_asset"], root["lm_road"] = asset_id, nm or ""
                veh_names.append(root.name)
                k += 1
    api.update()
    return {"objects": objects, "roads": len(ways), "road_quads": road_quads, "marking_quads": mark_quads,
            "crosswalks": n_cw, "vehicles": veh_names, "vehicle_count": len(veh_names),
            "road_names_used": sorted({str(w["r"].get("name")) for w in ways}),
            "center_shift_m": [float(cs[0]), float(cs[1])], "focus": [focus[0], focus[1]]}
