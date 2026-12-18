#!/usr/bin/env python3
"""파크원 1호기용 미보유 CC0 PBR(ambientCG 2K-JPG) 추가 다운로드 + 카탈로그 갱신.

#429/#431 의 검증 헬퍼(three3d_assets_fetch)와 카탈로그 동기화(three3d_facade_fetch)를 재사용한다.
존재하지 않는 ID 는 실패로 기록하고 계속 진행한다. 마지막 줄: RESULT {...}
"""
from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import three3d_assets_fetch as base  # noqa: E402
import three3d_facade_fetch as fac  # noqa: E402

ROOT = Path(os.environ.get("THREE3D_STUDIO_DIR") or "D:/tools/3d-studio")
ITEMS = [
    ("metal_painted", "PaintedMetal004"),
    ("facade", "Facade022A"), ("facade", "Facade023A"), ("facade", "Facade024A"), ("facade", "Facade025A"),
    ("concrete_asphalt", "Concrete034"), ("concrete_asphalt", "Concrete036"), ("concrete_asphalt", "Concrete046"),
    ("tiles", "Tiles138"),
]


def main() -> int:
    today = fac.now_kst().strftime("%Y-%m-%d")
    raw_dir = ROOT / "assets" / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    ok_ids, fail = [], []
    assets = []
    for group, aid in ITEMS:
        try:
            e = base.collect_acg(ROOT, {"group": group, "id": aid}, raw_dir, today)
            assets.append(e)
            (ok_ids if e.get("ok") else fail).append(aid if e.get("ok") else "%s(verify)" % aid)
        except Exception as ex:  # noqa: BLE001
            fail.append("%s: %s" % (aid, str(ex)[:80]))
    if assets:
        snaps = base.snapshot_license(ROOT, today)
        base.write_license_map(ROOT, base.build_csv_rows(assets))
        rows = []
        with open(ROOT / "assets/_licenses/LICENSE_MAP.csv", encoding="utf-8-sig", newline="") as f:
            rows = [{k: (r.get(k) or "") for k in base.CSV_FIELDS} for r in csv.DictReader(f)]
        base.write_credits(ROOT, rows, snaps, today)
    cat = fac.sync_and_build_catalog(ROOT)
    print("RESULT " + json.dumps({"ok": bool(ok_ids) and bool(cat.get("ok")), "downloaded": ok_ids,
                                  "failed": fail, "catalog_ok": cat.get("ok")}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
