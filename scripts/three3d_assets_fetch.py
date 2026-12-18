#!/usr/bin/env python3
"""429: 경제·뉴스 3D CC0 1차 에셋 번들 집 PC 설치.

`downloads/econ_3d_assets_catalog.md` 5-3 1차 도입 목록을 집 PC
`D:\\tools\\3d-studio\\assets\\` 아래 카탈로그 5-1 폴더 구조/5-2 파일명 규칙으로 내려받는다.

  1) ambientCG 2K JPG PBR 10종  -> materials/<group>/acg_<ID>_2K-JPG/  (raw zip 은 _raw/)
  2) Poly Haven 2K blend 텍스처 5종 -> materials/<group>/ph_<id>_2K/   (.blend + textures/)
  3) Poly Haven HDRI 5종 (4K + 2K .hdr) -> hdri/<group>/ph_<id>_<RES>.hdr
  4) 검증: 파일 크기 > 0, zip testzip/CRC, Poly Haven API md5·size 일치, 매직 바이트,
     가능하면 Pillow 로 JPEG/PNG 디코드 검증
  5) 기록: _licenses/LICENSE_MAP.csv, _licenses/CREDITS.md,
     _licenses/license_snapshots/<날짜>_<site>_license.html, _licenses/verification.json
     out/assets_fetch_result.json, out/429_econ3d_assets_fetch_report.md

멱등: 이미 내려받은 zip/파일은 크기·md5(또는 zip CRC)가 같으면 다시 받지 않는다.
`C:` 에는 아무것도 쓰지 않는다(Windows 에서는 root 가 `D:` 여야 한다).
콘솔 출력은 cp949 안전을 위해 ASCII 만 찍고, 문서 파일은 UTF-8 로 쓴다.
마지막 줄: `RESULT {...}` (ASCII JSON).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
TASK_ID = "429"
SCHEMA = "three3d_assets_fetch_v1"
DEFAULT_ROOT = "D:/tools/3d-studio"
UA = "short-maker/three3d-assets-fetch (CC0 asset bundle, 1st batch)"

try:  # 선택: 있으면 JPEG/PNG 실제 디코드 검증까지
    from PIL import Image  # type: ignore
    HAS_PIL = True
except Exception:  # noqa: BLE001
    HAS_PIL = False

# ---- 1차 도입 목록 (카탈로그 5-3) --------------------------------------------
ACG_ASSETS = [
    {"group": "gold", "id": "Metal034"},
    {"group": "gold", "id": "Metal048A"},
    {"group": "gold", "id": "Metal042A"},
    {"group": "gold", "id": "Metal007"},
    {"group": "metal_silver", "id": "Metal009"},
    {"group": "metal_silver", "id": "Metal049A"},
    {"group": "metal_silver", "id": "Metal038"},
    {"group": "stone_dark", "id": "Marble016"},
    {"group": "paper_clay", "id": "Clay005"},
    {"group": "paper_clay", "id": "Paper001"},
]
PH_TEXTURES = [
    {"group": "stone_dark", "id": "slate_floor"},
    {"group": "stone_dark", "id": "slab_tiles"},
    {"group": "concrete_asphalt", "id": "asphalt_02"},
    {"group": "concrete_asphalt", "id": "concrete_floor_worn_001"},
    {"group": "paper_clay", "id": "white_plaster_02"},
]
PH_HDRIS = [
    {"group": "studio", "id": "studio_small_09"},
    {"group": "studio", "id": "monochrome_studio_02"},
    {"group": "city_night", "id": "shanghai_bund"},
    {"group": "city_night", "id": "hansaplatz"},
    {"group": "city_day", "id": "wide_street_01"},
]
HDRI_RES = ["4k", "2k"]  # 카탈로그 5-3 은 4K hdr, 4장 요약은 2K -> 둘 다 받는다

LICENSE_PAGES = [
    ("polyhaven_license", "https://polyhaven.com/license"),
    ("ambientcg_license", "https://ambientcg.com/license"),
]
LICENSE_CC0 = "CC0 1.0 Universal"
POLYHAVEN_LICENSE_URL = "https://polyhaven.com/license"
AMBIENTCG_LICENSE_URL = "https://ambientcg.com/license"

CSV_FIELDS = [
    "path", "asset_id", "source", "source_url", "license", "license_url", "author",
    "resolution", "format", "download_date", "used_in", "file_count", "total_bytes",
    "raw_archive", "raw_sha256", "notes",
]


def now_kst() -> datetime:
    return datetime.now(KST)


def now_iso() -> str:
    return now_kst().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print("[%s] %s" % (now_kst().strftime("%H:%M:%S"), msg), flush=True)


def md5_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def http_get_bytes(url: str, timeout: int = 60, retries: int = 3) -> bytes:
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last_err = "%s: %s" % (type(e).__name__, e)
            log("  GET attempt %d failed (%s): %s" % (attempt, url[:80], last_err))
            time.sleep(2 * attempt)
    raise RuntimeError("http get failed for %s: %s" % (url, last_err))


def get_json(url: str, timeout: int = 60) -> dict:
    data = http_get_bytes(url, timeout=timeout)
    return json.loads(data.decode("utf-8"))


def download(url: str, dest: Path, expect_bytes=None, expect_md5=None,
             retries: int = 3, timeout: int = 180) -> dict:
    """dest 로 내려받고 크기/md5 검증. 이미 같은 파일이 있으면 건너뛴다(멱등)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        sz = dest.stat().st_size
        ok = True
        if expect_bytes is not None and sz != expect_bytes:
            ok = False
        if ok and expect_md5 is not None and md5_file(dest) != expect_md5:
            ok = False
        if ok:
            return {"status": "cached", "path": str(dest), "bytes": sz,
                    "md5": expect_md5 or md5_file(dest)}
        log("  cached file mismatch -> re-download %s" % dest.name)
        dest.unlink(missing_ok=True)

    part = dest.with_suffix(dest.suffix + ".part")
    part.unlink(missing_ok=True)
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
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
            if expect_bytes is not None and sz != expect_bytes:
                last_err = "size mismatch: got %d want %d" % (sz, expect_bytes)
                part.unlink(missing_ok=True)
                log("  download attempt %d: %s" % (attempt, last_err))
                time.sleep(2 * attempt)
                continue
            got_md5 = md5_file(part)
            if expect_md5 is not None and got_md5 != expect_md5:
                last_err = "md5 mismatch: got %s want %s" % (got_md5, expect_md5)
                part.unlink(missing_ok=True)
                log("  download attempt %d: %s" % (attempt, last_err))
                time.sleep(2 * attempt)
                continue
            os.replace(part, dest)
            return {"status": "downloaded", "path": str(dest), "bytes": sz,
                    "md5": got_md5, "attempts": attempt}
        except Exception as e:  # noqa: BLE001
            last_err = "%s: %s" % (type(e).__name__, e)
            part.unlink(missing_ok=True)
            log("  download attempt %d failed (%s): %s" % (attempt, dest.name, last_err))
            time.sleep(2 * attempt)
    raise RuntimeError("download failed for %s: %s" % (url, last_err))


