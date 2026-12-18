"""Stage 1 — osm_city_block: real OSM building footprints -> one extruded bpy mesh.

Reads the cached Yeouido OSM JSON (assets/osm/yeouido_buildings.json, © OpenStreetMap
contributors, ODbL) through api.json_read, projects lon/lat to local meters around
origin_lat/lon (equirectangular), center-aligns the footprint bbox and extrudes each
polygon with height = landmark override > height tag > levels*floor_height > fallback.
Landmarks (Parc.1 333 m, Three IFC 284 m, 63 Building 249 m, FKI 245 m, TP Tower
220 m, KRX 105 m) are overridden to surveyed heights by exact name.
"""
import bpy

BLOCK = {
    "id": "s1.osm_city_block",
    "stage": 1,
    "version": "1.0.0",
    "summary": "OSM 건물 JSON 캐시 → 실제 좌표 로컬 미터 투영·중심 정렬 후 bpy 메시 압출(층고 3.3m 기본, 랜드마크 실측 override, max_buildings/max_vertices 상한)",
    "params_schema": {
        "type": "object",
        "properties": {
            "source": {"type": "string", "minLength": 3, "maxLength": 300},
            "origin_lat": {"type": ["number", "null"], "minimum": -90.0, "maximum": 90.0},
            "origin_lon": {"type": ["number", "null"], "minimum": -180.0, "maximum": 180.0},
            "floor_height": {"type": "number", "minimum": 1.0, "maximum": 10.0, "default": 3.3},
            "fallback_height": {"type": "number", "minimum": 1.0, "maximum": 500.0, "default": 12.0},
            "max_buildings": {"type": "integer", "minimum": 1, "maximum": 10000, "default": 2000},
            "max_vertices": {"type": "integer", "minimum": 100, "maximum": 3000000, "default": 100000},
            "meter_scale": {"type": "number", "minimum": 0.001, "maximum": 100.0, "default": 1.0},
            "selection": {"type": "string", "enum": ["tallest", "nearest", "osm_id"], "default": "tallest"},
            "center": {"type": "boolean", "default": True},
            "apply_landmark_overrides": {"type": "boolean", "default": True},
            "landmarks": {
                "type": "array", "maxItems": 64,
                "items": {
                    "type": "object",
                    "properties": {
                        "osm_id": {"type": "string", "maxLength": 64},
                        "name_contains": {"type": "string", "minLength": 1, "maxLength": 80},
                        "height": {"type": "number", "minimum": 1.0, "maximum": 900.0},
                    },
                    "additionalProperties": False,
                },
                "default": [],
            },
            "collection": {"type": "string", "default": "OSM_BUILDINGS", "maxLength": 64},
            "skip_roofs": {"type": "boolean", "default": True},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647, "default": 4102},
        },
        "required": ["source"],
        "additionalProperties": False,
    },
    "requires_macro_id": True,
    "mutates": True,
    "timeout_sec": 120,
}

# Surveyed heights (m) — exact OSM `name` match, applied after height/levels fallback.
SURVEYED_LANDMARKS = [
    ("파크원 타워1", 333.0),
    ("NH금융타워(타워2)", 256.0),
    ("Three IFC", 284.0),
    ("Two IFC", 175.5),
    ("One IFC", 184.5),
    ("63빌딩", 249.0),
    ("전경련회관", 245.0),
    ("하나증권빌딩", 220.0),
    ("KRX한국거래소서울사무소", 105.0),
]


def _override_for(feat, overrides):
    oid = feat.get("osm_id")
    name = feat.get("name") or ""
    best = None
    for ov in overrides:
        if ov.get("osm_id") and ov["osm_id"] == oid:
            return ov
        if ov.get("exact_name") and ov["exact_name"] == name:
            best = ov
        elif ov.get("name_contains") and ov["name_contains"] in name:
            if best is None:
                best = ov
    return best


