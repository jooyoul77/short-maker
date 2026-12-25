"""키워드 선정: 네이버 검색광고 API(scripts.sa_keywords 재사용) → 롱테일 8개. 키 없으면 파일 폴백.

#399 개편 (주열님 확정 지시 2026-12-17 "신문·뉴스에 나온 것을 키워드로 정보 발행과 상품 글을 분리"):
- 정보 슬롯(`slots.INFO_SLOTS`)은 **뉴스·생활 이슈 씨앗만** 쓴다(상품 씨앗 금지).
- `마스크`·업소용 잡템은 아예 후보에서 뺀다(`config/keyword_rules.json`).
- 최근 7일 글과 주제 토큰이 겹치면 후보에서 뺀다(3일 연속 마스크 사고 방지).
- 씨앗은 날짜별로 회전하고, 그 달 이슈 토큰이 들어간 후보에 가점한다.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from . import config, dedup, ledger, slots

RULES_PATH = config.CONFIG_DIR / "keyword_rules.json"
DEFAULT_RULES = {
    "banned_terms": ["마스크", "업소용", "업소", "식당용", "위생용품", "업장"],
    "stopwords": ["추천", "가격", "비교", "방법", "사용법", "후기", "순위", "종류", "차이", "정리",
                  "할인", "특가", "최저가", "인기", "베스트", "효과", "정보", "주의", "장단점"],
    "recent_topic_days": 7,
    "issue_seeds": {},
}
_RULES: dict | None = None


def rules() -> dict:
    global _RULES
    if _RULES is None:
        out = json.loads(json.dumps(DEFAULT_RULES, ensure_ascii=False))
        try:
            raw = json.loads(Path(RULES_PATH).read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, type(out.get(k))) or out.get(k) is None:
                        out[k] = v
        except (OSError, ValueError):
            pass
        _RULES = out
    return _RULES


def reset_rules() -> None:
    """테스트·설정 변경 후 캐시를 비운다."""
    global _RULES
    _RULES = None


def _count(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 5 if str(v).strip().startswith("<") else 0


LONGTAIL = (3, 4)        # 이 어절 수를 가장 선호
WORD_SCORE = {1: -8, 2: -3, 3: 5, 4: 5}


def words(kw: str) -> int:
    return len(str(kw).split())


def banned(kw: str, r: dict | None = None) -> bool:
    r = r or rules()
    return any(t and t in str(kw) for t in r.get("banned_terms", []))


def topic_tokens(kw: str, r: dict | None = None) -> set[str]:
    """주제 비교용 토큰 — 일반어(추천·가격…)는 뺀다."""
    r = r or rules()
    stop = set(r.get("stopwords", []))
    return {w for w in re.split(r"\s+", str(kw or "")) if len(w) >= 2 and w not in stop}


def _row_day(row: dict) -> date | None:
    v = str(row.get("date") or "")
    try:
        return date.fromisoformat(v[:10])
    except ValueError:
        return None


def recent_topics(rows: list[dict], day, days: int | None = None, r: dict | None = None) -> set[str]:
    """최근 `days`일(기본 7) 안에 쓴 글들의 주제 토큰."""
    r = r or rules()
    d = slots.to_date(day)
    span = int(days if days is not None else r.get("recent_topic_days", 7))
    lo = d - timedelta(days=max(0, span - 1))
    out: set[str] = set()
    for row in rows or []:
        rd = _row_day(row)
        if rd and lo <= rd <= d:
            out |= topic_tokens(row.get("keyword", ""), r)
    return out


def rank(rows: list[dict], n: int = 8, exclude: set[str] | None = None, day=None, min_vol: int = 150,
         *, rows_ledger: list[dict] | None = None, slot: str = "", recent_rows: list[dict] | None = None) -> list[dict]:
    """3~4어절 우선 + 월 검색수 + 경쟁 낮음 + 이슈 토큰 가산.

    #399 하드 필터: 금지어(마스크·업소용)·최근 7일 주제 중복은 **점수 감점이 아니라 제외**.
    """
    exclude = exclude or set()
    day = day or config.now_kst()
    r = rules()
    fresh_terms = slots.fresh_terms(day)
    it = slots.is_it_slot(slot)
    base_seeds = slots.IT_SEEDS if it else slots.issue_seeds(day)
    issue = set(base_seeds) | set(topic_tokens(" ".join(base_seeds), r))
    recent = recent_topics(rows_ledger or [], day, r=r)
    if recent_rows:                       # #8053618984: 14일 미발행 초안·runs 의 키워드·제목 토큰까지
        recent |= dedup.used_tokens(recent_rows, lambda x: topic_tokens(x, r))
    comp = {"낮음": 3, "중간": 1, "높음": -3}
    out = []
    for row in rows:
        kw = str(row.get("relKeyword") or "").strip()
        if not kw or kw in exclude or banned(kw, r):
            continue
        if it and not slots.it_topic_ok(kw):  # IT 슬롯: 생활어 혼입 원천 차단 + IT 낱말 필수
            continue
        kws = topic_tokens(kw, r)
        if kws & recent or (recent_rows and dedup.is_duplicate(kw, recent_rows, lambda x: topic_tokens(x, r))["dup"]):
            continue                          # 최근 주제와 같은 낱말(부분 포함 포함)이면 새 주제가 아니다
        vol = _count(row.get("monthlyPcQcCnt")) + _count(row.get("monthlyMobileQcCnt"))
        if vol < min_vol:
            continue
        w = words(kw)
        sc = WORD_SCORE.get(w, 1 if w >= 5 else -8)
        sc += 3 if vol <= 8000 else -2
        sc += comp.get(str(row.get("compIdx")), 1)
        if any(t in kw for t in fresh_terms):
            sc += 4
        if any(t and t in kw for t in issue):
            sc += 6
        out.append({"keyword": kw, "monthly": vol, "comp": row.get("compIdx"), "score": sc, "words": w,
                    "fresh": any(t in kw for t in fresh_terms), "issue": any(t and t in kw for t in issue)})
    out.sort(key=lambda x: (-x["score"], x["monthly"]))
    return out[:n]


def fallback(slot: str, rows: list[dict] | None = None) -> list[dict]:
    cands = []
    if slot not in slots.INFO_SLOTS and slot not in slots.IT_SLOTS:       # 정보 슬롯은 상품·브리프 후보를 쓰지 않는다(#399)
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
    cands += slots.seeds_for(slot, config.now_kst())
    if not cands:                          # 이슈 씨앗조차 없으면 그 달 기본값
        cands = list(slots.IT_SEEDS) if slot in slots.IT_SLOTS else (slots.issue_seeds(config.now_kst()) or list(slots.SEEDS.get(slot, [])))
    seen, out = set(), []
    r = rules()
    for c in cands:
        if c in seen or banned(c, r):
            continue
        if slot in slots.IT_SLOTS and not slots.it_topic_ok(c):
            continue
        seen.add(c)
        out.append({"keyword": c, "monthly": 0, "comp": "", "score": 0})
    return out[:8]


def select(slot: str, day: str, *, fetch=None, env=None, rows=None, recent_rows=None) -> dict:
    """-> {"candidates":[...], "keyword":str, "warnings":[...]} + 파일 저장.

    #8053618984: 발행 장부뿐 아니라 최근 14일 runs·미발행 초안(drafts/·facts/)의 키워드·제목도 중복 차단한다.
    IT 슬롯(blogger_0800)은 IT 시드·IT 낱말 후보만 쓴다.
    """
    rows = ledger.read() if rows is None else rows
    if recent_rows is None:
        recent_rows = [x for x in dedup.recent_all(day, rows) if not (x.get("date") == str(day)[:10] and x.get("slot") == slot)]
    used = {r.get("keyword") for r in rows[-40:] if r.get("keyword")} | {x.get("keyword") for x in recent_rows if x.get("keyword")}
    tt = lambda x: topic_tokens(x)
    warnings, cands = [], []
    seeds = slots.seeds_for(slot, day)[:4]
    if not seeds:
        warnings.append("no_seeds")
    if (config.has_env("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY") or fetch) and seeds:
        if fetch is None:
            from scripts import sa_keywords
            e = {**config.env_file()}
            fetch = lambda seed: sa_keywords.fetch(seed.replace(" ", ""), {k: e.get(k, "") for k in
                                  ("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY")})
        pool, err = [], ""
        for seed in seeds:
            try:
                pool += fetch(seed) or []
            except Exception as x:   # #295: 사유 종류만 남긴다(키 값 금지)
                code = getattr(getattr(x, "response", None), "status_code", None) or getattr(x, "code", None)
                err = err or (f"HTTP{code}" if isinstance(code, int) else type(x).__name__)
        cands = rank(pool, 8, used, day, min_vol=50 if len(pool) < 20 else 150, rows_ledger=rows, slot=slot, recent_rows=recent_rows)
        if not cands:
            warnings.append(f"keyword_api_error:{err}" if err and not pool else f"keyword_pool_empty:{len(pool)}")
    if not cands:
        if not warnings:
            warnings.append("keyword_api_off")
        cands = fallback(slot, rows)
    # 후보 단계에서 한 번 더: 최근 14일 어떤 글과도 토큰이 겹치면 제외(fallback 경로 포함)
    fresh = []
    dropped = 0
    for c in cands:
        if c["keyword"] in used or dedup.is_duplicate(c["keyword"], recent_rows, tt)["dup"]:
            dropped += 1
            continue
        fresh.append(c)
    if dropped:
        warnings.append(f"keyword_dup_dropped:{dropped}")
    cands = fresh
    kw = cands[0]["keyword"] if cands else ""
    if not kw:
        warnings.append("keyword_all_duplicate")
    out = {"slot": slot, "day": day, "keyword": kw, "candidates": cands, "warnings": warnings,
           "seeds": seeds, "source": "it" if slot in slots.IT_SLOTS else "issue" if slot in slots.INFO_SLOTS else "product"}
    config.write_json(config.FACTS / f"{day}_{slot}_keywords.json", out)
    return out
