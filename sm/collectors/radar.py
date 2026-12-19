"""레이더(해외경제/떡상) 출력 → 공용 raw 표준 포맷(sm_raw_v1) 적재. 외부 호출 없음.

경로: {SM_RAW_ROOT or D:\\shared_assets\\raw}/{kind}/{YYYY-MM-DD}_{id}.json
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from sm.core.atomic import write_json

KINDS = ("overseas_econ", "viral")
REQUIRED = ("title",)


def raw_root() -> Path:
    return Path(os.environ.get("SM_RAW_ROOT", r"D:\shared_assets\raw"))


def normalize_items(kind: str, rows: list[dict]) -> list[dict]:
    """레이더 행 → {title, url, metric, text} 최소 공통 필드(해석 없음)."""
    out = []
    for r in rows:
        title = str(r.get("title") or r.get("headline") or "").strip()
        if not title:
            continue
        out.append({"title": title, "url": r.get("url") or r.get("link") or "",
                    "metric": r.get("views") or r.get("view_count") or r.get("value"),
                    "text": r.get("summary") or r.get("text") or ""})
    return out


def validate(doc: dict) -> list[str]:
    errs = []
    if doc.get("schema") != "sm_raw_v1":
        errs.append("schema != sm_raw_v1")
    if doc.get("kind") not in KINDS:
        errs.append(f"kind 오류: {doc.get('kind')}")
    if not doc.get("items"):
        errs.append("items 비어 있음")
    for i, it in enumerate(doc.get("items", [])):
        for k in REQUIRED:
            if not it.get(k):
                errs.append(f"items[{i}].{k} 없음")
    return errs


def ingest(kind: str, rows: list[dict], source: str, day: str | None = None) -> Path:
    """raw 문서를 검증 후 원자적으로 적재하고 경로를 돌려준다."""
    items = normalize_items(kind, rows)
    day = day or time.strftime("%Y-%m-%d")
    doc = {"schema": "sm_raw_v1", "kind": kind, "source": source, "collected_at": day, "items": items}
    errs = validate(doc)
    if errs:
        raise ValueError(f"raw 검증 실패: {errs}")
    rid = hashlib.sha256(json.dumps(items, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]
    p = raw_root() / kind / f"{day}_{rid}.json"
    write_json(p, doc)
    return p


def load_raw(path: Path) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    errs = validate(d)
    if errs:
        raise ValueError(f"raw 검증 실패: {errs}")
    return d
