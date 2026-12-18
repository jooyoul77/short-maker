#!/usr/bin/env python3
"""Extract a compact Yeouido road network cache from the already-downloaded
OpenStreetMap XML extract (downloads/osm_yeouido_cache/osm_map_yeouido.xml) for
the `s1.street_detail` / `s4.traffic_stream` macros.

Data: © OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright)
No network call: it only parses the cached OSM /map XML.

Usage:
    python scripts/three3d_osm_yeouido_roads.py --out <bundle>/assets/osm/yeouido_roads.json
"""
from __future__ import annotations

import argparse
import json
import math
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ORIGIN = {"lat": 37.527, "lon": 126.927}
HIGHWAY_ALLOW = ("trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
                 "tertiary", "tertiary_link", "residential", "unclassified", "living_street")
DEFAULT_LANES = {"trunk": 4, "trunk_link": 1, "primary": 4, "primary_link": 1, "secondary": 2,
                 "secondary_link": 1, "tertiary": 2, "tertiary_link": 1, "residential": 1,
                 "unclassified": 1, "living_street": 1}
LANE_WIDTH_M = 3.3


def proj(lat, lon):
    x = (lon - ORIGIN["lon"]) * 111320.0 * math.cos(math.radians(ORIGIN["lat"]))
    y = (lat - ORIGIN["lat"]) * 110540.0
    return x, y


def parse_int(v):
    if v is None:
        return None
    import re
    m = re.search(r"(\d+)", str(v))
    return int(m.group(1)) if m else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default="")
    ap.add_argument("--buildings", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--half_extent_units", type=float, default=72.0)
    ap.add_argument("--meter_scale", type=float, default=0.05)
    a = ap.parse_args(argv)
    repo = Path(__file__).resolve().parent.parent
    xml_path = Path(a.xml) if a.xml else repo / "downloads" / "osm_yeouido_cache" / "osm_map_yeouido.xml"
    bundle = repo / "scripts" / "three3d_live_macro" / "bundle"
    bpath = Path(a.buildings) if a.buildings else bundle / "assets" / "osm" / "yeouido_buildings.json"
    out = Path(a.out) if a.out else bundle / "assets" / "osm" / "yeouido_roads.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    # Same center-shift as s1.osm_city_block: bbox center of all candidate footprints (meters).
    b = json.loads(bpath.read_text(encoding="utf-8"))
    xs, ys = [], []
    for f in b.get("features") or []:
        if f.get("building") == "roof":
            continue
        coords = f.get("coords") or []
        if len(coords) < 3:
            continue
        for c in coords:
            x, y = proj(c[1], c[0])
            xs.append(x); ys.append(y)
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    s = float(a.meter_scale)

    root = ET.parse(str(xml_path)).getroot()
    nodes, ways = {}, {}
    for el in root:
        if el.tag == "node":
            nodes[el.attrib["id"]] = (float(el.attrib["lat"]), float(el.attrib["lon"]))
        elif el.tag == "way":
            tags = {c.attrib["k"]: c.attrib["v"] for c in el if c.tag == "tag"}
            nds = [c.attrib["ref"] for c in el if c.tag == "nd"]
            ways[el.attrib["id"]] = (tags, nds)

    roads, skipped = [], {"class": 0, "tunnel": 0, "far": 0, "short": 0}
    names = {}
    for wid, (tags, nds) in ways.items():
        hw = tags.get("highway")
        if hw not in HIGHWAY_ALLOW:
            skipped["class"] += 1
            continue
        if tags.get("tunnel") in ("yes", "culvert") or tags.get("location") == "underground":
            skipped["tunnel"] += 1
            continue
        pts = []
        inside = False
        for nid in nds:
            ll = nodes.get(nid)
            if ll is None:
                continue
            x, y = proj(ll[0], ll[1])
            ux, uy = (x - cx) * s, (y - cy) * s
            if abs(ux) <= a.half_extent_units and abs(uy) <= a.half_extent_units:
                inside = True
            pts.append([round(ll[1], 7), round(ll[0], 7)])
        if len(pts) < 2:
            skipped["short"] += 1
            continue
        if not inside:
            skipped["far"] += 1
            continue
        lanes = parse_int(tags.get("lanes"))
        if not lanes or lanes < 1:
            lanes = DEFAULT_LANES.get(hw, 1)
        lanes = max(1, min(8, lanes))
        ow = str(tags.get("oneway", "")).lower()
        oneway = -1 if ow == "-1" else (1 if ow in ("yes", "true", "1") else 0)
        width_m = round(min(26.0, max(3.5, lanes * LANE_WIDTH_M)), 2)
        name = tags.get("name") or None
        roads.append({"osm_id": "way/%s" % wid, "name": name, "highway": hw, "lanes": lanes,
                      "oneway": oneway, "width_m": width_m, "coords": pts,
                      "bridge": tags.get("bridge") == "yes"})
        if name:
            names[name] = names.get(name, 0) + 1
    roads.sort(key=lambda r: (r.get("name") or "~", r["osm_id"]))
    out_obj = {
        "schema": "yeouido_osm_roads_v1",
        "title": "Yeouido (Seoul) OSM road centerlines — cached once for s1.street_detail / s4.traffic_stream",
        "source": "OpenStreetMap main API 0.6 /map extract (cached XML, parsed offline)",
        "generator": root.attrib.get("generator", ""),
        "fetched_at": datetime.now(KST).isoformat(timespec="seconds"),
        "bbox": b.get("bbox"),
        "origin": ORIGIN,
        "center_shift_m": [round(cx, 4), round(cy, 4)],
        "meter_scale": s,
        "lane_width_m": LANE_WIDTH_M,
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors · https://www.openstreetmap.org/copyright",
        "counts": {"ways": len(roads), "named": len(names), "skipped": skipped},
        "roads": roads,
    }
    out.write_text(json.dumps(out_obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    top = sorted(names.items(), key=lambda kv: -kv[1])[:12]
    print(json.dumps({"out": str(out), "bytes": out.stat().st_size, "counts": out_obj["counts"],
                      "center_shift_m": out_obj["center_shift_m"], "top_names": top}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
