#!/usr/bin/env python3
"""Build assets/catalog.json (machine-readable asset truth) from the installed
CC0 asset bundle under <studio>/assets.

    python build_catalog.py --studio <studio_dir> [--out <catalog.json>]

Scans the real folders (not a hardcoded list):
  materials/<group>/acg_<ID>_2K-JPG/   ambientCG PBR JPG set (incl. RoadLines decals -> opacity map)
  materials/<group>/ph_<id>_2K/        Poly Haven blend + textures bundle
  hdri/<group>/ph_<id>_<RES>.hdr       Poly Haven HDRI
  models/<category>/<pack>/...         CC0 3D model packs (glb/gltf/fbx/obj/blend) -> one entry per model
Licenses come from assets/_licenses/LICENSE_MAP.csv (CC0 1.0 Universal -> CC0-1.0).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _norm_license(s: str) -> str:
    s = (s or "").strip()
    if "CC0" in s.upper():
        return "CC0-1.0"
    if "4.0" in s and "BY" in s.upper():
        return "CC-BY-4.0"
    return s or "unknown"


def _load_license_map(assets_dir: Path):
    p = assets_dir / "_licenses" / "LICENSE_MAP.csv"
    rows = {}
    if not p.exists():
        return rows
    with open(p, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (row.get("path") or "").replace("\\", "/").strip()
            if key:
                rows[key] = row
    return rows


def _am_cg_asset(assets_dir: Path, d: Path, lic_row: dict):
    rel = d.relative_to(assets_dir).as_posix()
    group = d.parent.name
    files = {p.name: p for p in d.iterdir() if p.is_file()}
    maps = {}
    for key, suffix in (("color", "_Color.jpg"), ("normal", "_NormalGL.jpg"), ("roughness", "_Roughness.jpg"),
                        ("metalness", "_Metalness.jpg"), ("ao", "_AmbientOcclusion.jpg"),
                        ("emission", "_Emission.jpg"), ("displacement", "_Displacement.jpg"),
                        ("opacity", "_Opacity.jpg")):
        hits = [n for n in files if n.endswith(suffix)]
        if hits:
            maps[key] = sorted(hits)[0]
    blends = [n for n in files if n.endswith(".blend")]
    sha = {}
    for k, n in maps.items():
        sha[n] = _sha256(d / n)
    lr = lic_row or {}
    return {
        "asset_id": d.name,
        "kind": "material",
        "category": group,
        "source": lr.get("source") or "ambientCG",
        "source_url": lr.get("source_url") or ("https://ambientcg.com/a/" + d.name.split("_")[1] if d.name.startswith("acg_") else ""),
        "license": _norm_license(lr.get("license") or "CC0 1.0 Universal"),
        "attribution_required": False,
        "attribution": None,
        "format": "pbr_jpg_2k",
        "path": rel,
        "maps": maps,
        "blend": blends[0] if blends else None,
        "sha256": sha,
        "tags": (["material", "pbr", "2k", group, "cc0"]
                 + (["emissive"] if "emission" in maps else [])
                 + (["decal"] if "opacity" in maps else [])),
        "has_metalness": "metalness" in maps,
        "has_ao": "ao" in maps,
        "has_emission": "emission" in maps,
        "has_opacity": "opacity" in maps,
    }


def _ph_texture_asset(assets_dir: Path, d: Path, lic_row: dict):
    rel = d.relative_to(assets_dir).as_posix()
    group = d.parent.name
    files = [p for p in d.rglob("*") if p.is_file() and p.name != ".DS_Store"]
    blends = [p for p in files if p.suffix.lower() == ".blend"]
    tex = [p for p in files if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".exr", ".tif", ".tiff")]
    maps = {}
    for p in tex:
        n = p.name.lower()
        relp = p.relative_to(d).as_posix()
        if "_diff_" in n or n.endswith("_diff.jpg"):
            maps["color"] = relp
        elif "_rough_" in n:
            maps["roughness"] = relp
        elif "_nor_gl_" in n or "_nor_" in n:
            maps["normal"] = relp
        elif "_disp_" in n:
            maps["displacement"] = relp
        elif "_ao_" in n:
            maps["ao"] = relp
    sha = {}
    for p in [blends[0]] if blends else []:
        sha[p.name] = _sha256(p)
    for k, relp in maps.items():
        sha[relp] = _sha256(d / relp)
    lr = lic_row or {}
    return {
        "asset_id": d.name,
        "kind": "material",
        "category": group,
        "source": lr.get("source") or "Poly Haven",
        "source_url": lr.get("source_url") or "",
        "license": _norm_license(lr.get("license") or "CC0 1.0 Universal"),
        "attribution_required": False,
        "attribution": None,
        "format": "pbr_bundle_2k",
        "path": rel,
        "maps": maps,
        "blend": blends[0].relative_to(d).as_posix() if blends else None,
        "sha256": sha,
        "tags": ["material", "pbr", "2k", group, "cc0"],
        "author": lr.get("author") or "",
    }


def _hdri_asset(assets_dir: Path, p: Path, lic_row: dict):
    rel = p.relative_to(assets_dir).as_posix()
    group = p.parent.name
    stem = p.stem
    res = "4k" if stem.lower().endswith("_4k") else ("2k" if stem.lower().endswith("_2k") else "")
    lr = lic_row or {}
    return {
        "asset_id": stem,
        "kind": "hdri",
        "category": group,
        "source": lr.get("source") or "Poly Haven",
        "source_url": lr.get("source_url") or "",
        "license": _norm_license(lr.get("license") or "CC0 1.0 Universal"),
        "attribution_required": False,
        "attribution": None,
        "format": ("hdr_" + res) if res else "hdr",
        "path": rel,
        "resolution": [4096, 2048] if res == "4k" else ([2048, 1024] if res == "2k" else None),
        "sha256": _sha256(p),
        "tags": ["hdri", group, "cc0"],
        "author": lr.get("author") or "",
    }


# ---- 3D model packs (models/<category>/<pack>/...) ---------------------------
MODEL_FORMATS = ("glb", "gltf", "fbx", "obj", "blend")   # primary preference order
_MODEL_EXT = {"." + f: f for f in MODEL_FORMATS}


def _model_assets(assets_dir: Path, pack_dir: Path, lic_row: dict):
    """One entry per model stem; primary file = glb > gltf > fbx > obj > blend."""
    category = pack_dir.parent.name
    pack_id = pack_dir.name
    lr = lic_row or {}
    by_stem = {}
    for p in sorted(pack_dir.rglob("*")):
        if not p.is_file():
            continue
        fmt = _MODEL_EXT.get(p.suffix.lower())
        if not fmt:
            continue
        by_stem.setdefault(p.stem, {})[fmt] = p
    entries = []
    for stem in sorted(by_stem, key=lambda s: s.lower()):
        fmt_map = by_stem[stem]
        primary_fmt = next((f for f in MODEL_FORMATS if f in fmt_map), None)
        if primary_fmt is None:
            continue
        primary = fmt_map[primary_fmt]
        tags = ["model", category, pack_id, "cc0"]
        if category == "vehicles":
            tags.append("vehicle")
        elif category == "roads":
            tags.append("road")
        for tok in re.split(r"[-_. ]+", stem.lower()):
            if tok and tok not in tags:
                tags.append(tok)
        entries.append({
            "asset_id": "%s_%s" % (pack_id, stem),
            "kind": "model",
            "category": category,
            "pack": pack_id,
            "name": stem,
            "source": lr.get("source") or "",
            "source_url": lr.get("source_url") or "",
            "license": _norm_license(lr.get("license") or "CC0 1.0 Universal"),
            "attribution_required": False,
            "attribution": None,
            "format": primary_fmt,
            "path": primary.relative_to(assets_dir).as_posix(),
            "bytes": primary.stat().st_size,
            "sha256": _sha256(primary),
            "formats": {f: fmt_map[f].relative_to(assets_dir).as_posix()
                        for f in MODEL_FORMATS if f in fmt_map},
            "author": lr.get("author") or "",
            "tags": tags,
        })
    return entries


def build_catalog(studio: Path) -> dict:
    assets_dir = (studio / "assets").resolve()
    lic = _load_license_map(assets_dir)
    assets = []
    mats_dir = assets_dir / "materials"
    if mats_dir.is_dir():
        for d in sorted(p for p in mats_dir.glob("*/*") if p.is_dir()):
            rel = d.relative_to(assets_dir).as_posix()
            row = lic.get(rel)
            if d.name.startswith("acg_"):
                a = _am_cg_asset(assets_dir, d, row)
            elif d.name.startswith("ph_"):
                a = _ph_texture_asset(assets_dir, d, row)
            else:
                continue
            if not a.get("maps"):
                continue
            assets.append(a)
    hdri_dir = assets_dir / "hdri"
    if hdri_dir.is_dir():
        for p in sorted(hdri_dir.glob("*/*.hdr")):
            rel = p.relative_to(assets_dir).as_posix()
            assets.append(_hdri_asset(assets_dir, p, lic.get(rel)))
    model_packs = []
    models_dir = assets_dir / "models"
    if models_dir.is_dir():
        for pack_dir in sorted(p for p in models_dir.glob("*/*") if p.is_dir()):
            rel_pack = pack_dir.relative_to(assets_dir).as_posix()
            entries = _model_assets(assets_dir, pack_dir, lic.get(rel_pack))
            if not entries:
                continue
            assets.extend(entries)
            fmts = {}
            for e in entries:
                for f in e["formats"]:
                    fmts[f] = fmts.get(f, 0) + 1
            first = entries[0]
            model_packs.append({
                "pack": pack_dir.name,
                "category": pack_dir.parent.name,
                "path": rel_pack,
                "models": len(entries),
                "formats": fmts,
                "source": first.get("source") or "",
                "source_url": first.get("source_url") or "",
                "license": first.get("license") or "",
            })
    assets.sort(key=lambda a: (a["kind"], a["asset_id"]))
    return {
        "schema": "lm_assets_v1",
        "built_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "root": str(assets_dir).replace("\\", "/"),
        "generator": "live_macro_bridge/tools/build_catalog.py",
        "license_policy": {
            "allowed": ["CC0-1.0", "CC-BY-4.0"],
            "blocked": ["CC-BY-NC*", "CC-BY-ND*", "CC-BY-SA*", "Editorial", "unknown"],
        },
        "model_packs": model_packs,
        "assets": assets,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--studio", default=os.environ.get("LIVE_MACRO_STUDIO") or os.environ.get("THREE3D_STUDIO_DIR") or "D:/tools/3d-studio")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    studio = Path(a.studio)
    cat = build_catalog(studio)
    out = Path(a.out) if a.out else (studio / "assets" / "catalog.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cat, f, ensure_ascii=False, indent=2)
    kinds = {}
    for x in cat["assets"]:
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
    print("CATALOG_RESULT " + json.dumps({"ok": True, "out": str(out), "assets": len(cat["assets"]), "kinds": kinds}, ensure_ascii=True))


if __name__ == "__main__":
    main()
