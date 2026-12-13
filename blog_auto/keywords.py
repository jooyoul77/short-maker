"""키워드 선정: 네이버 검색광고 API(scripts.sa_keywords 재사용) → 롱테일 8개. 키 없으면 파일 폴백."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import config, ledger, slots


def _count(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 5 if str(v).strip().startswith("<") else 0


def rank(rows: list[dict], n: int = 8, exclude: set[str] | None = None) -> list[dict]:
    """월 검색수 중간 이상·경쟁 낮음 우선, 4어절 이상 롱테일 가산."""
    exclude = exclude or set()
    comp = {"낮음": 0, "중간": 1, "높음": 2}
    out = []
    for r in rows:
        kw = str(r.get("relKeyword") or "").strip()
        if not kw or kw in exclude:
            continue
        vol = _count(r.get("monthlyPcQcCnt")) + _count(r.get("monthlyMobileQcCnt"))
        if vol < 300:
            continue
        c = comp.get(str(r.get("compIdx")), 1)
        longtail = 1 if len(kw.replace(" ", "")) >= 7 else 0
        out.append({"keyword": kw, "monthly": vol, "comp": r.get("compIdx"), "score": (2 - c) * 3 + longtail * 2 + min(vol, 30000) / 10000})
    out.sort(key=lambda x: -x["score"])
    return out[:n]


def fallback(slot: str, rows: list[dict] | None = None) -> list[dict]:
    cands = []
    for p in sorted((config.ROOT / "data" / "brief").glob("*.md"))[-3:] if (config.ROOT / "data" / "brief").exists() else []:
        try:
            for ln in p.read_text(encoding="utf-8-sig").splitlines():
                m = re.match(r"^\s*(?:[-*]|\d+[.)])\s*(.{4,30})$", ln)
                if m and re.fullmatch(r"[가-힣A-Za-z0-9 ]{4,20}", m.group(1).strip("* ")):
                    cands.append(m.group(1).strip("* "))
        except OSError:
            pass
    for r in reversed(rows if rows is not None else ledger.read()):
        if r.get("keyword"):
            cands.append(r["keyword"])
    cands += slots.SEEDS.get(slot, [])
    seen, out = set(), []
    for c in cands:
        if c not in seen:
            seen.add(c)
            out.append({"keyword": c, "monthly": 0, "comp": "", "score": 0})
    return out[:8]


def select(slot: str, day: str, *, fetch=None, env=None, rows=None) -> dict:
    """-> {"candidates":[...], "keyword":str, "warnings":[...]} + 파일 저장."""
    rows = ledger.read() if rows is None else rows
    used = {r.get("keyword") for r in rows[-40:] if r.get("keyword")}
    warnings, cands = [], []
    if config.has_env("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY") or fetch:
        if fetch is None:
            from scripts import sa_keywords
            e = {**config.env_file()}
            fetch = lambda seed: sa_keywords.fetch(seed, {k: e.get(k, "") for k in
                                  ("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY")})
        pool = []
        for seed in slots.SEEDS.get(slot, [])[:3]:
            try:
                pool += fetch(seed) or []
            except Exception:
                pass
        cands = rank(pool, 8, used)
    if not cands:
        warnings.append("keyword_api_off")
        cands = fallback(slot, rows)
    kw = next((c["keyword"] for c in cands if c["keyword"] not in used), cands[0]["keyword"] if cands else slots.SEEDS[slot][0])
    out = {"slot": slot, "day": day, "keyword": kw, "candidates": cands, "warnings": warnings}
    config.write_json(config.FACTS / f"{day}_{slot}_keywords.json", out)
    return out
