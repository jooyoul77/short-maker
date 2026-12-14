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


LONGTAIL = (3, 4)        # 이 어절 수를 가장 선호
WORD_SCORE = {1: -8, 2: -3, 3: 5, 4: 5}


def words(kw: str) -> int:
    return len(str(kw).split())


def rank(rows: list[dict], n: int = 8, exclude: set[str] | None = None, day=None, min_vol: int = 150) -> list[dict]:
    """3~4어절 초세부 우선 + 월 검색수 150~8000(응답 20행 미만이면 50~) + 경쟁 낮음 + 시즌 토큰 가산. 동점은 월 검색수 오름차순."""
    exclude = exclude or set()
    fresh_terms = slots.fresh_terms(day or config.now_kst())
    recent = [set(x.split()) for x in exclude]
    comp = {"낮음": 3, "중간": 1, "높음": -3}
    out = []
    for r in rows:
        kw = str(r.get("relKeyword") or "").strip()
        if not kw or kw in exclude:
            continue
        vol = _count(r.get("monthlyPcQcCnt")) + _count(r.get("monthlyMobileQcCnt"))
        if vol < min_vol:
            continue
        w = words(kw)
        sc = WORD_SCORE.get(w, 1 if w >= 5 else -8)
        sc += 3 if vol <= 8000 else -2
        sc += comp.get(str(r.get("compIdx")), 1)
        fresh = any(t in kw for t in fresh_terms)
        sc += 4 if fresh else 0
        kws = set(kw.split())
        if any(len(kws & u) >= 2 for u in recent):
            sc -= 2
        out.append({"keyword": kw, "monthly": vol, "comp": r.get("compIdx"), "score": sc, "words": w, "fresh": fresh})
    out.sort(key=lambda x: (-x["score"], x["monthly"]))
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
            fetch = lambda seed: sa_keywords.fetch(seed.replace(" ", ""), {k: e.get(k, "") for k in
                                  ("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY")})
        pool, err = [], ""
        for seed in slots.SEEDS.get(slot, [])[:3]:
            try:
                pool += fetch(seed) or []
            except Exception as x:   # #295: 사유 종류만 남긴다(키 값 금지)
                code = getattr(getattr(x, "response", None), "status_code", None) or getattr(x, "code", None)
                err = err or (f"HTTP{code}" if isinstance(code, int) else type(x).__name__)
        cands = rank(pool, 8, used, day, min_vol=50 if len(pool) < 20 else 150)
        if not cands:
            warnings.append(f"keyword_api_error:{err}" if err and not pool else f"keyword_pool_empty:{len(pool)}")
    if not cands:
        if not warnings:
            warnings.append("keyword_api_off")
        cands = fallback(slot, rows)
    kw = next((c["keyword"] for c in cands if c["keyword"] not in used), cands[0]["keyword"] if cands else slots.SEEDS[slot][0])
    out = {"slot": slot, "day": day, "keyword": kw, "candidates": cands, "warnings": warnings}
    config.write_json(config.FACTS / f"{day}_{slot}_keywords.json", out)
    return out
