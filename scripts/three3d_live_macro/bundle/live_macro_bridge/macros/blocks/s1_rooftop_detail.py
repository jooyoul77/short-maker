"""Stage 1 — rooftop_detail: seeded rooftop equipment on the near-camera OSM buildings —
water tanks (legs + cylinder + cone), HVAC units with fans, parapet rails and soft steam cards.
Uses the same OSM building selection/centering as s1.osm_city_block (© OpenStreetMap contributors, ODbL)."""
import math
import random

_P2 = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
SURVEYED = [("파크원 타워1", 333.0), ("NH금융타워(타워2)", 256.0), ("Three IFC", 284.0), ("Two IFC", 175.5),
            ("One IFC", 184.5), ("63빌딩", 249.0), ("전경련회관", 245.0), ("하나증권빌딩", 220.0),
            ("KRX한국거래소서울사무소", 105.0)]
BLOCK = {
    "id": "s1.rooftop_detail",
    "stage": 1,
    "version": "1.0.0",
    "summary": "카메라 근거리 OSM 건물 옥상에 물탱크·실외기(HVAC·팬)·난간(파라펫)·은은한 수증기 카드를 seed 기반 자동 배치",
    "params_schema": {
        "type": "object",
        "properties": {
            "source": {"type": "string", "minLength": 3, "maxLength": 300},
            "meter_scale": {"type": "number", "minimum": 0.001, "maximum": 100.0, "default": 0.05},
            "floor_height": {"type": "number", "minimum": 1.0, "maximum": 10.0, "default": 3.3},
            "fallback_height": {"type": "number", "minimum": 1.0, "maximum": 500.0, "default": 12.0},
            "origin_lat": {"type": ["number", "null"], "minimum": -90.0, "maximum": 90.0},
            "origin_lon": {"type": ["number", "null"], "minimum": -180.0, "maximum": 180.0},
            "max_buildings": {"type": "integer", "minimum": 1, "maximum": 10000, "default": 2000},
            "max_vertices": {"type": "integer", "minimum": 100, "maximum": 3000000, "default": 100000},
            "selection": {"type": "string", "enum": ["tallest", "nearest", "osm_id"], "default": "tallest"},
            "focus": dict(_P2, default=[0.0, 0.0]),
            "max_distance": {"type": "number", "minimum": 1.0, "maximum": 300.0, "default": 30.0},
            "min_roof_area_m2": {"type": "number", "minimum": 20.0, "maximum": 50000.0, "default": 600.0},
            "min_height_m": {"type": "number", "minimum": 0.0, "maximum": 500.0, "default": 0.0},
            "max_roofs": {"type": "integer", "minimum": 1, "maximum": 120, "default": 24},
            "tanks_per_roof": {"type": "integer", "minimum": 0, "maximum": 4, "default": 1},
            "hvac_per_roof": {"type": "integer", "minimum": 0, "maximum": 5, "default": 1},
            "tank_prob": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.85},
            "hvac_prob": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.9},
            "parapet": {"type": "boolean", "default": True},
            "parapet_height_m": {"type": "number", "minimum": 0.4, "maximum": 3.0, "default": 1.1},
            "steam_ratio": {"type": "number", "minimum": 0.0, "maximum": 1.0, "default": 0.3},
            "max_steam": {"type": "integer", "minimum": 0, "maximum": 24, "default": 6},
            "steam_height_m": {"type": "number", "minimum": 4.0, "maximum": 50.0, "default": 16.0},
            "steam_width_m": {"type": "number", "minimum": 1.5, "maximum": 20.0, "default": 5.0},
            "collection": {"type": "string", "default": "ROOFTOP", "maxLength": 64},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 7712},
        },
        "required": ["source"], "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 90,
}


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.rooftop_detail", macro_id=macro_id)
    data = api.json_read(params["source"])
    s = float(params["meter_scale"])
    overrides = [{"exact_name": n, "height": h} for n, h in SURVEYED]
    picked = api.osm_pick_buildings(
        data, origin_lat=params.get("origin_lat"), origin_lon=params.get("origin_lon"),
        floor_height=params["floor_height"], fallback_height=params["fallback_height"],
        overrides=overrides, max_buildings=params["max_buildings"], max_vertices=params["max_vertices"],
        selection=params["selection"], center=True, skip_roofs=True)
    fx, fy = float(params["focus"][0]), float(params["focus"][1])
    maxd, min_area = float(params["max_distance"]), float(params["min_roof_area_m2"])
    roofs = []
    for b in picked["buildings"]:
        if b["area_m2"] < min_area or b["height"] < float(params["min_height_m"]):
            continue
        cx, cy = b["centroid_m"][0] * s, b["centroid_m"][1] * s
        d = math.hypot(cx - fx, cy - fy)
        if d <= maxd:
            roofs.append({"b": b, "cx": cx, "cy": cy, "dist": d})
    roofs.sort(key=lambda r: r["dist"])
    roofs = roofs[:int(params["max_roofs"])]
    if not roofs:
        raise api.error("E_DATA", "no rooftop matched filters near focus", path="focus")

    col = params.get("collection", "ROOFTOP")
    seed = int(params["seed"])
    Vt, Ft, Vm, Fm, Vp, Fp, Vs, Fs, UVs = [], [], [], [], [], [], [], [], []
    n_tanks = n_hvac = n_steam = 0
    ph = float(params["parapet_height_m"]) * s
    for rr in roofs:
        b, rng = rr["b"], random.Random(seed + int(rr["b"]["bid"]) * 37)
        bz = b["height"] * s
        ring = [(p[0] * s, p[1] * s) for p in b["xy"]]
        if params.get("parapet", True):
            for i in range(len(ring)):
                p1, p2 = ring[i], ring[(i + 1) % len(ring)]
                if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 0.03:
                    api.append_quad(Vp, Fp, [(p1[0], p1[1], bz), (p2[0], p2[1], bz),
                                             (p2[0], p2[1], bz + ph), (p1[0], p1[1], bz + ph)])
        max_off = min(b["inradius_m"] * 0.55, 12.0) * s

        def _spot():
            a, r = rng.uniform(0.0, 2.0 * math.pi), rng.uniform(0.0, max_off)
            return rr["cx"] + math.cos(a) * r, rr["cy"] + math.sin(a) * r

        if rng.random() < float(params["tank_prob"]):
            for _ in range(int(params["tanks_per_roof"])):
                x, y = _spot()
                tr = rng.uniform(2.5, 3.2) * s
                leg_h, body_h, cone_h = 1.6 * s, rng.uniform(3.2, 4.0) * s, 1.3 * s
                for (lx, ly) in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    api.append_box(Vm, Fm, (x + lx * tr * 0.62, y + ly * tr * 0.62, bz + leg_h * 0.5),
                                   (0.5 * s, 0.5 * s, leg_h))
                api.append_cylinder(Vt, Ft, (x, y, bz + leg_h), tr, body_h, segs=10)
                api.append_cylinder(Vm, Fm, (x, y, bz + leg_h + body_h), tr * 1.08, cone_h, segs=10, top_radius=0.0)
                n_tanks += 1
        if rng.random() < float(params["hvac_prob"]):
            for _ in range(int(params["hvac_per_roof"])):
                x, y = _spot()
                w, d, h = rng.uniform(4.2, 5.4) * s, rng.uniform(2.8, 3.6) * s, rng.uniform(1.8, 2.4) * s
                rot = rng.uniform(0.0, math.pi)
                api.append_box(Vm, Fm, (x, y, bz + h * 0.5 + 0.02), (w, d, h), rot_z=rot)
                api.append_cylinder(Vm, Fm, (x, y, bz + h + 0.02), min(w, d) * 0.36, 0.2 * s, segs=8)
                n_hvac += 1
        if n_steam < int(params["max_steam"]) and rng.random() < float(params["steam_ratio"]):
            x, y = _spot()
            w = float(params["steam_width_m"]) * s * rng.uniform(0.85, 1.2)
            h = float(params["steam_height_m"]) * s * rng.uniform(0.8, 1.15)
            z0, z1 = bz + 0.03, bz + h
            for (ax, ay, bx, by) in ((x - w * 0.5, y, x + w * 0.5, y), (x, y - w * 0.5, x, y + w * 0.5)):
                base = len(Vs)
                Vs.extend([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)])
                Fs.append((base, base + 1, base + 2, base + 3))
                UVs.append([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)])
            n_steam += 1

    objects = []
    mat_tank = api.build_principled_material("MAT_roof_tank", base_color="#C9CDD2", metallic=0.3, roughness=0.45,
                                             block="s1.rooftop_detail", macro_id=macro_id)
    mat_metal = api.build_principled_material("MAT_roof_metal", base_color="#515862", metallic=0.65, roughness=0.42,
                                              block="s1.rooftop_detail", macro_id=macro_id)
    mat_conc = api.build_principled_material("MAT_roof_parapet", base_color="#9AA0A7", metallic=0.05, roughness=0.72,
                                             block="s1.rooftop_detail", macro_id=macro_id)
    mat_steam = api.build_steam_material("MAT_roof_steam", color="#F2F5F8", alpha=0.42, noise_scale=2.6,
                                         block="s1.rooftop_detail", macro_id=macro_id)
    if Ft:
        objects.append(api.mesh_object_from_pydata("rooftop_tanks", Vt, Ft, col, macro_id=macro_id, material=mat_tank, smooth=True).name)
    if Fm:
        objects.append(api.mesh_object_from_pydata("rooftop_metal", Vm, Fm, col, macro_id=macro_id, material=mat_metal).name)
    if Fp:
        objects.append(api.mesh_object_from_pydata("rooftop_parapet", Vp, Fp, col, macro_id=macro_id, material=mat_conc).name)
    if Fs:
        objects.append(api.mesh_object_from_pydata("rooftop_steam", Vs, Fs, col, macro_id=macro_id, material=mat_steam, uvs=UVs).name)
    api.update()
    return {"objects": objects, "roofs": len(roofs), "tanks": n_tanks, "hvacs": n_hvac, "steam_cards": n_steam * 2,
            "parapet_quads": len(Fp), "roof_list": [{"name": r["b"]["name"], "height_m": round(r["b"]["height"], 1),
                                                    "distance": round(r["dist"], 2), "area_m2": round(r["b"]["area_m2"], 1)}
                                                   for r in roofs[:12]]}