def apply(api, params, ctx):
    macro_id = ctx["macro_id"]
    api.remove_owned(block="s1.osm_city_block", macro_id=macro_id, include_materials=False)
    data = api.json_read(params["source"])
    feats = data.get("features") if isinstance(data, dict) else None
    if not isinstance(feats, list) or not feats:
        raise api.error("E_JSON", "OSM json has no features: %s" % params["source"], path="source")
    meta_origin = data.get("origin") or {}
    origin_lat = params.get("origin_lat")
    origin_lon = params.get("origin_lon")
    if origin_lat is None:
        origin_lat = meta_origin.get("lat", data.get("bbox", {}).get("min_lat", 37.527))
    if origin_lon is None:
        origin_lon = meta_origin.get("lon", data.get("bbox", {}).get("min_lon", 126.927))
    floor_h = float(params["floor_height"])
    fallback = float(params["fallback_height"])
    overrides = []
    if params.get("apply_landmark_overrides", True):
        overrides.extend({"exact_name": n, "height": h} for n, h in SURVEYED_LANDMARKS)
    for ov in params.get("landmarks") or []:
        item = dict(ov)
        if item.get("osm_id"):
            item["osm_id"] = item["osm_id"] if "/" in item["osm_id"] else "way/" + item["osm_id"]
        overrides.append(item)

    candidates, skipped, applied = [], 0, []
    for idx, f in enumerate(feats):
        if params.get("skip_roofs", True) and f.get("building") == "roof":
            skipped += 1
            continue
        coords = f.get("coords") or []
        if len(coords) < 3:
            skipped += 1
            continue
        try:
            xy = [api.geo_project(c[1], c[0], origin_lat, origin_lon) for c in coords]
            h = None
            ov = _override_for(f, overrides)
            if ov and ov.get("height") is not None:
                h = float(ov["height"])
            elif f.get("height"):
                h = float(f["height"])
            elif f.get("levels"):
                h = float(f["levels"]) * floor_h
            else:
                h = fallback
        except Exception as e:  # noqa: BLE001
            if getattr(e, "code", None):
                raise
            skipped += 1
            continue
        if not (h > 0.0):
            skipped += 1
            continue
        if params.get("skip_roofs", True) and f.get("building") == "roof":
            continue
        candidates.append({"idx": idx, "xy": xy, "height": h, "osm_id": f.get("osm_id") or "",
                           "name": f.get("name") or "", "override": bool(ov and ov.get("height") is not None)})
    if not candidates:
        raise api.error("E_COORDS", "no valid building footprint in %s" % params["source"], path="source")

    xs = [p[0] for c in candidates for p in c["xy"]]
    ys = [p[1] for c in candidates for p in c["xy"]]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    if params.get("center", True):
        for c in candidates:
            c["xy"] = [[p[0] - cx, p[1] - cy] for p in c["xy"]]
    selection = params["selection"]
    if selection == "tallest":
        candidates.sort(key=lambda c: (-c["height"], c["osm_id"]))
    elif selection == "nearest":
        candidates.sort(key=lambda c: (abs(c["xy"][0][0]) + abs(c["xy"][0][1]), c["osm_id"]))
    else:
        candidates.sort(key=lambda c: c["osm_id"])

    max_b = int(params["max_buildings"])
    max_v = int(params["max_vertices"])
    chosen, vcount = [], 0
    for c in candidates:
        n = len(c["xy"])
        if len(chosen) >= max_b:
            api.warn("max_buildings=%d reached; %d more skipped" % (max_b, len(candidates) - len(chosen)))
            break
        if vcount + n * 2 > max_v:
            api.warn("max_vertices=%d reached at %d buildings" % (max_v, len(chosen)))
            break
        c["bid"] = len(chosen) + 1
        chosen.append(c)
        vcount += n * 2
        if c["override"]:
            applied.append({"osm_id": c["osm_id"], "name": c["name"], "height": round(c["height"], 2)})

    built = api.build_extruded_city_mesh(macro_id, chosen, meter_scale=float(params["meter_scale"]))
    obj = bpy.data.objects.new(macro_id, built["mesh"])
    col = api.ensure_collection(params.get("collection", "OSM_BUILDINGS"))
    api.link_object(obj, col)
    api.tag_new_object(obj, macro_id=macro_id)
    obj["lm_buildings"] = int(built["buildings"])
    obj["lm_osm_source"] = str(data.get("source") or "")
    obj["lm_osm_license"] = str(data.get("license") or "ODbL-1.0")
    api.update()
    s = float(params["meter_scale"])
    bx = [p[0] * s for c in chosen for p in c["xy"]]
    by = [p[1] * s for c in chosen for p in c["xy"]]
    bounds = {"x": [round(min(bx), 3), round(max(bx), 3)], "y": [round(min(by), 3), round(max(by), 3)],
              "z": [0.0, round(max(c["height"] for c in chosen) * s, 3)]}
    return {"objects": [obj.name], "buildings": int(built["buildings"]),
            "vertices": int(built["vertices"]), "faces": int(built["faces"]),
            "skipped": skipped + int(built["skipped"]),
            "max_height_m": round(max(c["height"] for c in chosen), 2),
            "min_height_m": round(min(c["height"] for c in chosen), 2),
            "landmarks_applied": applied, "bounds": bounds,
            "origin": {"lat": origin_lat, "lon": origin_lon}, "center_shift_m": [round(cx, 2), round(cy, 2)],
            "meter_scale": s, "uv_ok": bool(built["uv_ok"]),
            "license": data.get("license") or "ODbL-1.0",
            "attribution": data.get("attribution") or "© OpenStreetMap contributors"}
