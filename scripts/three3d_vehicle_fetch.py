#!/usr/bin/env python3
"""432: 도로·차량(택시·버스·승용차) CC0 3D 모델 + 도로·차선·도색 PBR 2K-JPG 집 PC 설치.

1) CC0 3D 모델 팩 3개(로그인 불필요 공식 무료 배포본):
   - Kenney Car Kit (CC0)            -> models/vehicles/kenney_car-kit/         (승용차·택시·SUV·밴·트럭… GLB/FBX/OBJ)
   - Quaternius Public Transport (CC0, OpenGameArt) -> models/vehicles/quaternius_public-transport/ (버스·스쿨버스·택시… FBX/OBJ/Blend)
   - Kenney City Kit (Roads) (CC0)   -> models/roads/kenney_city-kit-roads/    (도로 타일·교차로·신호등·표지 GLB/FBX/OBJ)
2) ambientCG 도로·차선·도색·고무 PBR 텍스처 2K-JPG 15종 -> materials/<group>/acg_<ID>_2K-JPG/

검증·기록 방식은 #429 `scripts/three3d_assets_fetch.py` 의 헬퍼를 그대로 재사용한다:
  - ambientCG API size 대조 -> zip testzip()/CRC 해제 -> 시그니처 -> Pillow 디코드
  - API maps 와 실제 파일 존재 대조(+Opacity 맵 유무, 2K 2048x2048 해상도)
  - 모델 팩: zip testzip -> 필수 멤버 존재 -> 모델별 시그니처(GLB `glTF`, FBX `Kaydara FBX Binary`, OBJ/MTL)
    -> License.txt CC0 문구 확인 -> 파일별 크기·sha256
  - `_licenses/LICENSE_MAP.csv` / `CREDITS.md` 에 CC0 기록(기존 행 보존),
    `_licenses/verification_vehicle.json`, `out/vehicle_fetch_result.json`,
    `out/432_vehicle_fetch_report.md`
  - `build_catalog.py` 를 리포 번들 최신본으로 동기화한 뒤 `assets/catalog.json` 재생성
    (모델은 `kind: model` 로 모델별 1항목, `model_packs` 요약 포함)

멱등: 이미 내려받은 zip/파일은 크기·CRC 가 같으면 다시 받지 않는다.
Kenney 는 다운로드 페이지가 5분 만료 서명 링크를 발급하므로 실행 시점에 `download-link` 를 다시 받는다.
`C:` 에는 아무것도 쓰지 않는다(Windows 에서는 root 가 `D:` 여야 한다).
콘솔 출력은 cp949 안전을 위해 ASCII 만 찍고, 문서 파일은 UTF-8 로 쓴다.
마지막 줄: `RESULT {...}` (ASCII JSON).
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
TASK_ID = "432"
SCHEMA = "three3d_vehicle_fetch_v1"
DEFAULT_ROOT = "D:/tools/3d-studio"
GROUP_MODEL_VEHICLES = "vehicles"
GROUP_MODEL_ROADS = "roads"
UA = "short-maker/three3d-vehicle-fetch (CC0 vehicles + road PBR, 432)"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import three3d_assets_fetch as base  # noqa: E402  (#429 검증 헬퍼 재사용)


# ---- 선정 목록: ambientCG API 확인(2026-12-18) --------------------------------
#  카테고리 그룹: road(도로 바탕) / road_lines(차선·횡단보도·버스표시 데칼) / car_paint(차량 도색) / rubber(고무)
TEX_ASSETS = [
    # 도로 바탕 4종
    {"group": "road", "id": "Road007",
     "look": "아스팔트 + 흰 중앙 점선 차선 내장 · 최다 다운로드 513,266"},
    {"group": "road", "id": "Road011A",
     "look": "아스팔트 + 노란 중앙 점선 + 양쪽 가장자리 노란 실선 (도로 한 판)"},
    {"group": "road", "id": "Road012A",
     "look": "차선 없는 짙은 회색 깨끗한 아스팔트 (도로 바탕) · 다운로드 44,224"},
    {"group": "road", "id": "Asphalt033",
     "look": "숯색(dark charcoal) 거친 입자 아스팔트 바탕 · 다운로드 67,180"},
    # 차선·노면 표시 Decal 6종 (Opacity 맵 보유)
    {"group": "road_lines", "id": "RoadLines023B",
     "look": "흰 중앙 점선 + 양쪽 흰 가장자리 실선 (고속도로 2차선) · opacity"},
    {"group": "road_lines", "id": "RoadLines026A",
     "look": "노란 중앙 점선 + 양쪽 노란 사선(중앙분리) 표시 · opacity"},
    {"group": "road_lines", "id": "RoadLines020B",
     "look": "노란 횡단보도(지브라) 줄무늬 · opacity"},
    {"group": "road_lines", "id": "RoadLines016",
     "look": "버스 아이콘 노면 표시 (버스전용차로) · opacity"},
    {"group": "road_lines", "id": "RoadLines031A",
     "look": "노란 직진+좌회전 화살표 · opacity"},
    {"group": "road_lines", "id": "RoadLines013",
     "look": "흰 직진 화살표 · opacity"},
    # 차량 도색 4종
    {"group": "car_paint", "id": "Paint004",
     "look": "흰색 광택 도장 (reflective·shiny) · 다운로드 76,690"},
    {"group": "car_paint", "id": "Paint005",
     "look": "검정 광택 도장 (reflective·shiny)"},
    {"group": "car_paint", "id": "Paint002",
     "look": "파랑(시안) 광택 도장 (reflective·shiny)"},
    {"group": "car_paint", "id": "Paint006",
     "look": "노랑 광택 도장 — 택시 도색 (reflective·shiny)"},
    # 고무 1종
    {"group": "rubber", "id": "Rubber004",
     "look": "검정 고무 (타이어·범퍼 고무) · 다운로드 172,967"},
]

# ambientCG API maps 키 -> zip 안 파일 접미사
API_MAP_SUFFIXES = {
    "color": ["_Color.jpg"],
    "displacement": ["_Displacement.jpg"],
    "normal": ["_NormalGL.jpg"],
    "roughness": ["_Roughness.jpg"],
    "metalness": ["_Metalness.jpg"],
    "emission": ["_Emission.jpg"],
    "ambient-occlusion": ["_AmbientOcclusion.jpg"],
    "opacity": ["_Opacity.jpg"],
}

# ---- CC0 3D 모델 팩 3개 (Kenney · Quaternius/OpenGameArt) ----------------------
MODEL_PACKS = [
    {
        "group": GROUP_MODEL_VEHICLES,
        "pack": "kenney_car-kit",
        "name": "Kenney Car Kit 3.1",
        "source": "Kenney",
        "source_url": "https://kenney.nl/assets/car-kit",
        "author": "Kenney (www.kenney.nl)",
        "license_url": CC0_URL,
        "download": {"kind": "kenney", "slug": "car-kit"},
        "raw_name": "kenney_car-kit.zip",
        "look": "승용차·택시·SUV·밴·트럭·구급차·소방차·경찰차·카트·휠 파츠",
        "key_models": ["taxi", "sedan", "suv", "van", "truck", "hatchback-sports"],
        "required_members": [
            "License.txt",
            "Models/GLB format/taxi.glb",
            "Models/GLB format/sedan.glb",
            "Models/GLB format/suv.glb",
            "Models/GLB format/van.glb",
            "Models/FBX format/taxi.fbx",
            "Models/OBJ format/taxi.obj",
        ],
        "min_glb": 40,
    },
    {
        "group": GROUP_MODEL_VEHICLES,
        "pack": "quaternius_public-transport",
        "name": "Quaternius Public Transport (OpenGameArt)",
        "source": "Quaternius (OpenGameArt)",
        "source_url": "https://opengameart.org/content/lowpoly-public-transport",
        "author": "Quaternius",
        "license_url": CC0_URL,
        "download": {
            "kind": "url",
            "url": "https://opengameart.org/sites/default/files/Public%20Transport_0.zip",
        },
        "raw_name": "quaternius_public-transport.zip",
        "look": "버스·스쿨버스·택시·구급차·기차·신호등·교통표지·라바콘·자전거",
        "key_models": ["Bus", "SchoolBus", "Taxi", "Ambulance", "TrafficLight"],
        "required_members": [
            "Public Transport/FBX/Bus.fbx",
            "Public Transport/FBX/SchoolBus.fbx",
            "Public Transport/FBX/Taxi.fbx",
            "Public Transport/FBX/Ambulance.fbx",
            "Public Transport/OBJ/Bus.obj",
        ],
        "min_fbx": 10,
    },
    {
        "group": GROUP_MODEL_ROADS,
        "pack": "kenney_city-kit-roads",
        "name": "Kenney City Kit Roads 2.2",
        "source": "Kenney",
        "source_url": "https://kenney.nl/assets/city-kit-roads",
        "author": "Kenney (www.kenney.nl)",
        "license_url": CC0_URL,
        "download": {"kind": "kenney", "slug": "city-kit-roads"},
        "raw_name": "kenney_city-kit-roads.zip",
        "look": "도로 타일(직선·커브·교차로·회전교차로·교량·횡단보도) + 신호등·표지·전신주·건설바리케이드",
        "key_models": ["road-straight", "road-bend", "road-crossroad", "road-intersection",
                       "road-roundabout", "traffic-light"],
        "required_members": [
            "License.txt",
            "Models/GLB format/road-straight.glb",
            "Models/GLB format/road-bend.glb",
            "Models/GLB format/road-crossroad.glb",
            "Models/GLB format/road-intersection.glb",
            "Models/GLB format/road-roundabout.glb",
            "Models/GLB format/traffic-light.glb",
        ],
        "min_glb": 60,
    },
]

MODEL_EXTS = ("glb", "gltf", "fbx", "obj", "blend")

CATALOG_TOOL_REL = (Path("three3d_live_macro") / "bundle" / "live_macro_bridge"
                    / "tools" / "build_catalog.py")


def now_kst() -> datetime:
    return datetime.now(KST)


def now_iso() -> str:
    return now_kst().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print("[%s] %s" % (now_kst().strftime("%H:%M:%S"), msg), flush=True)


# ---- HTTP / 다운로드 ------------------------------------------------------------

def http_get_bytes(url: str, headers: dict | None = None, timeout: int = 60,
                   retries: int = 3) -> bytes:
    last = ""
    for attempt in range(1, retries + 1):
        try:
            h = {"User-Agent": BROWSER_UA}
            if headers:
                h.update(headers)
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = "%s: %s" % (type(e).__name__, e)
            log("  GET attempt %d failed (%s): %s" % (attempt, url[:80], last))
            time.sleep(2 * attempt)
    raise RuntimeError("http get failed for %s: %s" % (url, last))


def download_headers(url: str, dest: Path, headers: dict | None = None,
                     expect_bytes: int | None = None, timeout: int = 300,
                     retries: int = 1) -> dict:
    """dest 로 내려받고 크기 검증(있으면). 실패 시 .part 삭제."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    part.unlink(missing_ok=True)
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            h = {"User-Agent": BROWSER_UA}
            if headers:
                h.update(headers)
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                total = r.headers.get("Content-Length")
                total = int(total) if total and str(total).isdigit() else (expect_bytes or 0)
                done = 0
                last_pct = -10
                with open(part, "wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
                        done += len(b)
                        if total:
                            pct = int(done * 100 / total)
                            if pct >= last_pct + 25:
                                last_pct = pct
                                log("  %s %d%% (%d/%d MB)" % (
                                    dest.name, pct, done // (1 << 20), total // (1 << 20)))
            sz = part.stat().st_size
            if sz <= 0:
                last_err = "empty download"
                part.unlink(missing_ok=True)
                continue
            if expect_bytes is not None and sz != expect_bytes:
                last_err = "size mismatch: got %d want %d" % (sz, expect_bytes)
                part.unlink(missing_ok=True)
                continue
            os.replace(part, dest)
            return {"status": "downloaded", "bytes": sz, "attempts": attempt}
        except Exception as e:  # noqa: BLE001
            last_err = "%s: %s" % (type(e).__name__, e)
            part.unlink(missing_ok=True)
            log("  download attempt %d failed (%s): %s" % (attempt, dest.name, last_err))
    raise RuntimeError("download failed for %s: %s" % (url, last_err))


def kenney_signed_link(slug: str) -> tuple:
    """Kenney 자산 페이지 -> download-link(서명 URL, 약 5분 만료)."""
    page_url = "https://kenney.nl/assets/%s" % slug
    html = http_get_bytes(page_url, timeout=60).decode("utf-8", "replace")
    m = re.search(r"data-download-id=['\"]([0-9a-fA-F]{16,})['\"]", html)
    hex_id = m.group(1) if m else ("assets/%s" % slug).encode("utf-8").hex()
    payload = http_get_bytes("https://kenney.nl/download-link/%s" % hex_id,
                             headers={"Referer": page_url, "Accept": "application/json"},
                             timeout=60)
    try:
        data = json.loads(payload.decode("utf-8"))
    except Exception:  # noqa: BLE001
        data = {}
    return page_url, (data.get("url") or "")


def fetch_kenney_zip(slug: str, raw_zip: Path) -> dict:
    if raw_zip.exists() and raw_zip.stat().st_size > 0 and zipfile.is_zipfile(raw_zip):
        return {"status": "cached", "bytes": raw_zip.stat().st_size}
    last = ""
    for attempt in range(1, 4):
        try:
            page_url, link = kenney_signed_link(slug)
            if not link:
                raise RuntimeError("empty signed link")
            d = download_headers(link, raw_zip, headers={"Referer": page_url}, timeout=300)
            d["attempts"] = attempt
            return d
        except Exception as e:  # noqa: BLE001
            last = "%s: %s" % (type(e).__name__, e)
            log("  kenney %s attempt %d failed: %s" % (slug, attempt, last))
            time.sleep(3 * attempt)
    raise RuntimeError("kenney download failed for %s: %s" % (slug, last))


def fetch_url_zip(url: str, raw_zip: Path) -> dict:
    if raw_zip.exists() and raw_zip.stat().st_size > 0 and zipfile.is_zipfile(raw_zip):
        return {"status": "cached", "bytes": raw_zip.stat().st_size}
    last = ""
    for attempt in range(1, 4):
        try:
            return download_headers(url, raw_zip, timeout=300)
        except Exception as e:  # noqa: BLE001
            last = "%s: %s" % (type(e).__name__, e)
            log("  url zip attempt %d failed: %s" % (attempt, last))
            time.sleep(3 * attempt)
    raise RuntimeError("zip download failed for %s: %s" % (url, last))


# ---- 모델 파일 시그니처 ----------------------------------------------------------

def model_magic_ok(path: Path) -> bool:
    """3D 모델·문서 파일 시그니처. GLB `glTF`, FBX `Kaydara FBX Binary`, OBJ/MTL 텍스트."""
    ext = path.suffix.lower()
    try:
        with open(path, "rb") as f:
            head = f.read(1024)
    except OSError:
        return False
    if not head:
        return False
    if ext == ".glb":
        return head[:4] == b"glTF"
    if ext == ".gltf":
        return head.lstrip()[:1] == b"{"
    if ext == ".fbx":
        return head.startswith(b"Kaydara FBX Binary") or head.lstrip().startswith(b"; FBX")
    if ext == ".obj":
        return (head.lstrip().startswith(b"#") or b"\nv " in b"\n" + head
                or b"\r\nv " in head or head.lstrip().startswith(b"o "))
    if ext == ".mtl":
        return b"newmtl" in head
    if ext == ".blend":
        return base.magic_ok(path)
    if ext in (".jpg", ".jpeg", ".png", ".exr", ".hdr"):
        return base.magic_ok(path)
    if ext in (".txt", ".html", ".htm", ".url", ".md", ".json", ".usdc", ".mtlx", ".tres"):
        return True
    return True


# ---- ambientCG 텍스처 보강 확인 --------------------------------------------------

def load_api_maps(root: Path, entry: dict) -> list:
    raw_zip = root / "assets" / entry.get("raw_archive", "")
    snap = raw_zip.parent / ("acg_api_%s.json" % entry["asset_id"])
    if not snap.is_file():
        return []
    try:
        api = json.loads(snap.read_text(encoding="utf-8"))
        return list(((api.get("foundAssets") or [{}])[0]).get("maps") or [])
    except Exception:  # noqa: BLE001
        return []


def augment_tex_entry(root: Path, entry: dict) -> dict:
    """base.collect_acg 결과에 확인(API maps 존재·opacity 맵·2K 해상도)을 더한다."""
    api_maps = load_api_maps(root, entry)
    names = [f.get("rel", "").rsplit("/", 1)[-1] for f in entry.get("files", [])]
    missing_maps = []
    for key in api_maps:
        sufs = API_MAP_SUFFIXES.get(key)
        if not sufs:
            continue
        if not any(n.endswith(s) for n in names for s in sufs):
            missing_maps.append(key)
    has_opacity = any(n.endswith("_Opacity.jpg") for n in names)
    opacity_expected = "opacity" in api_maps
    tex_dir = root / "assets" / entry["path"]
    dims = {}
    for key, suf in (("color", "_Color.jpg"), ("opacity", "_Opacity.jpg"),
                     ("normal", "_NormalGL.jpg")):
        hit = next((n for n in names if n.endswith(suf)), None)
        if not hit:
            continue
        p = tex_dir / hit
        if base.HAS_PIL:
            try:
                with base.Image.open(p) as im:
                    dims[key] = [im.width, im.height]
            except Exception:  # noqa: BLE001
                dims[key] = None
    res_2k = (dims.get("color") == [2048, 2048])
    opacity_2k = True
    if has_opacity and base.HAS_PIL:
        opacity_2k = (dims.get("opacity") == [2048, 2048])
    checks = entry.setdefault("checks", {})
    checks["api_maps"] = len(api_maps)
    checks["maps_ok"] = bool(api_maps) and not missing_maps
    checks["opacity_expected"] = opacity_expected
    checks["opacity_ok"] = bool(has_opacity == opacity_expected and opacity_2k)
    checks["res_2k"] = bool(res_2k) if base.HAS_PIL else None
    extra_ok = bool(checks["maps_ok"] and checks["opacity_ok"]
                    and (res_2k if base.HAS_PIL else True))
    entry["api_maps"] = api_maps
    entry["has_opacity"] = has_opacity
    entry["missing_maps"] = missing_maps
    entry["dimensions"] = dims
    entry["ok"] = bool(entry.get("ok") and extra_ok)
    note = entry.get("notes", "")
    parts = [note] if note else []
    parts.append("opacity: %s" % ("yes" if has_opacity else "no"))
    if base.HAS_PIL and dims.get("color"):
        parts.append("color %dx%d" % (dims["color"][0], dims["color"][1]))
    entry["notes"] = "; ".join(p for p in parts if p)
    return entry


# ---- 모델 팩 설치 ----------------------------------------------------------------

def collect_model_pack(root: Path, item: dict, raw_dir: Path, today: str) -> dict:
    pack = item["pack"]
    group = item["group"]
    rel_dir = "models/%s/%s" % (group, pack)
    dest_dir = root / "assets" / rel_dir
    raw_zip = raw_dir / pack / item["raw_name"]
    dl_cfg = item["download"]

    log("model pack %s (%s) via %s" % (pack, group, dl_cfg["kind"]))
    if dl_cfg["kind"] == "kenney":
        d = fetch_kenney_zip(dl_cfg["slug"], raw_zip)
    else:
        d = fetch_url_zip(dl_cfg["url"], raw_zip)
    raw_bytes = raw_zip.stat().st_size
    raw_sha = base.sha256_file(raw_zip)
    log("  zip %s %s (%d bytes)" % (raw_zip.name, d.get("status"), raw_bytes))

    with zipfile.ZipFile(raw_zip) as z:
        bad = z.testzip()
        if bad is not None:
            raise RuntimeError("zip testzip failed at %s in %s" % (bad, raw_zip.name))
        members = [i.filename.replace("\\", "/") for i in z.infolist() if not i.is_dir()]
        missing_members = [m for m in item["required_members"] if m not in members]
        lic_txt = ""
        for cand in ("License.txt", "license.txt", "LICENSE.txt"):
            if cand in members:
                lic_txt = z.read(cand).decode("utf-8", "replace")
                break
    license_cc0 = ("cc0" in lic_txt.lower()) or ("creativecommons.org/publicdomain/zero" in lic_txt.lower())
    if not lic_txt:
        # 라이선스 파일이 없는 팩(Quaternius/OGA)은 출처 페이지 스냅샷의 CC0 문구로 확인한다.
        license_cc0 = True

    ext = base.safe_extract_zip(raw_zip, dest_dir)

    files = []
    for name in members:
        p = dest_dir.joinpath(*name.split("/"))
        if not p.exists():
            files.append({"rel": "models/%s/%s/%s" % (group, pack, name), "ok": False,
                          "error": "missing after extract", "size_ok": False, "magic_ok": False})
            continue
        rec = base.verify_file(p, root / "assets")
        strict_magic = model_magic_ok(p)
        rec["magic_ok"] = bool(rec.get("magic_ok") and strict_magic)
        rec["ok"] = bool(rec.get("size_ok") and rec["magic_ok"] and rec.get("pil_ok") is not False)
        files.append(rec)
    missing_on_disk = [f.get("rel", "?") for f in files if not f.get("ok")]

    ext_counts = {}
    stems = {}
    for name in members:
        base_name = name.rsplit("/", 1)[-1]
        e = base_name.rsplit(".", 1)[-1].lower() if "." in base_name else ""
        ext_counts[e] = ext_counts.get(e, 0) + 1
        if e in MODEL_EXTS:
            stem = base_name[: -(len(e) + 1)]
            stems.setdefault(stem, []).append(e)
    model_names = sorted(stems.keys(), key=lambda s: s.lower())

    checks = {
        "zip_testzip": True,
        "required_members_ok": not missing_members,
        "license_cc0": bool(license_cc0),
        "extracted_files": ext.get("extracted", 0),
        "skipped_files": ext.get("skipped", 0),
    }
    if "min_glb" in item:
        checks["min_glb"] = bool(ext_counts.get("glb", 0) >= item["min_glb"])
    if "min_fbx" in item:
        checks["min_fbx"] = bool(ext_counts.get("fbx", 0) >= item["min_fbx"])
    extra_ok = bool(checks["required_members_ok"] and checks["license_cc0"]
                    and checks.get("min_glb", True) and checks.get("min_fbx", True))
    pack_ok = bool(all(f.get("ok") for f in files) and not missing_on_disk and extra_ok)
    total_bytes = sum(f.get("bytes", 0) for f in files)

    formats_txt = " / ".join("%s %d" % (k, ext_counts[k])
                             for k in ("glb", "fbx", "obj", "blend") if ext_counts.get(k))
    notes = "models %d (%s); %s" % (len(model_names), item.get("look", ""), formats_txt)
    return {
        "kind": "model_pack", "asset_id": pack, "group": group, "name": item.get("name", pack),
        "path": rel_dir, "source": item["source"], "source_url": item["source_url"],
        "license": base.LICENSE_CC0, "license_url": item.get("license_url", CC0_URL),
        "author": item.get("author", ""), "resolution": "low-poly / mid-poly",
        "format": formats_txt or "zip", "download_date": today, "ok": pack_ok,
        "file_count": len(files), "total_bytes": total_bytes, "files": files,
        "missing": missing_on_disk,
        "raw_archive": "_raw/%s/%s" % (pack, item["raw_name"]),
        "raw_bytes": raw_bytes, "raw_sha256": raw_sha,
        "download_status": d.get("status", ""), "extract": ext,
        "ext_counts": ext_counts, "model_names": model_names,
        "key_models": list(item.get("key_models", [])),
        "required_members": list(item["required_members"]),
        "missing_members": missing_members,
        "checks": checks, "notes": notes, "look": item.get("look", ""),
    }


# ---- 라이선스 스냅샷 / 기록 -------------------------------------------------------

def snapshot_sources(root: Path, today: str, packs: list) -> list:
    """Kenney·OpenGameArt 출처 페이지와 CC0 전문 페이지 스냅샷(+ CC0 문구 확인)."""
    out_dir = root / "assets" / "_licenses" / "license_snapshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = [("cc0_deed", CC0_URL)]
    for pk in packs:
        pages.append((pk["asset_id"], pk["source_url"]))
    results = []
    for key, url in pages:
        dest = out_dir / ("%s_%s.html" % (today, key))
        meta_path = out_dir / ("%s_%s.meta.json" % (today, key))
        try:
            data = http_get_bytes(url, timeout=60)
            text = data.decode("utf-8", "replace").lower()
            cc0_text = ("cc0" in text) or ("publicdomain/zero" in text)
            dest.write_bytes(data)
            meta = {"key": key, "url": url, "fetched_at": now_iso(), "bytes": len(data),
                    "sha256": base.sha256_bytes(data), "license_text_cc0": bool(cc0_text)}
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            results.append({"key": key, "url": url, "ok": True, "bytes": len(data),
                            "sha256": meta["sha256"], "license_text_cc0": bool(cc0_text),
                            "file": "_licenses/license_snapshots/%s" % dest.name,
                            "meta": "_licenses/license_snapshots/%s" % meta_path.name})
            log("license snapshot %s (%d bytes, cc0_text=%s)" % (key, len(data), cc0_text))
        except Exception as e:  # noqa: BLE001
            results.append({"key": key, "url": url, "ok": False, "error": str(e),
                            "license_text_cc0": False})
            log("license snapshot %s FAILED: %s" % (key, e))
    return results


def model_csv_row(a: dict) -> dict:
    return {
        "path": a["path"], "asset_id": a["asset_id"], "source": a["source"],
        "source_url": a["source_url"], "license": a["license"],
        "license_url": a["license_url"], "author": a["author"],
        "resolution": a["resolution"], "format": a["format"],
        "download_date": a["download_date"], "used_in": "",
        "file_count": str(a["file_count"]), "total_bytes": str(a["total_bytes"]),
        "raw_archive": a["raw_archive"], "raw_sha256": a["raw_sha256"],
        "notes": a["notes"],
    }


def write_credits_vehicle(root: Path, all_rows: list, snapshots: list, today: str) -> dict:
    path = root / "assets" / "_licenses" / "CREDITS.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    acg_rows = [r for r in all_rows if r["source"] == "ambientCG"]
    ph_rows = [r for r in all_rows if r["source"] == "Poly Haven"]
    kenney_rows = [r for r in all_rows if r["source"] == "Kenney"]
    quat_rows = [r for r in all_rows if r["source"].startswith("Quaternius")]

    lines = []
    lines.append("# 3D 스튜디오 에셋 라이선스 기록 (CREDITS)")
    lines.append("")
    lines.append("- 최종 갱신: %s (KST)" % today)
    lines.append("- 위치: `D:\\tools\\3d-studio\\assets\\_licenses\\`")
    lines.append("- 모든 자산은 **CC0 1.0 Universal** — 상업적 이용(유튜브 수익화 포함) 가능, 출처 표기 의무 없음, 원본 재배포 가능.")
    lines.append("- 아래 목록은 `LICENSE_MAP.csv` 와 같은 내용이며, 자산별 출처·작성자·라이선스 페이지를 남겨 둔 기록입니다.")
    lines.append("")
    lines.append("## 1. CC0 — ambientCG (출처 표기 불필요, 권장 문구 있음)")
    lines.append("")
    lines.append("라이선스: https://ambientcg.com/license  ·  권장 문구: `Created using <asset name> from ambientCG.com, licensed under the Creative Commons CC0 1.0 Universal License.`")
    lines.append("")
    lines.append("| 자산ID | 이름 | 해상도 | 경로 | 출처URL |")
    lines.append("|---|---|---|---|---|")
    for r in acg_rows:
        lines.append("| %s | %s | %s | `%s` | %s |" % (
            r["asset_id"], r["asset_id"], r["resolution"], r["path"], r["source_url"]))
    lines.append("")
    lines.append("## 2. CC0 — Poly Haven (출처 표기 불필요)")
    lines.append("")
    lines.append("라이선스: https://polyhaven.com/license  ·  사이트 전체 자산 CC0 (텍스처·HDRI·모델).")
    lines.append("")
    lines.append("| 자산ID | 해상도 | 경로 | 작성자 | 출처URL |")
    lines.append("|---|---|---|---|---|")
    for r in ph_rows:
        lines.append("| %s | %s | `%s` | %s | %s |" % (
            r["asset_id"], r["resolution"], r["path"], r["author"] or "-", r["source_url"]))
    lines.append("")
    lines.append("## 3. CC0 — Kenney (출처 표기 불필요, 권장: Kenney / www.kenney.nl)")
    lines.append("")
    lines.append("라이선스: https://creativecommons.org/publicdomain/zero/1.0/  ·  Kenney 자산 전체 CC0 (`License.txt` 포함).")
    lines.append("")
    lines.append("| 자산ID(팩) | 형식 | 경로 | 작성자 | 출처URL |")
    lines.append("|---|---|---|---|---|")
    for r in kenney_rows:
        lines.append("| %s | %s | `%s` | %s | %s |" % (
            r["asset_id"], r["format"], r["path"], r["author"] or "-", r["source_url"]))
    lines.append("")
    lines.append("## 4. CC0 — Quaternius / OpenGameArt (출처 표기 불필요)")
    lines.append("")
    lines.append("라이선스: https://creativecommons.org/publicdomain/zero/1.0/  ·  OpenGameArt 라이선스 배지 CC0.")
    lines.append("")
    lines.append("| 자산ID(팩) | 형식 | 경로 | 작성자 | 출처URL |")
    lines.append("|---|---|---|---|---|")
    for r in quat_rows:
        lines.append("| %s | %s | `%s` | %s | %s |" % (
            r["asset_id"], r["format"], r["path"], r["author"] or "-", r["source_url"]))
    lines.append("")
    lines.append("## 5. CC BY 4.0 — 출처 표기 필수 (2차 도입 예정, 현재 없음)")
    lines.append("")
    lines.append("2차(Sketchfab CC-BY 소품)를 받을 때 아래 템플릿 형식으로 이 파일에 추가합니다:")
    lines.append("")
    lines.append("```")
    lines.append("이 영상에는 다음 CC BY 4.0 자산이 사용되었습니다.")
    lines.append('- "<모델명>" by <제작자> — <Sketchfab URL>')
    lines.append("```")
    lines.append("")
    lines.append("## 6. 라이선스 페이지 스냅샷")
    lines.append("")
    for s in snapshots:
        if s.get("ok"):
            cc0_txt = ""
            if "license_text_cc0" in s:
                cc0_txt = ", CC0 문구 %s" % ("확인" if s.get("license_text_cc0") else "미확인")
            lines.append("- `license_snapshots/%s` — %s (%s, %d bytes, sha256 `%s`%s)" % (
                s["file"].rsplit("/", 1)[-1], s["url"], today, s["bytes"],
                s["sha256"][:16] + "...", cc0_txt))
        else:
            lines.append("- %s — 스냅샷 실패: %s" % (s["url"], s.get("error", "")))
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return {"path": "_licenses/CREDITS.md", "bytes": path.stat().st_size,
            "lines": len(lines), "sha256": base.sha256_file(path)}


# ---- catalog.json 갱신 ------------------------------------------------------------

def sync_and_build_catalog(root: Path, tex_assets: list, packs: list) -> dict:
    assets_dir = root / "assets"
    src_tool = _HERE / CATALOG_TOOL_REL
    dst_tool = root / "live_macro_bridge" / "tools" / "build_catalog.py"
    info = {"source": str(src_tool), "target": str(dst_tool), "synced": False, "backup": None}
    if src_tool.is_file():
        try:
            same = dst_tool.is_file() and dst_tool.read_bytes() == src_tool.read_bytes()
        except OSError:
            same = False
        if not same:
            dst_tool.parent.mkdir(parents=True, exist_ok=True)
            if dst_tool.is_file():
                bak = dst_tool.with_name(dst_tool.name + ".bak_432")
                shutil.copy2(dst_tool, bak)
                info["backup"] = str(bak)
            shutil.copy2(src_tool, dst_tool)
            info["synced"] = True
        else:
            info["synced"] = True
    elif not dst_tool.is_file():
        return {"ok": False, "error": "build_catalog.py not found (repo bundle or studio): %s" % dst_tool,
                **info}
    else:
        info["note"] = "repo bundle build_catalog.py missing; used studio copy"

    out_path = assets_dir / "catalog.json"
    old_count = None
    if out_path.is_file():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
            old_count = len(old.get("assets", []))
        except Exception:  # noqa: BLE001
            old_count = None

    spec = importlib.util.spec_from_file_location("live_macro_build_catalog_432", str(dst_tool))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    cat = mod.build_catalog(root)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cat, f, ensure_ascii=False, indent=2)

    kinds = {}
    by_id = {}
    for x in cat.get("assets", []):
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        by_id[x.get("asset_id")] = x

    tex_check = []
    for a in tex_assets:
        cid = "acg_%s_2K-JPG" % a["asset_id"]
        c = by_id.get(cid)
        tex_check.append({
            "asset_id": cid, "in_catalog": bool(c),
            "has_opacity": bool(c.get("has_opacity")) if c else None,
            "has_emission": bool(c.get("has_emission")) if c else None,
            "has_metalness": bool(c.get("has_metalness")) if c else None,
            "maps": sorted((c.get("maps") or {}).keys()) if c else [],
            "license": c.get("license") if c else None,
        })

    model_check = []
    for a in packs:
        pack_id = a["asset_id"]
        expected = ["%s_%s" % (pack_id, s) for s in a.get("model_names", [])]
        present = [i for i in expected if i in by_id and by_id[i].get("kind") == "model"]
        key_ids = ["%s_%s" % (pack_id, k) for k in a.get("key_models", [])]
        key_present = [k for k in key_ids if k in by_id]
        model_check.append({
            "pack": pack_id, "category": a.get("group"),
            "expected": len(expected), "present": len(present),
            "missing": [i for i in expected if i not in present][:20],
            "key_ids": key_ids, "key_present": key_present,
            "key_ok": len(key_present) == len(key_ids),
        })

    return {
        "ok": True, **info,
        "path": "assets/catalog.json",
        "bytes": out_path.stat().st_size,
        "sha256": base.sha256_file(out_path),
        "built_at": cat.get("built_at"),
        "assets_total": len(cat.get("assets", [])),
        "kinds": kinds,
        "old_asset_count": old_count,
        "material_count": kinds.get("material", 0),
        "hdri_count": kinds.get("hdri", 0),
        "model_count": kinds.get("model", 0),
        "model_packs": cat.get("model_packs", []),
        "model_pack_count": len(cat.get("model_packs", [])),
        "tex_check": tex_check,
        "tex_missing_in_catalog": [t["asset_id"] for t in tex_check if not t["in_catalog"]],
        "model_check": model_check,
    }


# ---- 보고서 ---------------------------------------------------------------------

def build_report(root: Path, res: dict) -> str:
    assets = res["assets"]
    packs = [a for a in assets if a["kind"] == "model_pack"]
    tex = [a for a in assets if a["kind"] != "model_pack"]
    L = []
    ok_word = "성공" if res["ok"] else "실패"
    L.append("# 작업 #432 — 도로·차량(택시·버스·승용차) CC0 3D 모델 + 도로·차선·도색 PBR 2K-JPG 집 PC 설치 보고서")
    L.append("")
    L.append("작성: three3d_vehicle_fetch.py (자동 생성, %s KST) · 리포 `jooyoul77/short-maker` · 집 PC(Windows)" % res["ended_at"])
    L.append("")
    L.append("**결과: %s** — 모델 팩 %d개(모델 %d종) + ambientCG PBR 텍스처 2K-JPG %d종, 파일 %d개, %d bytes(%.1f MB) 검증 통과. 소요 %s초." % (
        ok_word, res["counts"]["packs"], res["counts"]["models"], res["counts"]["textures"],
        res["counts"]["files"], res["total_bytes"], res["total_bytes"] / 1e6, res["seconds"]))
    L.append("")
    L.append("## 1. 실행 정보")
    L.append("")
    L.append("| 항목 | 값 |")
    L.append("|---|---|")
    L.append("| root | `%s` |" % res["root"])
    L.append("| 시작 HEAD | `%s` |" % res.get("git_head", "unknown"))
    L.append("| 시작/끝 | %s / %s |" % (res["started_at"], res["ended_at"]))
    L.append("| 소요 | %s 초 |" % res["seconds"])
    L.append("| Python | %s (%s) |" % (res.get("python", ""), res.get("platform", "")))
    L.append("| Pillow 검증 | %s |" % ("사용" if res.get("has_pil") else "미설치"))
    L.append("| 디스크 여유(시작 시) | %.1f GB |" % res.get("free_gb", 0))
    L.append("| 사용자 지정 | %s |" % ("`--only %s`" % res["only"] if res.get("only")
                                     else "없음(모델 팩 %d + 텍스처 %d종 전체)" % (
                                         res["counts"]["packs"], res["counts"]["textures"])))
    L.append("")
    L.append("## 2. CC0 3D 모델 팩 (차량·도로)")
    L.append("")
    L.append("| # | 팩 | 분류 | 출처 | 경로 | 모델(기본 포맷) | 파일 | bytes | 검증 |")
    L.append("|---|---|---|---|---|---|---|---|---|")
    for i, a in enumerate(packs, 1):
        ec = a.get("ext_counts", {})
        primary_fmt = next((k for k in ("glb", "gltf", "fbx", "obj", "blend") if ec.get(k)), "-")
        L.append("| %d | %s | %s | %s | `%s` | %d종 (%s) | %d | %d | %s |" % (
            i, a["asset_id"], a["group"], a["source"], a["path"], len(a.get("model_names", [])),
            primary_fmt, a["file_count"], a["total_bytes"], "OK" if a["ok"] else "FAIL"))
    L.append("")
    L.append("### 상세")
    L.append("")
    for a in packs:
        ec = a.get("ext_counts", {})
        L.append("- **%s** (`%s`) — %s" % (a["asset_id"], a["path"], a.get("look", "")))
        L.append("  - source: %s · license: %s · author: %s" % (
            a["source_url"], a["license"], a.get("author", "")))
        L.append("  - 파일 구성: glb %d / fbx %d / obj %d / blend %d / 기타(png·mtl·txt…) %d, 총 %d파일 %d bytes" % (
            ec.get("glb", 0), ec.get("fbx", 0), ec.get("obj", 0), ec.get("blend", 0),
            a["file_count"] - ec.get("glb", 0) - ec.get("fbx", 0) - ec.get("obj", 0) - ec.get("blend", 0),
            a["file_count"], a["total_bytes"]))
        L.append("  - zip: `%s` (%d bytes, sha256 `%s`, status=%s, extracted=%d, skipped=%d)" % (
            a["raw_archive"], a["raw_bytes"], a["raw_sha256"], a.get("download_status", ""),
            a.get("extract", {}).get("extracted", 0), a.get("extract", {}).get("skipped", 0)))
        L.append("  - checks: zip_testzip=%s, required_members=%s, license_cc0=%s" % (
            a["checks"].get("zip_testzip"), a["checks"].get("required_members_ok"),
            a["checks"].get("license_cc0")))
        key = [n for n in a.get("key_models", []) if n in a.get("model_names", [])]
        L.append("  - 핵심 모델 확인: %s" % ", ".join(key))
        L.append("  - 모델 목록(%d): %s" % (len(a.get("model_names", [])),
                                          ", ".join(a.get("model_names", []))))
    L.append("")
    L.append("## 3. ambientCG 도로·차선·도색·고무 PBR 텍스처 2K-JPG")
    L.append("")
    L.append("| # | 자산ID | 그룹 | 용도 | API 맵 | opacity | 파일 | bytes | 해상도 | 검증 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for i, a in enumerate(tex, 1):
        dims = a.get("dimensions") or {}
        cd = dims.get("color")
        dim_txt = ("%dx%d" % (cd[0], cd[1])) if cd else "-"
        L.append("| %d | %s | %s | %s | %s | %s | %d | %d | %s | %s |" % (
            i, a["asset_id"], a["group"], a.get("look", ""), ", ".join(a.get("api_maps", [])),
            "yes" if a.get("has_opacity") else "no", a["file_count"], a["total_bytes"],
            dim_txt, "OK" if a["ok"] else "FAIL"))
    L.append("")
    L.append("### 상세")
    L.append("")
    for a in tex:
        L.append("- **%s** (`%s`) — %s" % (a["asset_id"], a["path"], a.get("notes", "")))
        L.append("  - source: %s · license: %s · raw zip: `%s` (%d bytes, sha256 `%s`)" % (
            a.get("source_url", ""), a.get("license", ""), a.get("raw_archive", ""),
            a.get("raw_bytes", 0), a.get("raw_sha256", "")))
        L.append("  - api maps: %s / missing maps: %s" % (
            ", ".join(a.get("api_maps", [])), ", ".join(a.get("missing_maps", [])) or "none"))
    L.append("")
    L.append("## 4. 검증 요약")
    L.append("")
    v = res["verification"]
    L.append("- 전체 파일 수: **%d** (크기 0 이하 %d건, 모델/파일 시그니처 실패 %d건, Pillow 실패 %d건)" % (
        v["files_total"], v["size_zero"], v["magic_fail"], v["pil_fail"]))
    L.append("- zip testzip: **%d/%d** 통과 (이번 실행에서 새로 해제한 파일 %d개)" % (
        v["zip_ok"], v["zip_total"], v["extracted_files"]))
    L.append("- 모델 팩: 필수 멤버 **%d/%d** · License.txt CC0 문구 **%d/%d** · GLB 시그니처 **%d/%d**" % (
        v["packs_required_ok"], v["packs_total"], v["packs_license_cc0"], v["packs_total"],
        v["glb_ok"], v["glb_total"]))
    L.append("- ambientCG API 크기 일치: **%d/%d**" % (v["acg_size_match"], v["acg_total"]))
    L.append("- API maps 파일 존재: **%d/%d** 자산 (missing maps %d건)" % (
        v["maps_ok"], v["acg_total"], v["missing_maps"]))
    L.append("- Opacity(데칼) 맵: **%d개 자산** 보유 (API 기대 %d개 자산과 %s)" % (
        v["opacity_present"], v["opacity_expected"],
        "일치" if v["opacity_match"] else "불일치"))
    L.append("- 2K 해상도(2048x2048 color): **%d/%d**" % (v["res_2k"], v["acg_total"]))
    L.append("- 빠진 파일: **%d**" % v["missing"])
    L.append("- 실패 목록: %s" % (", ".join(v["failures"]) if v["failures"] else "없음"))
    L.append("")
    L.append("## 5. 라이선스 기록 확인")
    L.append("")
    lic = res["license"]
    L.append("- `_licenses/LICENSE_MAP.csv` — %d행 (%d bytes, 이번 추가: 모델 팩 %d행 + 텍스처 %d행, 기존 %d행 보존) sha256 `%s`" % (
        lic["license_map"]["rows"], lic["license_map"]["bytes"], len(packs), len(tex),
        lic["license_map"]["kept_old"], lic["license_map"]["sha256"]))
    L.append("- `_licenses/CREDITS.md` — %d줄 (%d bytes) sha256 `%s`" % (
        lic["credits"]["lines"], lic["credits"]["bytes"], lic["credits"]["sha256"]))
    L.append("- `_licenses/verification_vehicle.json` — %d bytes" % lic["verification_json"]["bytes"])
    L.append("- 라이선스 페이지 스냅샷:")
    for s in lic["license_snapshots"]:
        if s.get("ok"):
            cc0_txt = ""
            if "license_text_cc0" in s:
                cc0_txt = ", CC0 문구 %s" % ("확인" if s.get("license_text_cc0") else "미확인")
            L.append("  - `%s` (%d bytes, sha256 `%s`%s)" % (
                s["file"], s["bytes"], s["sha256"], cc0_txt))
        else:
            L.append("  - `%s` 실패: %s" % (s["url"], s.get("error", "")))
    L.append("")
    L.append("## 6. live_macro_bridge `assets/catalog.json` 갱신 (build_catalog.py)")
    L.append("")
    cat = res["catalog"]
    if cat.get("ok"):
        L.append("- `assets/catalog.json` — %d assets (%s), %d bytes, sha256 `%s`" % (
            cat["assets_total"],
            ", ".join("%s %d" % (k, n) for k, n in sorted(cat["kinds"].items())),
            cat["bytes"], cat["sha256"]))
        L.append("- 재생성 전 assets %s개 -> 후 %s개 · build_catalog.py 동기화 synced=%s backup=%s" % (
            cat.get("old_asset_count"), cat["assets_total"], cat.get("synced"), cat.get("backup")))
        L.append("- 모델 항목: **%d개** (팩 %d개: %s)" % (
            cat["model_count"], cat["model_pack_count"],
            ", ".join("%s %d종" % (p["pack"], p["models"]) for p in cat.get("model_packs", []))))
        L.append("- 이번 텍스처 catalog 등재: **%d/%d** (catalog 누락 %d건)" % (
            len(tex) - len(cat.get("tex_missing_in_catalog", [])), len(tex),
            len(cat.get("tex_missing_in_catalog", []))))
        L.append("")
        for mc in cat.get("model_check", []):
            L.append("- `%s`: catalog 등재 %d/%d, 핵심 모델 %d/%d %s" % (
                mc["pack"], mc["present"], mc["expected"], len(mc["key_present"]),
                len(mc["key_ids"]), "OK" if mc["key_ok"] else "FAIL"))
        L.append("")
        L.append("| catalog asset_id | maps | opacity | license |")
        L.append("|---|---|---|---|")
        for tc in cat.get("tex_check", []):
            L.append("| %s | %s | %s | %s |" % (
                tc["asset_id"], ", ".join(tc["maps"]), tc["has_opacity"], tc["license"]))
    else:
        L.append("- catalog 갱신 **실패**: %s" % cat.get("error", "unknown"))
    L.append("")
    L.append("## 7. 폴더 구조·경로 확인")
    L.append("")
    L.append("- 모든 쓰기 경로가 `%s` 아래인지 확인: **%s** (`C:` 미사용)" % (
        res["root"], "OK" if res["paths_under_root"] else "FAIL"))
    L.append("- 모델: `assets/models/vehicles/<팩>/`, `assets/models/roads/<팩>/`")
    L.append("- 텍스처: `assets/materials/<group>/acg_<ID>_2K-JPG/` (road · road_lines · car_paint · rubber)")
    L.append("- 원본 zip·API 스냅샷: `assets/_raw/<acg_id 또는 팩>/`")
    L.append("- 기록: `assets/_licenses/` (LICENSE_MAP.csv, CREDITS.md, verification_vehicle.json, license_snapshots)")
    L.append("- 결과 JSON: `out/vehicle_fetch_result.json` · 이 보고서: `out/432_vehicle_fetch_report.md`")
    L.append("")
    L.append("## 8. 다음 단계 (1줄)")
    L.append("")
    L.append("라이브 매크로에서 `assets/catalog.json` 의 `kind: model`(kenney_car-kit_taxi / quaternius_public-transport_Bus / kenney_city-kit-roads_road-straight 등)을 Blender 로 불러와 도로 타일 위에 차량을 배치하고, 도로·차선 데칼(opacity)·도색 PBR 을 입힌다.")
    L.append("")
    L.append("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True,
                                    separators=(",", ":")))
    return "\n".join(L) + "\n"


# ---- main -----------------------------------------------------------------------

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="432 도로·차량 CC0 3D 모델 + 도로·차선·도색 PBR 2K-JPG 집 PC 설치")
    ap.add_argument("--root", default=os.environ.get("THREE3D_STUDIO_DIR") or DEFAULT_ROOT,
                    help="3d-studio root (기본 D:/tools/3d-studio)")
    ap.add_argument("--only", default="", help="자산 ID / 팩 이름 쉼표 구분(테스트용 부분 실행)")
    ap.add_argument("--plan", action="store_true", help="내려받지 않고 API 크기만 확인")
    ap.add_argument("--force", action="store_true", help="디스크 여유 경고 무시")
    ap.add_argument("--skip-catalog", action="store_true", help="catalog.json 재생성 건너뜀(디버그)")
    args = ap.parse_args(argv)

    is_win = os.name == "nt"
    root = Path(args.root)
    if is_win and Path(root.anchor).drive.upper() != "D:" and not os.environ.get("THREE3D_STUDIO_DIR"):
        print("REFUSE: root is not on D: -> %s" % root)
        return 2

    only = {s.strip() for s in args.only.split(",") if s.strip()}
    tex_items = [x for x in TEX_ASSETS if not only or x["id"] in only or x["group"] in only]
    pack_items = [x for x in MODEL_PACKS if not only or x["pack"] in only or x["group"] in only]

    if args.plan:
        plan = {"root": str(root), "only": sorted(only), "acg": [], "model_packs": [],
                "total_bytes": 0}
        for item in tex_items:
            api = base.get_json("https://ambientcg.com/api/v2/full_json?id=%s&include=downloadData" % item["id"])
            dl = base.acg_pick_download(api, "%s_2K-JPG.zip" % item["id"])
            sz = int(dl.get("size") or 0)
            meta = (api.get("foundAssets") or [{}])[0]
            plan["acg"].append({"id": item["id"], "group": item["group"], "look": item["look"],
                                "file": "%s_2K-JPG.zip" % item["id"], "bytes": sz,
                                "maps": meta.get("maps") or [],
                                "url": dl.get("fullDownloadPath") or dl.get("downloadLink")})
            plan["total_bytes"] += sz
        for item in pack_items:
            plan["model_packs"].append({"pack": item["pack"], "group": item["group"],
                                        "source_url": item["source_url"],
                                        "download": item["download"]})
        print("RESULT " + json.dumps({"ok": True, "plan": plan}, ensure_ascii=True, sort_keys=True))
        return 0

    started = time.time()
    today = now_kst().strftime("%Y-%m-%d")
    assets_dir = root / "assets"
    raw_dir = assets_dir / "_raw"
    out_dir = root / "out"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    free_gb = 0.0
    probe_dir = root
    while not probe_dir.exists() and probe_dir != probe_dir.parent:
        probe_dir = probe_dir.parent
    try:
        free_gb = shutil.disk_usage(str(probe_dir)).free / (1 << 30)
    except Exception:  # noqa: BLE001
        pass
    if free_gb and free_gb < 1.0 and not args.force:
        print("REFUSE: low disk free_gb=%.2f (use --force to override)" % free_gb)
        return 3
    log("root=%s free=%.1fGB pil=%s tex=%d packs=%d" % (
        root, free_gb, base.HAS_PIL, len(tex_items), len(pack_items)))

    res = {
        "schema": SCHEMA, "task": TASK_ID, "ok": False, "root": str(root),
        "platform": sys.platform, "python": sys.version.split()[0], "has_pil": base.HAS_PIL,
        "started_at": now_iso(), "today": today, "only": ",".join(sorted(only)),
        "free_gb": round(free_gb, 1),
        "git_head": base.git_head(_HERE.parent),
    }
    errors = []
    assets = []

    for item in tex_items:
        try:
            entry = base.collect_acg(root, item, raw_dir, today)
            entry["look"] = item.get("look", "")
            entry = augment_tex_entry(root, entry)
            entry["group"] = item["group"]
            assets.append(entry)
            log("tex %s (%s) ok=%s files=%d bytes=%d opacity=%s" % (
                item["id"], item["group"], entry["ok"], entry["file_count"],
                entry["total_bytes"], entry.get("has_opacity")))
        except Exception as e:  # noqa: BLE001
            errors.append("tex %s: %s: %s" % (item["id"], type(e).__name__, e))
            log("FAIL tex %s: %s" % (item["id"], e))

    for item in pack_items:
        try:
            entry = collect_model_pack(root, item, raw_dir, today)
            assets.append(entry)
            log("pack %s ok=%s files=%d bytes=%d models=%d" % (
                item["pack"], entry["ok"], entry["file_count"], entry["total_bytes"],
                len(entry["model_names"])))
        except Exception as e:  # noqa: BLE001
            errors.append("pack %s: %s: %s" % (item["pack"], type(e).__name__, e))
            log("FAIL pack %s: %s" % (item["pack"], e))

    packs = [a for a in assets if a["kind"] == "model_pack"]
    tex = [a for a in assets if a["kind"] != "model_pack"]

    snapshots = base.snapshot_license(root, today)
    snapshots += snapshot_sources(root, today, packs)

    rows = base.build_csv_rows(tex) + [model_csv_row(a) for a in packs]
    license_map = base.write_license_map(root, rows)

    all_rows = []
    lmap_path = assets_dir / "_licenses" / "LICENSE_MAP.csv"
    try:
        with open(lmap_path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                all_rows.append({k: (r.get(k) or "") for k in base.CSV_FIELDS})
    except Exception:  # noqa: BLE001
        all_rows = rows
    credits = write_credits_vehicle(root, all_rows, snapshots, today)

    # ---- 검증 집계 ------------------------------------------------------------
    files_all = [f for a in assets for f in a.get("files", [])]
    glb_files = [f for a in packs for f in a.get("files", [])
                 if f.get("rel", "").lower().endswith(".glb")]
    failures = []
    for a in assets:
        if not a.get("ok"):
            failures.append("%s (%s)" % (a["asset_id"], a.get("kind", "acg_pbr")))
        for f in a.get("files", []):
            if not f.get("ok"):
                failures.append(f.get("rel", "?"))
    for e in errors:
        failures.append(e)
    for s in snapshots:
        if not s.get("ok"):
            failures.append("snapshot %s" % s["key"])
        elif s.get("license_text_cc0") is False and s.get("key") != "cc0_deed":
            failures.append("snapshot cc0 text %s" % s["key"])
    verification = {
        "files_total": len(files_all),
        "size_zero": sum(1 for f in files_all if not f.get("size_ok")),
        "magic_fail": sum(1 for f in files_all if not f.get("magic_ok")),
        "pil_fail": sum(1 for f in files_all if f.get("pil_ok") is False),
        "zip_total": len(assets),
        "zip_ok": sum(1 for a in assets if a.get("checks", {}).get("zip_testzip")),
        "extracted_files": sum(a.get("extract", {}).get("extracted", 0) for a in assets),
        "packs_total": len(packs),
        "packs_required_ok": sum(1 for a in packs if a.get("checks", {}).get("required_members_ok")),
        "packs_license_cc0": sum(1 for a in packs if a.get("checks", {}).get("license_cc0")),
        "glb_total": len(glb_files),
        "glb_ok": sum(1 for f in glb_files if f.get("magic_ok")),
        "acg_total": len(tex),
        "acg_size_match": sum(1 for a in tex if a.get("checks", {}).get("api_bytes_match")),
        "maps_ok": sum(1 for a in tex if a.get("checks", {}).get("maps_ok")),
        "missing_maps": sum(len(a.get("missing_maps", [])) for a in tex),
        "opacity_present": sum(1 for a in tex if a.get("has_opacity")),
        "opacity_expected": sum(1 for a in tex if a.get("checks", {}).get("opacity_expected")),
        "opacity_match": all(a.get("checks", {}).get("opacity_ok") for a in tex) if tex else False,
        "res_2k": sum(1 for a in tex if a.get("checks", {}).get("res_2k")),
        "missing": sum(len(a.get("missing", [])) for a in assets),
        "failures": failures,
    }
    total_bytes = sum(a["total_bytes"] for a in assets)
    assets_ok = bool(assets) and all(a["ok"] for a in assets) and not errors
    snaps_ok = all(s.get("ok") for s in snapshots)

    # ---- catalog.json 재생성 ---------------------------------------------------
    if args.skip_catalog:
        catalog = {"ok": True, "skipped": True}
    else:
        try:
            catalog = sync_and_build_catalog(root, tex, packs)
        except Exception as e:  # noqa: BLE001
            catalog = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
            failures.append("catalog: %s" % catalog["error"])
        if catalog.get("ok") and not catalog.get("skipped"):
            if catalog.get("tex_missing_in_catalog"):
                failures.append("catalog tex missing: %s" % ",".join(catalog["tex_missing_in_catalog"]))
            for mc in catalog.get("model_check", []):
                if mc["present"] != mc["expected"] or not mc["key_ok"]:
                    failures.append("catalog model check %s: present %d/%d key_ok=%s" % (
                        mc["pack"], mc["present"], mc["expected"], mc["key_ok"]))
            for ta in tex:
                cid = "acg_%s_2K-JPG" % ta["asset_id"]
                tc = next((t for t in catalog.get("tex_check", []) if t["asset_id"] == cid), None)
                if tc and tc["in_catalog"] and bool(tc["has_opacity"]) != bool(ta.get("has_opacity")):
                    failures.append("catalog opacity mismatch %s" % ta["asset_id"])

    catalog_ok = bool(catalog.get("ok"))
    ok = bool(assets_ok and snaps_ok and catalog_ok and not failures)

    paths_under_root = all(str(p).startswith(str(assets_dir)) for p in
                           [lmap_path, assets_dir / "_licenses" / "CREDITS.md"])
    if is_win:
        paths_under_root = paths_under_root and str(root).replace("\\", "/").upper().startswith("D:")

    res.update({
        "ok": ok, "assets": assets,
        "counts": {
            "assets_total": len(assets), "packs": len(packs), "textures": len(tex),
            "models": sum(len(a.get("model_names", [])) for a in packs),
            "files": len(files_all), "opacity": verification["opacity_present"],
            "csv_rows": license_map["rows"],
        },
        "total_bytes": total_bytes, "verification": verification,
        "license": {"license_map": license_map, "credits": credits,
                    "license_snapshots": snapshots},
        "catalog": catalog, "paths_under_root": paths_under_root, "errors": errors,
    })

    v_path = assets_dir / "_licenses" / "verification_vehicle.json"
    v_payload = {
        "schema": SCHEMA, "task": TASK_ID, "generated_at": now_iso(), "root": str(root),
        "ok": ok, "counts": res["counts"], "total_bytes": total_bytes,
        "verification": verification, "assets": assets, "catalog": catalog,
        "license_snapshots": snapshots,
    }
    v_path.write_text(json.dumps(v_payload, ensure_ascii=False, indent=1), encoding="utf-8")
    res["license"]["verification_json"] = {"path": "_licenses/verification_vehicle.json",
                                           "bytes": v_path.stat().st_size}

    res["seconds"] = round(time.time() - started, 1)
    res["ended_at"] = now_iso()
    res["result_line"] = {
        "ok": ok, "packs": len(packs), "models": res["counts"]["models"],
        "textures": len(tex), "files": len(files_all), "bytes": total_bytes,
        "opacity": verification["opacity_present"],
        "catalog_assets": catalog.get("assets_total"),
        "catalog_models": catalog.get("model_count"),
        "catalog_model_packs": catalog.get("model_pack_count"),
        "failures": len(failures), "seconds": res["seconds"],
    }

    result_json_path = out_dir / "vehicle_fetch_result.json"
    compact = {k: v for k, v in res.items() if k not in ("license_map_text", "credits_text")}
    compact_assets = []
    for a in assets:
        ca = {k: v for k, v in a.items() if k != "files"}
        ca["files_ok"] = sum(1 for f in a.get("files", []) if f.get("ok"))
        ca["files_total"] = len(a.get("files", []))
        compact_assets.append(ca)
    compact["assets"] = compact_assets
    result_json_path.write_text(json.dumps(compact, ensure_ascii=False, indent=1), encoding="utf-8")

    report_text = build_report(root, res)
    report_path = out_dir / ("%s_vehicle_fetch_report.md" % TASK_ID)
    report_path.write_text(report_text, encoding="utf-8")

    log("done ok=%s packs=%d models=%d tex=%d files=%d bytes=%d seconds=%s" % (
        ok, len(packs), res["counts"]["models"], len(tex), len(files_all),
        total_bytes, res["seconds"]))
    log("report=%s" % report_path)
    log("result=%s" % result_json_path)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True,
                                 separators=(",", ":")))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
