#!/usr/bin/env python3
"""Fetch ONE real OpenStreetMap extract for Yeouido (Seoul) and cache it as
normalized building-footprint JSON for the `s1.osm_city_block` macro block.

Data: © OpenStreetMap contributors, ODbL 1.0 (https://www.openstreetmap.org/copyright)

Why the main OSM API instead of Overpass? The public Overpass mirrors were all
down/erroring on 2026-12-18 (overpass-api.de 406/502, kumi.systems / private.coffee
SQLite errors, mail.ru 504, openstreetmap.fr 403). The OSM main API 0.6 `/map`
endpoint returns the same real OSM data (nodes/ways/relations with tags) for a
small bbox (limit 0.25 deg^2; our bbox is ~0.0007 deg^2) in a single GET, which
we cache once — no per-run network calls from Blender.

Usage:
    python scripts/three3d_osm_yeouido_fetch.py               # use cached XML or fetch once
    python scripts/three3d_osm_yeouido_fetch.py --xml <file> --out <json>
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
BBOX = {"min_lon": 126.9100, "min_lat": 37.5180, "max_lon": 126.9480, "max_lat": 37.5370}
ORIGIN = {"lat": 37.527, "lon": 126.927}
API_URL = ("https://api.openstreetmap.org/api/0.6/map?bbox=%s,%s,%s,%s"
           % (BBOX["min_lon"], BBOX["min_lat"], BBOX["max_lon"], BBOX["max_lat"]))
USER_AGENT = "yeouido-3d-studio/1.0 (one-off OSM cache for a Blender city macro; +https://www.openstreetmap.org/copyright)"
TAG_KEYS = ("name", "name:en", "name:ko", "building", "building:part", "building:levels",
            "height", "roof:levels", "min_height", "amenity", "tourism", "office",
            "wikidata", "addr:street")


def now_kst():
    return datetime.now(KST).isoformat(timespec="seconds")


def parse_height(value):
    if value is None:
        return None
    s = str(value).strip().lower().replace(",", ".")
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*(m|ft|feet|')?", s)
    if not m:
        return None
    v = float(m.group(1))
    unit = m.group(2) or ""
    if unit in ("ft", "feet", "'"):
        v = v * 0.3048
    return round(v, 2) if v > 0 else None


def parse_levels(value):
    if value is None:
        return None
    s = str(value).strip().lower().replace(",", ".")
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    v = float(m.group(1))
    return v if v > 0 else None


def ring_area_m2(coords):
    lat0 = math.radians(ORIGIN["lat"])
    pts = [((lo - ORIGIN["lon"]) * 111320.0 * math.cos(lat0), (la - ORIGIN["lat"]) * 110540.0)
           for lo, la in coords]
    a = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def assemble_outer_ring(way_ids, ways):
    """Join member way node-lists into one closed outer ring (ignoring stitching order)."""
    segs = []
    for wid in way_ids:
        nds = ways.get(str(wid), (None, []))[1]
        if len(nds) >= 2:
            segs.append(list(nds))
    ring = []
    while segs:
        seg = segs.pop(0)
        if not ring:
            ring = seg
        else:
            if ring[-1] == seg[0]:
                ring.extend(seg[1:])
            elif ring[-1] == seg[-1]:
                ring.extend(list(reversed(seg))[1:])
            elif ring[0] == seg[-1]:
                ring = seg[:-1] + ring
            elif ring[0] == seg[0]:
                ring = list(reversed(seg))[:-1] + ring
            else:
                segs.append(seg)  # try again after another segment is attached
                if len(segs) == 1 and segs[0] is seg:
                    break
                continue
        # repeatedly absorb any segment that now attaches
        changed = True
        while changed and segs:
            changed = False
            for i, s in enumerate(list(segs)):
                if ring[-1] == s[0]:
                    ring.extend(s[1:]); segs.pop(i); changed = True
                elif ring[-1] == s[-1]:
                    ring.extend(list(reversed(s))[1:]); segs.pop(i); changed = True
                elif ring[0] == s[-1]:
                    ring = s[:-1] + ring; segs.pop(i); changed = True
                elif ring[0] == s[0]:
                    ring = list(reversed(s))[:-1] + ring; segs.pop(i); changed = True
        if ring and ring[0] == ring[-1]:
            break
    if ring and ring[0] == ring[-1]:
        ring = ring[:-1]
    return ring


def parse_osm(xml_path):
    root = ET.parse(str(xml_path)).getroot()
    nodes, ways, rels = {}, {}, {}
    generator = root.attrib.get("generator", "")
    for el in root:
        if el.tag == "node":
            try:
                nodes[el.attrib["id"]] = (float(el.attrib["lat"]), float(el.attrib["lon"]))
            except Exception:
                pass
        elif el.tag == "way":
            tags = {c.attrib["k"]: c.attrib["v"] for c in el if c.tag == "tag"}
            nds = [c.attrib["ref"] for c in el if c.tag == "nd"]
            ways[el.attrib["id"]] = (tags, nds)
        elif el.tag == "relation":
            tags = {c.attrib["k"]: c.attrib["v"] for c in el if c.tag == "tag"}
            mem = [(c.attrib["type"], c.attrib["ref"], c.attrib.get("role", ""))
                   for c in el if c.tag == "member"]
            rels[el.attrib["id"]] = (tags, mem)

    features = []
    skipped = {"too_small": 0, "missing_nodes": 0, "unclosed": 0}

    def add_feature(osm_id, kind, tags, nds):
        if len(nds) < 3:
            skipped["unclosed"] += 1
            return
        coords = []
        for nid in nds:
            ll = nodes.get(str(nid))
            if ll is None:
                skipped["missing_nodes"] += 1
                return
            coords.append([round(ll[1], 7), round(ll[0], 7)])
        if coords[0] == coords[-1]:
            coords = coords[:-1]
        if len(coords) < 3 or len({tuple(c) for c in coords}) < 3:
            skipped["too_small"] += 1
            return
        if ring_area_m2(coords) < 4.0:
            skipped["too_small"] += 1
            return
        t = {k: tags[k] for k in TAG_KEYS if k in tags}
        features.append({
            "osm_id": "%s/%s" % (kind, osm_id),
            "kind": kind,
            "name": tags.get("name") or tags.get("name:en") or None,
            "building": tags.get("building"),
            "building_part": tags.get("building:part") == "yes",
            "height": parse_height(tags.get("height")),
            "levels": parse_levels(tags.get("building:levels")),
            "coords": coords,
            "tags": t,
        })

    for wid, (tags, nds) in ways.items():
        if not tags.get("building"):
            continue
        add_feature(wid, "way", tags, nds)

    for rid, (tags, mem) in rels.items():
        if tags.get("type") != "multipolygon" or not tags.get("building"):
            continue
        outer = [m[1] for m in mem if m[0] == "way" and m[2] in ("outer", "")]
        inner = [m[1] for m in mem if m[0] == "way" and m[2] == "inner"]
        if not outer:
            continue
        ring = assemble_outer_ring(outer, ways)
        add_feature(rid, "relation", tags, ring)
        if inner:
            features[-1]["inner_rings"] = len(inner)

    features.sort(key=lambda f: f["osm_id"])
    return features, skipped, generator


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--xml", default="", help="local OSM XML extract (normally fetched once and reused)")
    ap.add_argument("--out", default="", help="output normalized JSON path")
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args(argv)
    here = Path(__file__).resolve().parent
    xml_path = Path(a.xml) if a.xml else here.parent / "downloads" / "osm_yeouido_cache" / "osm_map_yeouido.xml"
    out_path = Path(a.out) if a.out else here / "assets" / "osm" / "yeouido_buildings.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fetched_now = False
    if not xml_path.is_file():
        if a.no_fetch:
            print("XML missing and --no-fetch given: %s" % xml_path); return 2
        xml_path.parent.mkdir(parents=True, exist_ok=True)
        print("[fetch] %s" % API_URL)
        req = urllib.request.Request(API_URL, headers={"User-Agent": USER_AGENT})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = resp.read()
            print("[fetch] HTTP %s %d bytes in %.1fs" % (resp.status, len(data), time.time() - t0))
        xml_path.write_bytes(data)
        fetched_now = True
    else:
        print("[cache] using %s (%d bytes)" % (xml_path, xml_path.stat().st_size))

    features, skipped, generator = parse_osm(xml_path)
    with_h = sum(1 for f in features if f.get("height"))
    with_l = sum(1 for f in features if f.get("levels"))
    with_n = sum(1 for f in features if f.get("name"))
    parts = sum(1 for f in features if f.get("building_part"))
    out = {
        "schema": "yeouido_osm_buildings_v1",
        "title": "Yeouido (Seoul) OSM building footprints — cached once for s1.osm_city_block",
        "source": "OpenStreetMap main API 0.6 /map extract (overpass mirrors were down 2026-12-18)",
        "source_url": API_URL,
        "generator": generator,
        "fetched_at": now_kst(),
        "bbox": BBOX,
        "origin": ORIGIN,
        "license": "ODbL-1.0",
        "attribution": "© OpenStreetMap contributors · https://www.openstreetmap.org/copyright",
        "counts": {
            "total": len(features), "ways": sum(1 for f in features if f["kind"] == "way"),
            "relations": sum(1 for f in features if f["kind"] == "relation"),
            "with_height": with_h, "with_levels": with_l, "with_name": with_n,
            "building_parts": parts, "skipped": skipped,
        },
        "features": features,
    }
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"out": str(out_path), "bytes": out_path.stat().st_size, "fetched_now": fetched_now,
                      "counts": out["counts"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