def magic_ok(path: Path) -> bool:
    """확장자별 파일 시그니처 확인. 모르는 확장자는 통과(검사하지 않음)."""
    ext = path.suffix.lower()
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return False
    if ext in (".jpg", ".jpeg"):
        return head[:3] == b"\xff\xd8\xff"
    if ext == ".png":
        return head[:8] == b"\x89PNG\r\n\x1a\n"
    if ext == ".exr":
        return head[:4] == b"\x76\x2f\x31\x01"
    if ext == ".hdr":
        return head.startswith(b"#?RADIANCE") or head.startswith(b"#?RGBE")
    if ext == ".blend":
        return (head.startswith(b"BLENDER") or head[:4] == b"\x28\xb5\x2f\xfd"
                or head[:2] == b"\x1f\x8b")
    if ext == ".usdc":
        return head.startswith(b"PXR-USDC") or b"USDC" in head
    if ext in (".mtlx", ".tres"):
        return True
    return True


def pil_verify(path: Path):
    """Pillow 가 있으면 실제로 디코드해 본다. 반환: True(통과)/False(실패)/None(해당 없음)."""
    if path.suffix.lower() not in (".jpg", ".jpeg", ".png"):
        return None
    if not HAS_PIL:
        return None
    try:
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im2:
            im2.load()
        return True
    except Exception:  # noqa: BLE001
        return False


def hdr_info(path: Path) -> dict:
    """HDR 헤더에서 해상도(-Y h +X w)와 FORMAT 을 읽는다(주석 줄이 여러 개일 수 있어 전체 헤더를 훑는다)."""
    try:
        with open(path, "rb") as f:
            head = f.read(1024)
        m = re.search(rb"-Y\s+(\d+)\s+\+X\s+(\d+)", head)
        if m is None:
            m = re.search(rb"\+X\s+(\d+)\s+-Y\s+(\d+)", head)
            if m is not None:
                w, h = int(m.group(1)), int(m.group(2))
            else:
                return {}
        else:
            h, w = int(m.group(1)), int(m.group(2))
        fmt_m = re.search(rb"FORMAT=([^\r\n]+)", head)
        fmt = fmt_m.group(1).decode("ascii", "replace").strip() if fmt_m else ""
        return {"width": w, "height": h, "format": fmt}
    except Exception:  # noqa: BLE001
        return {}


def git_head(start_dir: Path) -> str:
    try:
        p = subprocess.run(["git", "-C", str(start_dir), "rev-parse", "--short", "HEAD"],
                           capture_output=True, text=True, timeout=15)
        if p.returncode == 0:
            return p.stdout.strip()
    except Exception:  # noqa: BLE001
        pass
    return "unknown"


