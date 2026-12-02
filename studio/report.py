"""운영 리포트 (스펙 §10-3-5): output/reports/summary.csv  (kit, 씬수, 길이, 렌더초, 파일크기, 생성일)."""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from studio.core.paths import ROOT, KitPaths

HEAD = ["kit", "scenes", "duration_s", "render_s", "size_mb", "created"]


def row(kit: str) -> dict | None:
    kp = KitPaths(kit)
    if not kp.final.exists() or not kp.project.exists():
        return None
    p = json.loads(kp.project.read_text(encoding="utf-8"))
    rep = {}
    if kp.report.exists():
        try:
            rep = json.loads(kp.report.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    st = rep.get("stages", {})
    secs = (st.get("render") or {}).get("seconds", "")
    st_ = kp.final.stat()
    return {"kit": kit, "scenes": len(p["scenes"]), "duration_s": round(p["meta"]["duration"], 2),
            "render_s": secs, "size_mb": round(st_.st_size / 1048576, 2),
            "created": datetime.fromtimestamp(st_.st_mtime).strftime("%Y-%m-%d %H:%M")}


def update(kits: list[str]) -> Path:
    """summary.csv 를 kit 기준으로 갱신한다 (같은 kit 은 덮어쓰고, 다른 kit 행은 보존)."""
    f = ROOT / "output" / "reports" / "summary.csv"
    f.parent.mkdir(parents=True, exist_ok=True)
    rows: dict[str, dict] = {}
    if f.exists():
        with f.open(encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                rows[r["kit"]] = r
    for k in kits:
        r = row(k)
        if r:
            rows[k] = r
    with f.open("w", encoding="utf-8-sig", newline="") as fh:  # BOM: 엑셀에서 한글/숫자 깨짐 방지
        w = csv.DictWriter(fh, fieldnames=HEAD)
        w.writeheader()
        w.writerows(rows[k] for k in sorted(rows))
    return f
