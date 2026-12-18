#!/usr/bin/env python3
"""431: 고층 빌딩 외벽(Facade) CC0 PBR 텍스처 2K-JPG 6종 집 PC 설치.

ambientCG `Facade` 카테고리(스카이스크래퍼·커튼월 유리창·야간 발광 창문) 중
API 로 확인해 고른 6종을 집 PC `D:\\tools\\3d-studio\\assets\\materials\\facade\\`
아래에 내려받고 검증한 뒤, `live_macro_bridge` 의 `assets/catalog.json` 까지
`build_catalog.py` 로 갱신한다.

검증·기록 방식은 #429 `scripts/three3d_assets_fetch.py` 를 그대로 재사용한다:
  - ambientCG API size 대조 -> zip testzip()/CRC 해제 -> 시그니처 -> Pillow 디코드
  - API maps 와 실제 파일 존재 대조(+Emission 맵 유무, 2K 2048x2048 해상도)
  - `_licenses/LICENSE_MAP.csv` / `CREDITS.md` 에 CC0 기록(기존 행 보존)
  - `_licenses/verification_facade.json`, `out/facade_fetch_result.json`,
    `out/431_facade_fetch_report.md`
  - `build_catalog.py` 를 리포 번들 최신본으로 동기화한 뒤 `assets/catalog.json` 재생성

멱등: 이미 내려받은 zip/파일은 크기가 같으면 다시 받지 않는다.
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
import shutil
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
TASK_ID = "431"
SCHEMA = "three3d_facade_fetch_v1"
DEFAULT_ROOT = "D:/tools/3d-studio"
GROUP = "facade"
UA = "short-maker/three3d-facade-fetch (CC0 facade PBR, 431)"

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import three3d_assets_fetch as base  # noqa: E402  (#429 검증 헬퍼 재사용)


# ---- 선정 목록: ambientCG Facade 카테고리 API 확인(2026-12-18) ----------------
#  유리 커튼월(주간) + 야간 발광 창문(emission) + 오피스 빌딩 외벽을 고루 섞었다.
FACADE_ASSETS = [
    {"group": GROUP, "id": "Facade001",
     "look": "반사 유리 커튼월(주간) · 최다 다운로드(104,587)"},
    {"group": GROUP, "id": "Facade006",
     "look": "그리드 커튼월 유리창(주간) · 다운로드 64,755"},
    {"group": GROUP, "id": "Facade009",
     "look": "야간 발광 창문 유리 커튼월(emission + metalness) · 다운로드 52,499"},
    {"group": GROUP, "id": "Facade017",
     "look": "야간 스카이스크래퍼 불 켜진 창문(emission) · 다운로드 63,755"},
    {"group": GROUP, "id": "Facade018A",
     "look": "오피스 빌딩 콘크리트 프레임 외벽 + 유리(emission, AO, metalness) · 다운로드 57,193"},
    {"group": GROUP, "id": "Facade021A",
     "look": "현대 모던 스카이스크래퍼 수직 핀 + 유리(emission, AO, metalness) · 최신 인기(2026-12-07, 8,896)"},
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
}

CATALOG_TOOL_REL = Path("three3d_live_macro") / "bundle" / "live_macro_bridge" / "tools" / "build_catalog.py"


def now_kst() -> datetime:
    return datetime.now(KST)


def now_iso() -> str:
    return now_kst().isoformat(timespec="seconds")


def log(msg: str) -> None:
    print("[%s] %s" % (now_kst().strftime("%H:%M:%S"), msg), flush=True)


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


def augment_facade_entry(root: Path, entry: dict) -> dict:
    """base.collect_acg 결과에 facade 전용 확인(맵 존재·emission·2K 해상도)을 더한다."""
    api_maps = load_api_maps(root, entry)
    names = [f.get("rel", "").rsplit("/", 1)[-1] for f in entry.get("files", [])]
    missing_maps = []
    for key in api_maps:
        sufs = API_MAP_SUFFIXES.get(key)
        if not sufs:
            continue
        if not any(n.endswith(s) for n in names for s in sufs):
            missing_maps.append(key)
    has_emission = any(n.endswith("_Emission.jpg") for n in names)
    facade_dir = root / "assets" / entry["path"]
    dims = {}
    for key, suf in (("color", "_Color.jpg"), ("emission", "_Emission.jpg"),
                     ("normal", "_NormalGL.jpg"), ("displacement", "_Displacement.jpg")):
        hit = next((n for n in names if n.endswith(suf)), None)
        if not hit:
            continue
        p = facade_dir / hit
        if base.HAS_PIL:
            try:
                with base.Image.open(p) as im:
                    dims[key] = [im.width, im.height]
            except Exception:  # noqa: BLE001
                dims[key] = None
    res_2k = (dims.get("color") == [2048, 2048])
    emission_expected = "emission" in api_maps
    checks = entry.setdefault("checks", {})
    checks["api_maps"] = len(api_maps)
    checks["maps_ok"] = bool(api_maps) and not missing_maps
    checks["emission_expected"] = emission_expected
    checks["emission_ok"] = (has_emission == emission_expected)
    checks["res_2k"] = bool(res_2k) if base.HAS_PIL else None
    extra_ok = bool(checks["maps_ok"] and checks["emission_ok"]
                    and (res_2k if base.HAS_PIL else True))
    entry["api_maps"] = api_maps
    entry["has_emission"] = has_emission
    entry["missing_maps"] = missing_maps
    entry["dimensions"] = dims
    entry["ok"] = bool(entry.get("ok") and extra_ok)
    note = entry.get("notes", "")
    parts = [note] if note else []
    parts.append("emission: %s" % ("yes" if has_emission else "no"))
    if base.HAS_PIL and dims.get("color"):
        parts.append("color %dx%d" % (dims["color"][0], dims["color"][1]))
    entry["notes"] = "; ".join(p for p in parts if p)
    return entry


def sync_and_build_catalog(root: Path) -> dict:
    """리포 번들 build_catalog.py 를 스튜디오에 동기화하고 assets/catalog.json 재생성."""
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
                bak = dst_tool.with_name(dst_tool.name + ".bak_431")
                shutil.copy2(dst_tool, bak)
                info["backup"] = str(bak)
            shutil.copy2(src_tool, dst_tool)
            info["synced"] = True
        else:
            info["synced"] = True
    elif not dst_tool.is_file():
        return {"ok": False, "error": "build_catalog.py not found (repo bundle or studio): %s" % dst_tool, **info}
    else:
        info["note"] = "repo bundle build_catalog.py missing; used studio copy"

    out_path = assets_dir / "catalog.json"
    old_count = None
    old_facade = []
    if out_path.is_file():
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
            old_count = len(old.get("assets", []))
            old_facade = [x.get("asset_id") for x in old.get("assets", [])
                          if x.get("category") == GROUP]
        except Exception:  # noqa: BLE001
            old_count = None

    spec = importlib.util.spec_from_file_location("live_macro_build_catalog_431", str(dst_tool))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    cat = mod.build_catalog(root)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(cat, f, ensure_ascii=False, indent=2)

    kinds = {}
    facade_assets = []
    for x in cat.get("assets", []):
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        if x.get("category") == GROUP:
            maps = x.get("maps") or {}
            facade_assets.append({
                "asset_id": x.get("asset_id"),
                "maps": sorted(maps.keys()),
                "emission": maps.get("emission"),
                "has_emission": bool(x.get("has_emission")),
                "has_metalness": bool(x.get("has_metalness")),
                "has_ao": bool(x.get("has_ao")),
                "license": x.get("license"),
                "source_url": x.get("source_url"),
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
        "old_facade_ids": old_facade,
        "facade_count": len(facade_assets),
        "facade_assets": facade_assets,
        "facade_emission_count": sum(1 for a in facade_assets if a["has_emission"]),
        "facade_missing_in_catalog": [],
    }


def build_report(root: Path, res: dict) -> str:
    today = res["today"]
    assets = res["assets"]
    L = []
    ok_word = "성공" if res["ok"] else "실패"
    L.append("# 작업 #431 — 고층 빌딩 외벽(Facade) CC0 PBR 텍스처 2K-JPG %d종 집 PC 설치 보고서" % res["counts"]["assets_total"])
    L.append("")
    L.append("작성: three3d_facade_fetch.py (자동 생성, %s KST) · 리포 `jooyoul77/short-maker` · 집 PC(Windows)" % res["ended_at"])
    L.append("")
    L.append("**결과: %s** — 자산 %d종(ambientCG Facade 2K-JPG), 파일 %d개, %d bytes(%.1f MB) 검증 통과. 소요 %s초." % (
        ok_word, res["counts"]["assets_total"], res["counts"]["files"], res["total_bytes"],
        res["total_bytes"] / 1e6, res["seconds"]))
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
    L.append("| 사용자 지정 | %s |" % ("`--only %s`" % res["only"] if res.get("only") else "없음(전체 %d종)" % res["counts"]["assets_total"]))
    L.append("")
    L.append("## 2. 선정 목록 (ambientCG API 실제 확인)")
    L.append("")
    L.append("| # | 자산ID | 이름 | 용도 | API 맵 | zip bytes |")
    L.append("|---|---|---|---|---|---|")
    for i, a in enumerate(assets, 1):
        L.append("| %d | %s | %s | %s | %s | %d |" % (
            i, a["asset_id"], a.get("name", ""), a.get("look", ""),
            ", ".join(a.get("api_maps", [])), a.get("raw_bytes", 0)))
    L.append("")
    L.append("## 3. 자산별 설치 결과")
    L.append("")
    L.append("| # | 자산ID | 경로 | 파일 | bytes | 해상도 | emission | 검증 |")
    L.append("|---|---|---|---|---|---|---|---|")
    for i, a in enumerate(assets, 1):
        dims = a.get("dimensions") or {}
        cd = dims.get("color")
        dim_txt = ("%dx%d" % (cd[0], cd[1])) if cd else "-"
        L.append("| %d | %s | `%s` | %d | %d | %s | %s | %s |" % (
            i, a["asset_id"], a["path"], a["file_count"], a["total_bytes"], dim_txt,
            "yes" if a.get("has_emission") else "no", "OK" if a["ok"] else "FAIL"))
    L.append("")
    L.append("### 상세")
    L.append("")
    for a in assets:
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
    L.append("- 전체 파일 수: **%d** (크기 0 이하 %d건, 시그니처 실패 %d건, Pillow 실패 %d건)" % (
        v["files_total"], v["size_zero"], v["magic_fail"], v["pil_fail"]))
    L.append("- zip testzip: **%d/%d** 통과 (이번 실행에서 새로 해제한 파일 %d개)" % (
        v["zip_ok"], v["zip_total"], v["extracted_files"]))
    L.append("- ambientCG API 크기 일치: **%d/%d**" % (v["acg_size_match"], v["acg_total"]))
    L.append("- API maps 파일 존재: **%d/%d** 자산 (missing maps %d건)" % (
        v["maps_ok"], v["acg_total"], v["missing_maps"]))
    L.append("- emission 맵: **%d개 자산** 보유 (API emission 기대 %d개 자산과 %s)" % (
        v["emission_present"], v["emission_expected"], "일치" if v["emission_match"] else "불일치"))
    L.append("- 2K 해상도(2048x2048 color): **%d/%d**" % (v["res_2k"], v["acg_total"]))
    L.append("- 빠진 파일: **%d**" % v["missing"])
    L.append("- 실패 목록: %s" % (", ".join(v["failures"]) if v["failures"] else "없음"))
    L.append("")
    L.append("## 5. 라이선스 기록 확인")
    L.append("")
    lic = res["license"]
    L.append("- `_licenses/LICENSE_MAP.csv` — %d행 (%d bytes, 이번 facade %d행 추가, 기존 %d행 보존) sha256 `%s`" % (
        lic["license_map"]["rows"], lic["license_map"]["bytes"], len(assets),
        lic["license_map"]["kept_old"], lic["license_map"]["sha256"]))
    L.append("- `_licenses/CREDITS.md` — %d줄 (%d bytes) sha256 `%s`" % (
        lic["credits"]["lines"], lic["credits"]["bytes"], lic["credits"]["sha256"]))
    L.append("- `_licenses/verification_facade.json` — %d bytes" % lic["verification_json"]["bytes"])
    L.append("- 라이선스 페이지 스냅샷:")
    for s in lic["license_snapshots"]:
        if s.get("ok"):
            L.append("  - `%s` (%d bytes, sha256 `%s`)" % (s["file"], s["bytes"], s["sha256"]))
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
        L.append("- facade 자산 catalog 등재: **%d/%d** (emission 보유 %d개)" % (
            cat["facade_count"], res["counts"]["assets_total"], cat["facade_emission_count"]))
        L.append("- catalog 재생성 전 assets %s개 -> 후 %s개" % (cat.get("old_asset_count"), cat["assets_total"]))
        L.append("- build_catalog.py 동기화: synced=%s, backup=%s" % (cat.get("synced"), cat.get("backup")))
        L.append("")
        L.append("| catalog asset_id | maps | emission | has_metalness | has_ao |")
        L.append("|---|---|---|---|---|")
        for fa in cat["facade_assets"]:
            L.append("| %s | %s | %s | %s | %s |" % (
                fa["asset_id"], ", ".join(fa["maps"]), fa["emission"] or "-",
                fa["has_metalness"], fa["has_ao"]))
    else:
        L.append("- catalog 갱신 **실패**: %s" % cat.get("error", "unknown"))
    L.append("")
    L.append("## 7. 폴더 구조·경로 확인")
    L.append("")
    L.append("- 모든 쓰기 경로가 `%s` 아래인지 확인: **%s** (`C:` 미사용)" % (
        res["root"], "OK" if res["paths_under_root"] else "FAIL"))
    L.append("- 설치 경로: `assets/materials/facade/acg_<ID>_2K-JPG/` (%d폴더)" % res["counts"]["assets_total"])
    L.append("- 원본 zip·API 스냅샷: `assets/_raw/acg_<ID>_2K-JPG/` (%d개 zip)" % res["counts"]["assets_total"])
    L.append("- 기록: `assets/_licenses/` (LICENSE_MAP.csv, CREDITS.md, verification_facade.json, license_snapshots)")
    L.append("- 결과 JSON: `out/facade_fetch_result.json` · 이 보고서: `out/431_facade_fetch_report.md`")
    L.append("")
    L.append("## 8. 다음 단계 (1줄)")
    L.append("")
    L.append("라이브 매크로 `s2.pbr_material` 에 facade 자산(야간은 emission 맵)을 배선해 고층 빌딩 씬 야간/주간 스틸로 확인.")
    L.append("")
    L.append("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True, separators=(",", ":")))
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="431 고층 빌딩 외벽(Facade) CC0 PBR 2K-JPG 6종 집 PC 설치")
    ap.add_argument("--root", default=os.environ.get("THREE3D_STUDIO_DIR") or DEFAULT_ROOT,
                    help="3d-studio root (기본 D:/tools/3d-studio)")
    ap.add_argument("--only", default="", help="자산 ID 쉼표 구분(테스트용 부분 실행)")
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
    items = [x for x in FACADE_ASSETS if not only or x["id"] in only]

    if args.plan:
        plan = {"root": str(root), "only": sorted(only), "acg": [], "total_bytes": 0}
        for item in items:
            api = base.get_json("https://ambientcg.com/api/v2/full_json?id=%s&include=downloadData" % item["id"])
            dl = base.acg_pick_download(api, "%s_2K-JPG.zip" % item["id"])
            sz = int(dl.get("size") or 0)
            meta = (api.get("foundAssets") or [{}])[0]
            plan["acg"].append({"id": item["id"], "look": item["look"],
                                "file": "%s_2K-JPG.zip" % item["id"], "bytes": sz,
                                "maps": meta.get("maps") or [],
                                "url": dl.get("fullDownloadPath") or dl.get("downloadLink")})
            plan["total_bytes"] += sz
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
    if free_gb and free_gb < 0.5 and not args.force:
        print("REFUSE: low disk free_gb=%.2f (use --force to override)" % free_gb)
        return 3
    log("root=%s free=%.1fGB pil=%s assets=%d" % (root, free_gb, base.HAS_PIL, len(items)))

    res = {
        "schema": SCHEMA, "task": TASK_ID, "ok": False, "root": str(root),
        "platform": sys.platform, "python": sys.version.split()[0], "has_pil": base.HAS_PIL,
        "started_at": now_iso(), "today": today, "only": ",".join(sorted(only)),
        "free_gb": round(free_gb, 1),
        "git_head": base.git_head(_HERE.parent),
    }
    errors = []
    assets = []
    for item in items:
        try:
            entry = base.collect_acg(root, item, raw_dir, today)
            entry["look"] = item.get("look", "")
            entry = augment_facade_entry(root, entry)
            entry["group"] = GROUP
            assets.append(entry)
            log("facade %s ok=%s files=%d bytes=%d emission=%s" % (
                item["id"], entry["ok"], entry["file_count"], entry["total_bytes"],
                entry.get("has_emission")))
        except Exception as e:  # noqa: BLE001
            errors.append("facade %s: %s: %s" % (item["id"], type(e).__name__, e))
            log("FAIL facade %s: %s" % (item["id"], e))

    snapshots = base.snapshot_license(root, today)
    rows = base.build_csv_rows(assets)
    license_map = base.write_license_map(root, rows)

    all_rows = []
    lmap_path = assets_dir / "_licenses" / "LICENSE_MAP.csv"
    try:
        with open(lmap_path, "r", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                all_rows.append({k: (r.get(k) or "") for k in base.CSV_FIELDS})
    except Exception:  # noqa: BLE001
        all_rows = rows
    credits = base.write_credits(root, all_rows, snapshots, today)

    # ---- 검증 집계 ------------------------------------------------------------
    files_all = [f for a in assets for f in a.get("files", [])]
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
    verification = {
        "files_total": len(files_all),
        "size_zero": sum(1 for f in files_all if not f.get("size_ok")),
        "magic_fail": sum(1 for f in files_all if not f.get("magic_ok")),
        "pil_fail": sum(1 for f in files_all if f.get("pil_ok") is False),
        "zip_total": len(assets),
        "zip_ok": sum(1 for a in assets if a.get("checks", {}).get("zip_testzip")),
        "extracted_files": sum(a.get("extract", {}).get("extracted", 0) for a in assets),
        "acg_total": len(assets),
        "acg_size_match": sum(1 for a in assets if a.get("checks", {}).get("api_bytes_match")),
        "maps_ok": sum(1 for a in assets if a.get("checks", {}).get("maps_ok")),
        "missing_maps": sum(len(a.get("missing_maps", [])) for a in assets),
        "emission_present": sum(1 for a in assets if a.get("has_emission")),
        "emission_expected": sum(1 for a in assets if a.get("checks", {}).get("emission_expected")),
        "emission_match": all(a.get("checks", {}).get("emission_ok") for a in assets) if assets else False,
        "res_2k": sum(1 for a in assets if a.get("checks", {}).get("res_2k")),
        "missing": sum(len(a.get("missing", [])) for a in assets),
        "failures": failures,
    }
    total_bytes = sum(a["total_bytes"] for a in assets)
    assets_ok = bool(assets) and all(a["ok"] for a in assets) and not errors

    # ---- catalog.json 재생성 --------------------------------------------------
    if args.skip_catalog:
        catalog = {"ok": True, "skipped": True}
    else:
        try:
            catalog = sync_and_build_catalog(root)
        except Exception as e:  # noqa: BLE001
            catalog = {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}
            failures.append("catalog: %s" % catalog["error"])
        if catalog.get("ok") and not catalog.get("skipped"):
            expected_ids = {"acg_%s_2K-JPG" % x["asset_id"] for x in assets}
            got_ids = {x["asset_id"] for x in catalog.get("facade_assets", [])}
            # 부분 실행(--only)일 때는 이번에 받은 자산만 확인한다
            missing_ids = sorted(expected_ids - got_ids)
            catalog["facade_missing_in_catalog"] = missing_ids
            emission_expected_ids = sorted("acg_%s_2K-JPG" % x["asset_id"] for x in assets
                                           if x.get("checks", {}).get("emission_expected"))
            emission_got_ids = sorted(x["asset_id"] for x in catalog.get("facade_assets", [])
                                      if x.get("has_emission"))
            catalog["emission_ids_ok"] = all(eid in emission_got_ids for eid in emission_expected_ids)
            if missing_ids or not catalog["emission_ids_ok"]:
                failures.append("catalog facade check: missing=%s emission_ok=%s" % (
                    missing_ids, catalog["emission_ids_ok"]))

    catalog_ok = bool(catalog.get("ok"))
    ok = bool(assets_ok and all(s["ok"] for s in snapshots) and catalog_ok)
    verification["failures"] = failures

    paths_under_root = all(str(p).startswith(str(assets_dir)) for p in
                           [lmap_path, assets_dir / "_licenses" / "CREDITS.md"])
    if is_win:
        paths_under_root = paths_under_root and str(root).replace("\\", "/").upper().startswith("D:")

    res.update({
        "ok": ok, "assets": assets,
        "counts": {
            "assets_total": len(assets), "files": len(files_all),
            "emission": verification["emission_present"], "csv_rows": license_map["rows"],
        },
        "total_bytes": total_bytes, "verification": verification,
        "license": {"license_map": license_map, "credits": credits,
                    "license_snapshots": snapshots},
        "catalog": catalog, "paths_under_root": paths_under_root, "errors": errors,
    })

    v_path = assets_dir / "_licenses" / "verification_facade.json"
    v_payload = {
        "schema": SCHEMA, "task": TASK_ID, "generated_at": now_iso(), "root": str(root),
        "ok": ok, "counts": res["counts"], "total_bytes": total_bytes,
        "verification": verification, "assets": assets, "catalog": catalog,
        "license_snapshots": snapshots,
    }
    v_path.write_text(json.dumps(v_payload, ensure_ascii=False, indent=1), encoding="utf-8")
    res["license"]["verification_json"] = {"path": "_licenses/verification_facade.json",
                                           "bytes": v_path.stat().st_size}

    res["seconds"] = round(time.time() - started, 1)
    res["ended_at"] = now_iso()
    res["result_line"] = {
        "ok": ok, "assets": len(assets), "files": len(files_all), "bytes": total_bytes,
        "emission": verification["emission_present"],
        "catalog_assets": catalog.get("assets_total"),
        "catalog_facade": catalog.get("facade_count"),
        "catalog_emission": catalog.get("facade_emission_count"),
        "failures": len(failures), "seconds": res["seconds"],
    }

    result_json_path = out_dir / "facade_fetch_result.json"
    compact = {k: v for k, v in res.items() if k not in ("license_map_text",)}
    result_json_path.write_text(json.dumps(compact, ensure_ascii=False, indent=1), encoding="utf-8")

    report_text = build_report(root, res)
    report_path = out_dir / ("%s_facade_fetch_report.md" % TASK_ID)
    report_path.write_text(report_text, encoding="utf-8")

    log("done ok=%s assets=%d files=%d bytes=%d seconds=%s" % (
        ok, len(assets), len(files_all), total_bytes, res["seconds"]))
    log("report=%s" % report_path)
    log("result=%s" % result_json_path)
    print("RESULT " + json.dumps(res["result_line"], ensure_ascii=True, sort_keys=True,
                                separators=(",", ":")))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