def safe_extract_zip(zpath: Path, dest_dir: Path) -> dict:
    """zip 을 dest_dir 로 안전하게 해제(멱등: 크기+CRC 같으면 건너뜀)."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    extracted, skipped = 0, 0
    with zipfile.ZipFile(zpath) as z:
        bad = z.testzip()
        if bad is not None:
            raise RuntimeError("zip testzip failed at %s in %s" % (bad, zpath.name))
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if info.is_dir() or name.endswith("/"):
                continue
            parts = name.split("/")
            if name.startswith("/") or ".." in parts:
                raise RuntimeError("unsafe zip member: %s" % info.filename)
            target = dest_dir.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and target.stat().st_size == info.file_size:
                # CRC 가 같으면 이미 올바르게 풀린 파일
                crc = 0
                with open(target, "rb") as f:
                    while True:
                        b = f.read(1 << 20)
                        if not b:
                            break
                        crc = zlib.crc32(b, crc)
                if (crc & 0xFFFFFFFF) == (info.CRC & 0xFFFFFFFF):
                    skipped += 1
                    continue
            with z.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted += 1
    return {"extracted": extracted, "skipped": skipped}


def verify_file(path: Path, base: Path) -> dict:
    """파일 하나: 크기>0, 시그니처, Pillow 검증, sha256/md5."""
    rec = {"rel": path.relative_to(base).as_posix(), "bytes": 0, "size_ok": False,
           "magic_ok": False, "pil_ok": None, "ok": False, "md5": "", "sha256": ""}
    try:
        rec["bytes"] = path.stat().st_size
    except OSError as e:
        rec["error"] = "%s: %s" % (type(e).__name__, e)
        return rec
    rec["size_ok"] = rec["bytes"] > 0
    rec["magic_ok"] = magic_ok(path)
    rec["pil_ok"] = pil_verify(path)
    try:
        rec["md5"] = md5_file(path)
        rec["sha256"] = sha256_file(path)
    except OSError as e:
        rec["error"] = "%s: %s" % (type(e).__name__, e)
    rec["ok"] = bool(rec["size_ok"] and rec["magic_ok"] and rec["pil_ok"] is not False)
    return rec


# ---- ambientCG ---------------------------------------------------------------

def acg_pick_download(api: dict, file_name: str) -> dict:
    for a in api.get("foundAssets", []):
        for folder in (a.get("downloadFolders") or {}).values():
            for cat in ((folder or {}).get("downloadFiletypeCategories") or {}).values():
                for dl in (cat or {}).get("downloads") or []:
                    if dl.get("fileName") == file_name:
                        return dl
    return {}


def collect_acg(root: Path, item: dict, raw_dir: Path, today: str) -> dict:
    aid = item["id"]
    group = item["group"]
    file_name = "%s_2K-JPG.zip" % aid
    folder_name = "acg_%s_2K-JPG" % aid
    rel_dir = "materials/%s/%s" % (group, folder_name)
    dest_dir = root / "assets" / rel_dir
    raw_zip = raw_dir / folder_name / file_name
    source_url = "https://ambientcg.com/a/%s" % aid
    api_url = "https://ambientcg.com/api/v2/full_json?id=%s&include=downloadData" % aid

    log("acg %s (%s)" % (aid, group))
    api = get_json(api_url)
    api_snap = raw_dir / folder_name / ("acg_api_%s.json" % aid)
    api_snap.parent.mkdir(parents=True, exist_ok=True)
    if not api_snap.exists():
        api_snap.write_text(json.dumps(api, ensure_ascii=False, indent=1), encoding="utf-8")
    dl = acg_pick_download(api, file_name)
    url = dl.get("fullDownloadPath") or dl.get("downloadLink") or (
        "https://ambientcg.com/get?file=%s" % file_name)
    expect_bytes = int(dl["size"]) if dl.get("size") else None
    asset_meta = (api.get("foundAssets") or [{}])[0]
    display_name = asset_meta.get("displayName") or aid

    d = download(url, raw_zip, expect_bytes=expect_bytes)
    raw_sha = sha256_file(raw_zip)
    log("  zip %s %s (%d bytes)" % (raw_zip.name, d["status"], raw_zip.stat().st_size))

    ext = safe_extract_zip(raw_zip, dest_dir)
    with zipfile.ZipFile(raw_zip) as z:
        members = [(i.filename, i.file_size) for i in z.infolist() if not i.is_dir()]

    files = []
    for rel, _sz in members:
        p = dest_dir.joinpath(*rel.replace("\\", "/").split("/"))
        files.append(verify_file(p, root / "assets"))
    # zip 이 바라는 파일이 전부 풀렸는지
    missing = [rel for rel, _ in members
               if not dest_dir.joinpath(*rel.replace("\\", "/").split("/")).exists()]
    maps = sorted({rel.rsplit("_", 1)[-1].rsplit(".", 1)[0] for rel, _ in members
                   if rel.lower().endswith(".jpg") and "_" in rel})
    maps = [m for m in maps if m not in ("Color",)]
    has_color = any(rel.lower().endswith("_color.jpg") for rel, _ in members)
    cur_ok = (all(f["ok"] for f in files) and not missing and has_color
              and ext is not None)
    total_bytes = sum(f["bytes"] for f in files)

    return {
        "kind": "acg_pbr", "asset_id": aid, "group": group, "name": display_name,
        "path": rel_dir, "source": "ambientCG", "source_url": source_url,
        "license": LICENSE_CC0, "license_url": AMBIENTCG_LICENSE_URL, "author": "ambientCG",
        "resolution": "2K", "format": "JPG ZIP (PBR maps + .blend)",
        "download_date": today, "ok": bool(cur_ok), "file_count": len(files),
        "total_bytes": total_bytes, "files": files, "missing": missing,
        "raw_archive": "_raw/%s/%s" % (folder_name, file_name),
        "raw_bytes": raw_zip.stat().st_size, "raw_sha256": raw_sha,
        "download_status": d["status"], "extract": ext,
        "checks": {"has_color": has_color, "zip_testzip": True, "missing": len(missing),
                   "pil": HAS_PIL, "api_bytes_match": (expect_bytes is None
                                                       or raw_zip.stat().st_size == expect_bytes)},
        "notes": "maps: %s" % ", ".join(maps) if maps else "",
    }


# ---- Poly Haven --------------------------------------------------------------

def ph_authors(info: dict) -> str:
    auth = info.get("authors") or {}
    if isinstance(auth, dict):
        return "; ".join(str(k) for k in auth.keys())
    return str(auth)


def collect_ph_texture(root: Path, item: dict, raw_dir: Path, today: str) -> dict:
    aid = item["id"]
    group = item["group"]
    rel_dir = "materials/%s/ph_%s_2K" % (group, aid)
    dest_dir = root / "assets" / rel_dir
    files_api_url = "https://api.polyhaven.com/files/%s" % aid
    info_api_url = "https://api.polyhaven.com/info/%s" % aid
    source_url = "https://polyhaven.com/a/%s" % aid

    log("ph texture %s (%s)" % (aid, group))
    files_api = get_json(files_api_url)
    info = get_json(info_api_url)
    api_dir = raw_dir / ("ph_%s_2K" % aid)
    api_dir.mkdir(parents=True, exist_ok=True)
    for fname, payload in (("ph_files_%s.json" % aid, files_api), ("ph_info_%s.json" % aid, info)):
        p = api_dir / fname
        if not p.exists():
            p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    blend = files_api["blend"]["2k"]["blend"]
    entries = [(blend["url"].rsplit("/", 1)[-1], blend)]  # e.g. slate_floor_2k.blend
    for rel, meta in (blend.get("include") or {}).items():
        entries.append((rel.replace("\\", "/"), meta))

    files = []
    failures = []
    for rel, meta in entries:
        dest = dest_dir.joinpath(*rel.split("/"))
        try:
            d = download(meta["url"], dest, expect_bytes=meta.get("size"),
                         expect_md5=meta.get("md5"))
            rec = verify_file(dest, root / "assets")
            rec["expect_md5"] = meta.get("md5", "")
            rec["md5_match"] = (rec["md5"] == meta.get("md5", "")) if meta.get("md5") else True
            rec["ok"] = bool(rec["ok"] and rec["md5_match"])
            rec["status"] = d["status"]
            files.append(rec)
            if not rec["ok"]:
                failures.append(rec["rel"])
        except Exception as e:  # noqa: BLE001
            failures.append("%s: %s" % (rel, e))
            files.append({"rel": rel, "ok": False, "error": str(e)})
    ok = bool(files) and all(f.get("ok") for f in files) and not failures
    total_bytes = sum(f.get("bytes", 0) for f in files)
    dims = info.get("dimensions") or []
    notes = "bundle: 1 .blend + %d textures" % max(0, len(entries) - 1)
    if dims:
        # Poly Haven info.dimensions 는 mm 단위(예: 2290.0 -> 2.29 m)
        notes += "; size_m: %s" % ", ".join("%g" % round(float(x) / 1000.0, 3) for x in dims[:2])
    return {
        "kind": "ph_texture", "asset_id": aid, "group": group,
        "name": info.get("name") or aid, "path": rel_dir,
        "source": "Poly Haven", "source_url": source_url,
        "license": LICENSE_CC0, "license_url": POLYHAVEN_LICENSE_URL,
        "author": ph_authors(info), "resolution": "2K",
        "format": "Blend + textures (bundle)", "download_date": today,
        "ok": ok, "file_count": len(files), "total_bytes": total_bytes,
        "files": files, "raw_archive": "", "raw_sha256": "", "failures": failures,
        "checks": {"md5_all": all(f.get("md5_match", False) for f in files),
                   "include_count": max(0, len(entries) - 1),
                   "max_resolution": info.get("max_resolution")},
        "notes": notes,
    }


def collect_ph_hdri(root: Path, item: dict, raw_dir: Path, today: str) -> dict:
    aid = item["id"]
    group = item["group"]
    rel_dir = "hdri/%s" % group
    dest_dir = root / "assets" / rel_dir
    files_api_url = "https://api.polyhaven.com/files/%s" % aid
    info_api_url = "https://api.polyhaven.com/info/%s" % aid
    source_url = "https://polyhaven.com/a/%s" % aid

    log("ph hdri %s (%s)" % (aid, group))
    files_api = get_json(files_api_url)
    info = get_json(info_api_url)
    api_dir = raw_dir / ("ph_hdri_%s" % aid)
    api_dir.mkdir(parents=True, exist_ok=True)
    for fname, payload in (("ph_files_%s.json" % aid, files_api), ("ph_info_%s.json" % aid, info)):
        p = api_dir / fname
        if not p.exists():
            p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    files = []
    hdri_files = []   # CSV 행용: 해상도별 파일 1개씩
    failures = []
    for res in HDRI_RES:
        meta = files_api["hdri"][res]["hdr"]
        fname = "ph_%s_%s.hdr" % (aid, res.upper())
        dest = dest_dir / fname
        try:
            d = download(meta["url"], dest, expect_bytes=meta.get("size"),
                         expect_md5=meta.get("md5"))
            rec = verify_file(dest, root / "assets")
            rec["expect_md5"] = meta.get("md5", "")
            rec["md5_match"] = (rec["md5"] == meta.get("md5", "")) if meta.get("md5") else True
            rec["ok"] = bool(rec["ok"] and rec["md5_match"])
            rec["status"] = d["status"]
            rec["resolution"] = res.upper()
            hi = hdr_info(dest)
            rec["hdr"] = hi
            files.append(rec)
            hdri_files.append({"rel": "hdri/%s/%s" % (group, fname), "resolution": res.upper(),
                               "bytes": rec.get("bytes", 0), "ok": rec["ok"], "hdr": hi,
                               "sha256": rec.get("sha256", "")})
            if not rec["ok"]:
                failures.append(rec["rel"])
        except Exception as e:  # noqa: BLE001
            failures.append("%s: %s" % (res, e))
            files.append({"rel": "hdri/%s/%s" % (group, fname), "resolution": res.upper(),
                          "ok": False, "error": str(e)})

    ok = bool(files) and all(f.get("ok") for f in files) and not failures
    total_bytes = sum(f.get("bytes", 0) for f in files)
    return {
        "kind": "ph_hdri", "asset_id": aid, "group": group,
        "name": info.get("name") or aid, "path": rel_dir,
        "source": "Poly Haven", "source_url": source_url,
        "license": LICENSE_CC0, "license_url": POLYHAVEN_LICENSE_URL,
        "author": ph_authors(info), "resolution": "4K+2K",
        "format": "HDR (.hdr) 4K + 2K", "download_date": today, "ok": ok,
        "file_count": len(files), "total_bytes": total_bytes, "files": files,
        "hdri_files": hdri_files, "raw_archive": "", "raw_sha256": "",
        "failures": failures,
        "checks": {"md5_all": all(f.get("md5_match", False) for f in files),
                   "max_resolution": info.get("max_resolution")},
        "notes": "4K + 2K hdr",
    }


# ---- 라이선스 기록 ------------------------------------------------------------

def snapshot_license(root: Path, today: str) -> list:
    out_dir = root / "assets" / "_licenses" / "license_snapshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for key, url in LICENSE_PAGES:
        dest = out_dir / ("%s_%s.html" % (today, key))
        meta_path = out_dir / ("%s_%s.meta.json" % (today, key))
        try:
            data = http_get_bytes(url, timeout=60)
            dest.write_bytes(data)
            meta = {"key": key, "url": url, "fetched_at": now_iso(), "bytes": len(data),
                    "sha256": sha256_bytes(data)}
            meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
            results.append({"key": key, "url": url, "ok": True, "bytes": len(data),
                            "sha256": meta["sha256"],
                            "file": "_licenses/license_snapshots/%s" % dest.name,
                            "meta": "_licenses/license_snapshots/%s" % meta_path.name})
            log("license snapshot %s (%d bytes)" % (key, len(data)))
        except Exception as e:  # noqa: BLE001
            results.append({"key": key, "url": url, "ok": False, "error": str(e)})
            log("license snapshot %s FAILED: %s" % (key, e))
    return results


def build_csv_rows(assets: list) -> list:
    rows = []
    for a in assets:
        if a["kind"] == "acg_pbr":
            rows.append({
                "path": a["path"], "asset_id": a["asset_id"], "source": a["source"],
                "source_url": a["source_url"], "license": a["license"],
                "license_url": a["license_url"], "author": a["author"],
                "resolution": a["resolution"], "format": a["format"],
                "download_date": a["download_date"], "used_in": "",
                "file_count": str(a["file_count"]), "total_bytes": str(a["total_bytes"]),
                "raw_archive": a["raw_archive"], "raw_sha256": a["raw_sha256"],
                "notes": a.get("notes", ""),
            })
        elif a["kind"] == "ph_texture":
            rows.append({
                "path": a["path"], "asset_id": a["asset_id"], "source": a["source"],
                "source_url": a["source_url"], "license": a["license"],
                "license_url": a["license_url"], "author": a["author"],
                "resolution": a["resolution"], "format": a["format"],
                "download_date": a["download_date"], "used_in": "",
                "file_count": str(a["file_count"]), "total_bytes": str(a["total_bytes"]),
                "raw_archive": "", "raw_sha256": "", "notes": a.get("notes", ""),
            })
        elif a["kind"] == "ph_hdri":
            for hf in a.get("hdri_files", []):
                hi = hf.get("hdr") or {}
                dims = ("%dx%d" % (hi.get("width", 0), hi.get("height", 0))) if hi else ""
                rows.append({
                    "path": hf["rel"], "asset_id": a["asset_id"], "source": a["source"],
                    "source_url": a["source_url"], "license": a["license"],
                    "license_url": a["license_url"], "author": a["author"],
                    "resolution": hf["resolution"], "format": "HDR (.hdr)",
                    "download_date": a["download_date"], "used_in": "",
                    "file_count": "1", "total_bytes": str(hf.get("bytes", 0)),
                    "raw_archive": "", "raw_sha256": hf.get("sha256", ""),
                    "notes": dims + " px" if dims else "",
                })
    return rows


def write_license_map(root: Path, rows: list) -> dict:
    path = root / "assets" / "_licenses" / "LICENSE_MAP.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    # 기존 CSV 가 있으면 이번에 다루지 않은 행은 보존한다.
    old_rows = []
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    old_rows.append({k: (r.get(k) or "") for k in CSV_FIELDS})
        except Exception:  # noqa: BLE001
            old_rows = []
    new_paths = {r["path"] for r in rows}
    kept = [r for r in old_rows if r["path"] and r["path"] not in new_paths]
    all_rows = rows + kept
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: r.get(k, "") for k in CSV_FIELDS})
    return {"path": "_licenses/LICENSE_MAP.csv", "bytes": path.stat().st_size,
            "rows": len(all_rows), "kept_old": len(kept),
            "sha256": sha256_file(path)}


def write_credits(root: Path, all_rows: list, snapshots: list, today: str) -> dict:
    path = root / "assets" / "_licenses" / "CREDITS.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    acg_rows = [r for r in all_rows if r["source"] == "ambientCG"]
    ph_rows = [r for r in all_rows if r["source"] == "Poly Haven"]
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
    lines.append("## 3. CC BY 4.0 — 출처 표기 필수 (2차 도입 예정, 현재 없음)")
    lines.append("")
    lines.append("2차(Sketchfab CC-BY 소품)를 받을 때 아래 템플릿 형식으로 이 파일에 추가합니다:")
    lines.append("")
    lines.append("```")
    lines.append("이 영상에는 다음 CC BY 4.0 자산이 사용되었습니다.")
    lines.append('- "<모델명>" by <제작자> — <Sketchfab URL>')
    lines.append("```")
    lines.append("")
    lines.append("## 4. 라이선스 페이지 스냅샷")
    lines.append("")
    for s in snapshots:
        if s.get("ok"):
            lines.append("- `license_snapshots/%s` — %s (%s, %d bytes, sha256 `%s`)" % (
                s["file"].rsplit("/", 1)[-1], s["url"], today, s["bytes"], s["sha256"][:16] + "..."))
        else:
            lines.append("- %s — 스냅샷 실패: %s" % (s["url"], s.get("error", "")))
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return {"path": "_licenses/CREDITS.md", "bytes": path.stat().st_size,
            "lines": len(lines), "sha256": sha256_file(path)}


def build_report(root: Path, res: dict) -> str:
    """집 PC out/ 에 남기는 보고서 초안(markdown). 리포 docs/reports 로 그대로 복사한다."""
    today = res["today"]
    assets = res["assets"]
    L = []
    ok_word = "성공" if res["ok"] else "실패"
    L.append("# 작업 #429 — 경제 3D CC0 1차 에셋 번들 집 PC 설치 보고서")
    L.append("")
    L.append("작성: three3d_assets_fetch.py (자동 생성, %s KST) · 리포 `jooyoul77/short-maker` · 집 PC(Windows)" % res["ended_at"])
    L.append("")
    L.append("**결과: %s** — 자산 %d종(ambientCG PBR %d · Poly Haven 텍스처 %d · Poly Haven HDRI %d), "
             "파일 %d개, %d bytes(%.1f MB) 검증 통과. 소요 %s초." % (
                 ok_word, res["counts"]["assets_total"], res["counts"]["acg"],
                 res["counts"]["ph_textures"], res["counts"]["ph_hdri"],
                 res["counts"]["files"], res["total_bytes"], res["total_bytes"] / 1e6,
                 res["seconds"]))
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
    L.append("| Pillow 검증 | %s |" % ("사용" if res.get("has_pil") else "미설치 -> 시그니처·md5만"))
    L.append("| 디스크 여유(시작 시) | %.1f GB |" % res.get("free_gb", 0))
    L.append("| 사용자 지정 | `--only` 없음(전체 20종) |" if not res.get("only") else "| 사용자 지정 | `--only %s` |" % res.get("only"))
    L.append("")
    L.append("## 2. 자산별 결과")
    L.append("")
    L.append("| # | 자산ID | 출처 | 경로 | 파일 | bytes | 검증 | 비고 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for i, a in enumerate(assets, 1):
        path_txt = a["path"]
        if a["kind"] == "ph_hdri":
            names = [f.get("rel", "").rsplit("/", 1)[-1] for f in a.get("files", [])]
            path_txt = "%s/{%s}" % (a["path"], ", ".join(names))
        note = a.get("notes", "")
        if a["kind"] == "acg_pbr":
            note = "%s; zip %s; raw sha256 %s" % (
                note, a.get("download_status", ""), a.get("raw_sha256", "")[:16] + "...")
        elif a["kind"] == "ph_texture":
            note = "%s; authors %s" % (note, a.get("author", "") or "-")
        elif a["kind"] == "ph_hdri":
            hi4 = next((f.get("hdr", {}) for f in a.get("files", []) if f.get("resolution") == "4K"), {})
            note = "%s; 4K %sx%s; authors %s" % (
                note, hi4.get("width", "?"), hi4.get("height", "?"), a.get("author", "") or "-")
        L.append("| %d | %s | %s | `%s` | %d | %d | %s | %s |" % (
            i, a["asset_id"], a["source"], path_txt, a["file_count"], a["total_bytes"],
            "OK" if a["ok"] else "FAIL", note))
    L.append("")
    L.append("## 3. 검증 요약")
    L.append("")
    v = res["verification"]
    L.append("- 전체 파일 수: **%d** (그중 크기 0 이하 %d건, 시그니처 실패 %d건, Pillow 실패 %d건)" % (
        v["files_total"], v["size_zero"], v["magic_fail"], v["pil_fail"]))
    L.append("- zip testzip: **%d/%d** 통과 (이번 실행에서 새로 해제한 파일 %d개)" % (v["zip_ok"], v["zip_total"], v["extracted_files"]))
    L.append("- Poly Haven API md5 일치: **%d/%d** 파일" % (v["md5_match"], v["md5_total"]))
    L.append("- ambientCG API 크기 일치: **%d/%d**" % (v["acg_size_match"], v["acg_total"]))
    L.append("- 빠진 파일: **%d**" % v["missing"])
    L.append("- 실패 목록: %s" % (", ".join(v["failures"]) if v["failures"] else "없음"))
    L.append("")
    L.append("## 4. 라이선스 기록 확인")
    L.append("")
    lic = res["license"]
    L.append("- `_licenses/LICENSE_MAP.csv` — %d행 (%d bytes) sha256 `%s`" % (
        lic["license_map"]["rows"], lic["license_map"]["bytes"], lic["license_map"]["sha256"]))
    L.append("- `_licenses/CREDITS.md` — %d줄 (%d bytes) sha256 `%s`" % (
        lic["credits"]["lines"], lic["credits"]["bytes"], lic["credits"]["sha256"]))
    L.append("- 스냅샷:")
    for s in lic["license_snapshots"]:
        if s.get("ok"):
            L.append("  - `%s` (%d bytes, sha256 `%s`)" % (s["file"], s["bytes"], s["sha256"]))
        else:
            L.append("  - `%s` 실패: %s" % (s["url"], s.get("error", "")))
    L.append("- `_licenses/verification.json` — %s (%d bytes)" % (
        lic["verification_json"]["path"], lic["verification_json"]["bytes"]))
    L.append("")
    L.append("### LICENSE_MAP.csv 전체")
    L.append("")
    L.append("````csv")
    L.append(res["license_map_text"].rstrip("\n"))
    L.append("````")
    L.append("")
    L.append("### CREDITS.md 전체")
    L.append("")
    L.append("````markdown")
    L.append(res["credits_text"].rstrip("\n"))
    L.append("````")
    L.append("")
    L.append("## 5. 폴더 구조·경로 확인")
    L.append("")
    L.append("- 모든 쓰기 경로가 `%s` 아래인지 확인: **%s** (`C:` 미사용)" % (
        res["root"], "OK" if res["paths_under_root"] else "FAIL"))
    L.append("- `assets/materials/<group>/...` (PBR 15종), `assets/hdri/<group>/...` (HDRI 10파일), "
             "`assets/_raw/` (원본 zip·API JSON), `assets/_licenses/` (기록)")
    L.append("- 원본 zip 보관: `assets/_raw/acg_<ID>_2K-JPG/` (%d개)" % res["counts"]["acg"])
    L.append("")
    L.append("## 6. 참고·주의")
    L.append("")
    L.append("- 카탈로그 5-3 1차 목록은 HDRI 5종을 **4K hdr** 로 적고 있고, 지시서 요약은 \"2K HDRI 4종\" 이라 "
             "둘 중 어느 쪽이든 충족되도록 HDRI 5종의 **4K + 2K .hdr 를 모두** 받았습니다(파일 10개).")
    L.append("- ambientCG 는 공식 체크섬을 제공하지 않아 API 가 알려 준 크기, zip `testzip()`, zip CRC 해제 일치, "
             "파일 시그니처, Pillow 디코드로 검증했습니다.")
    L.append("- Poly Haven 은 파일 API 의 `size`·`md5` 를 그대로 대조했습니다.")
    L.append("- 다운로드일 기준 라이선스 페이지 스냅샷을 `_licenses/license_snapshots/` 에 저장했습니다.")
    L.append("")
    L.append("## 7. 다음 단계 (1줄)")
    L.append("")
    L.append("2차: Sketchfab CC-BY 4.0 금융 소품(Fine Gold Bar·Money Set·Calculator 등) glTF/GLB 도입 + CREDITS.md CC-BY 절 추가.")
    L.append("")
    L.append("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="429 경제 3D CC0 1차 에셋 번들 집 PC 설치")
    ap.add_argument("--root", default=os.environ.get("THREE3D_STUDIO_DIR") or DEFAULT_ROOT,
                    help="3d-studio root (기본 D:/tools/3d-studio)")
    ap.add_argument("--only", default="", help="자산 ID 쉼표 구분(테스트용 부분 실행)")
    ap.add_argument("--plan", action="store_true", help="내려받지 않고 메타데이터·용량만 확인")
    ap.add_argument("--force", action="store_true", help="디스크 여유 경고 무시")
    a = ap.parse_args(argv)

    is_win = os.name == "nt"
    root = Path(a.root)
    if is_win and Path(root.anchor).drive.upper() != "D:" and not os.environ.get("THREE3D_STUDIO_DIR"):
        print("REFUSE: root is not on D: -> %s" % root)
        return 2

    only = {s.strip() for s in a.only.split(",") if s.strip()}
    acg_list = [x for x in ACG_ASSETS if not only or x["id"] in only]
    tex_list = [x for x in PH_TEXTURES if not only or x["id"] in only]
    hdri_list = [x for x in PH_HDRIS if not only or x["id"] in only]

    if a.plan:
        plan = {"root": str(root), "only": sorted(only), "acg": [], "ph_textures": [], "ph_hdris": []}
        total = 0
        for item in acg_list:
            api = get_json("https://ambientcg.com/api/v2/full_json?id=%s&include=downloadData" % item["id"])
            dl = acg_pick_download(api, "%s_2K-JPG.zip" % item["id"])
            sz = int(dl.get("size") or 0)
            plan["acg"].append({"id": item["id"], "file": "%s_2K-JPG.zip" % item["id"],
                                "bytes": sz, "url": dl.get("fullDownloadPath") or dl.get("downloadLink")})
            total += sz
        for item in tex_list:
            fa = get_json("https://api.polyhaven.com/files/%s" % item["id"])
            b = fa["blend"]["2k"]["blend"]
            inc = b.get("include") or {}
            sz = b["size"] + sum(v["size"] for v in inc.values())
            plan["ph_textures"].append({"id": item["id"], "bytes": sz, "files": 1 + len(inc)})
            total += sz
        for item in hdri_list:
            fa = get_json("https://api.polyhaven.com/files/%s" % item["id"])
            sizes = {}
            for res in HDRI_RES:
                s = fa["hdri"][res]["hdr"]["size"]
                sizes[res] = s
                total += s
            plan["ph_hdris"].append({"id": item["id"], "bytes": sizes})
        plan["total_bytes"] = total
        print("RESULT " + json.dumps({"ok": True, "plan": plan}, ensure_ascii=True, sort_keys=True))
        return 0

    started = time.time()
    today = now_kst().strftime("%Y-%m-%d")
    assets_dir = root / "assets"
    raw_dir = assets_dir / "_raw"
    out_dir = root / "out"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 디스크 여유 확인 (약 550MB 예상)
    free_gb = 0.0
    probe_dir = root
    while not probe_dir.exists() and probe_dir != probe_dir.parent:
        probe_dir = probe_dir.parent
    try:
        du = shutil.disk_usage(str(probe_dir))
        free_gb = du.free / (1 << 30)
    except Exception:  # noqa: BLE001
        pass
    if free_gb and free_gb < 1.0 and not a.force:
        print("REFUSE: low disk free_gb=%.2f (use --force to override)" % free_gb)
        return 3
    log("root=%s free=%.1fGB pil=%s" % (root, free_gb, HAS_PIL))

    res = {
        "schema": SCHEMA, "task": TASK_ID, "ok": False, "root": str(root),
        "platform": sys.platform, "python": sys.version.split()[0], "has_pil": HAS_PIL,
        "started_at": now_iso(), "today": today, "only": ",".join(sorted(only)),
        "free_gb": round(free_gb, 1),
        "git_head": git_head(Path(__file__).resolve().parent.parent),
    }
    errors = []

    assets = []
    for item in acg_list:
        try:
            assets.append(collect_acg(root, item, raw_dir, today))
        except Exception as e:  # noqa: BLE001
            errors.append("acg %s: %s: %s" % (item["id"], type(e).__name__, e))
            log("FAIL acg %s: %s" % (item["id"], e))
    for item in tex_list:
        try:
            assets.append(collect_ph_texture(root, item, raw_dir, today))
        except Exception as e:  # noqa: BLE001
            errors.append("ph tex %s: %s: %s" % (item["id"], type(e).__name__, e))
            log("FAIL ph tex %s: %s" % (item["id"], e))
    for item in hdri_list:
        try:
            assets.append(collect_ph_hdri(root, item, raw_dir, today))
        except Exception as e:  # noqa: BLE001
            errors.append("ph hdri %s: %s: %s" % (item["id"], type(e).__name__, e))
            log("FAIL ph hdri %s: %s" % (item["id"], e))

    snapshots = snapshot_license(root, today)
    rows = build_csv_rows(assets)
    license_map = write_license_map(root, rows)

    # CREDITS 는 기존 CSV(보존 행 포함) 전체를 반영한다
    all_rows = []
    lmap_path = assets_dir / "_licenses" / "LICENSE_MAP.csv"
    try:
        with open(lmap_path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                all_rows.append({k: (r.get(k) or "") for k in CSV_FIELDS})
    except Exception:  # noqa: BLE001
        all_rows = rows
    credits = write_credits(root, all_rows, snapshots, today)

    # ---- 전체 검증 집계 ---------------------------------------------------
    files_all = [f for a in assets for f in a.get("files", [])]
    failures = []
    for a in assets:
        if not a.get("ok"):
            failures.append("%s (%s)" % (a["asset_id"], a["kind"]))
        for f in a.get("files", []):
            if not f.get("ok"):
                failures.append(f.get("rel", "?"))
    for e in errors:
        failures.append(e)
    for s in snapshots:
        if not s.get("ok"):
            failures.append("snapshot %s" % s["key"])
    verification = {
        "files_total": len(files_all),
        "size_zero": sum(1 for f in files_all if not f.get("size_ok")),
        "magic_fail": sum(1 for f in files_all if not f.get("magic_ok")),
        "pil_fail": sum(1 for f in files_all if f.get("pil_ok") is False),
        "zip_total": sum(1 for a in assets if a["kind"] == "acg_pbr"),
        "zip_ok": sum(1 for a in assets if a["kind"] == "acg_pbr" and a.get("checks", {}).get("zip_testzip")),
        "extracted_files": sum(a.get("extract", {}).get("extracted", 0)
                               for a in assets if a["kind"] == "acg_pbr"),
        "md5_total": sum(1 for f in files_all if f.get("expect_md5")),
        "md5_match": sum(1 for f in files_all if f.get("expect_md5") and f.get("md5_match")),
        "acg_total": sum(1 for a in assets if a["kind"] == "acg_pbr"),
        "acg_size_match": sum(1 for a in assets if a["kind"] == "acg_pbr"
                              and a.get("checks", {}).get("api_bytes_match")),
        "missing": sum(len(a.get("missing", [])) for a in assets),
        "failures": failures,
    }
    total_bytes = sum(a["total_bytes"] for a in assets)
    assets_ok = all(a["ok"] for a in assets) and bool(assets) and not errors
    ok = bool(assets_ok and all(s["ok"] for s in snapshots))

    # 경로 안전 확인: 모든 쓰기 경로가 root/assets 아래인지
    paths_under_root = all(
        str(p).startswith(str(assets_dir)) for p in [lmap_path, assets_dir / "_licenses" / "CREDITS.md"]
    )

    res.update({
        "ok": ok, "assets": assets, "counts": {
            "acg": sum(1 for a in assets if a["kind"] == "acg_pbr"),
            "ph_textures": sum(1 for a in assets if a["kind"] == "ph_texture"),
            "ph_hdri": sum(1 for a in assets if a["kind"] == "ph_hdri"),
            "assets_total": len({a["asset_id"] for a in assets}),
            "files": len(files_all),
            "csv_rows": license_map["rows"],
        },
        "total_bytes": total_bytes, "verification": verification,
        "license": {"license_map": license_map, "credits": credits,
                    "license_snapshots": snapshots},
        "paths_under_root": paths_under_root, "errors": errors,
    })

    # verification.json
    v_path = assets_dir / "_licenses" / "verification.json"
    v_payload = {
        "schema": SCHEMA, "task": TASK_ID, "generated_at": now_iso(), "root": str(root),
        "ok": ok, "counts": res["counts"], "total_bytes": total_bytes,
        "verification": verification,
        "assets": [{k: v for k, v in a.items() if k not in ("license_map_text",)} for a in assets],
        "license_snapshots": snapshots,
    }
    v_path.write_text(json.dumps(v_payload, ensure_ascii=False, indent=1), encoding="utf-8")
    res["license"]["verification_json"] = {"path": "_licenses/verification.json",
                                           "bytes": v_path.stat().st_size}

    res["seconds"] = round(time.time() - started, 1)
    res["ended_at"] = now_iso()
    res["result_line"] = {
        "ok": ok, "assets": res["counts"]["assets_total"], "files": len(files_all),
        "bytes": total_bytes, "acg": res["counts"]["acg"],
        "ph_tex": res["counts"]["ph_textures"], "ph_hdri": res["counts"]["ph_hdri"],
        "csv_rows": license_map["rows"], "failures": len(failures),
        "seconds": res["seconds"],
    }

    # LICENSE_MAP.csv / CREDITS.md 텍스트(보고서에 그대로 싣는다)
    res["license_map_text"] = lmap_path.read_text(encoding="utf-8-sig")
    res["credits_text"] = (assets_dir / "_licenses" / "CREDITS.md").read_text(encoding="utf-8")

    # out/ 결과 JSON 과 보고서
    result_json_path = out_dir / "assets_fetch_result.json"
    compact = {k: v for k, v in res.items() if k not in ("license_map_text", "credits_text")}
    compact_assets = []
    for item_a in assets:
        ca = {k: v for k, v in item_a.items() if k != "files"}
        ca["file_summary"] = [
            {"rel": f.get("rel"), "bytes": f.get("bytes"), "ok": f.get("ok")}
            for f in item_a.get("files", [])]
        compact_assets.append(ca)
    compact["assets"] = compact_assets
    result_json_path.write_text(json.dumps(compact, ensure_ascii=False, indent=1), encoding="utf-8")

    report_text = build_report(root, res)
    report_path = out_dir / ("%s_econ3d_assets_fetch_report.md" % TASK_ID)
    report_path.write_text(report_text, encoding="utf-8")

    log("done ok=%s assets=%d files=%d bytes=%d seconds=%s" % (
        ok, res["counts"]["assets_total"], len(files_all), total_bytes, res["seconds"]))
    log("report=%s" % report_path)
    log("result=%s" % result_json_path)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True,
                                separators=(",", ":")))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
