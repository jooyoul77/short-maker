"""ledger.jsonl(멱등·이미지 장수 변주·layout 서명) + status.json + published.md."""
from __future__ import annotations

import json
from pathlib import Path

from . import config

LEDGER = config.STATE_DIR / "ledger.jsonl"
STATUS = config.STATE_DIR / "status.json"
PUBLISHED_MD = config.STATE_DIR / "published.md"
STATES = ["published", "failed", "skipped", "outside_window", "not_active", "review_failed", "already_published",
          "disabled", "fact_check_failed", "dry_run", "mode_hold"]


def read(path: Path | None = None) -> list[dict]:
    path = path or LEDGER
    out = []
    try:
        for ln in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def append(rec: dict, path: Path | None = None) -> None:
    path = path or LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def is_published(date: str, slot: str, rows: list[dict] | None = None) -> bool:
    rows = read() if rows is None else rows
    return any(r.get("date") == date and r.get("slot") == slot and r.get("state") == "published" for r in rows)


def last_published(slot: str | None = None, rows: list[dict] | None = None, before: str | None = None) -> dict | None:
    rows = read() if rows is None else rows
    for r in reversed(rows):
        if r.get("state") == "published" and (slot is None or r.get("slot") == slot) and (before is None or r.get("date", "") < before):
            return r
    return None


def pick_image_count(slot: str, date: str, rows: list[dict] | None = None, lo=4, hi=8) -> int:
    """직전 글(슬롯 무관, 가장 최근 발행)과 다른 장수. 결정론."""
    last = (last_published(None, rows) or {}).get("image_count")
    choices = [n for n in range(lo, hi + 1) if n != last]
    key = sum(ord(c) for c in f"{date}{slot}")
    return choices[key % len(choices)]


def layout_signature(order: list[str]) -> str:
    return "-".join(order)


def pick_layout(date: str, slot: str, rows: list[dict] | None = None) -> list[str]:
    """사진·표·문단 순서 — 직전 글과 다른 순서."""
    base = ["cover", "table", "products", "scene"]
    rots = [base[i:] + base[:i] for i in range(1, 4)] + [list(reversed(base)), base]
    last = (last_published(None, rows) or {}).get("layout")
    cands = [r for r in rots if layout_signature(r) != last] or rots
    return cands[sum(ord(c) for c in f"{date}{slot}") % len(cands)]


def build_status(prev: dict | None, day: str, slot: str, entry: dict, open_errors: list[dict], now_s: str) -> dict:
    st = prev if isinstance(prev, dict) and prev.get("schema") == "blog_auto_status_v1" else {
        "schema": "blog_auto_status_v1", "slots": {}, "open_errors": [], "last_ok": {"slot": "", "at": ""}}
    if st.get("day") != day:
        st["slots"] = {}
    st["day"], st["updated_at"] = day, now_s
    st["slots"][slot] = entry
    st["open_errors"] = open_errors
    if entry.get("state") == "published":
        st["last_ok"] = {"slot": slot, "at": now_s}
    return st


def write_status(st: dict, path: Path | None = None) -> None:
    config.write_json(path or STATUS, st)


def update_published_md(rec: dict, path: Path | None = None) -> None:
    path = path or PUBLISHED_MD
    head = "# 발행 요약\n\n| 날짜 | 슬롯 | 제목 | URL | 키워드 | 이미지 |\n|---|---|---|---|---|---|\n"
    try:
        body = path.read_text(encoding="utf-8")
    except OSError:
        body = head
    row = (f"| {rec.get('date','')} | {rec.get('slot','')} | {rec.get('title','')} | {rec.get('url','')} | "
           f"{rec.get('keyword','')} | {rec.get('image_count','')} |\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + row, encoding="utf-8")
