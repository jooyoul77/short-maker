"""제품 사전 조사기: 스펙·최저가·후기 장단점 → raw/product_{id}.json (sm_product_v1).

외부 호출은 주입 가능한 fetch 로만 한다(기본은 로컬 시드 JSON). 후기 요약은 키워드 규칙(무료·로컬).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from sm.collectors.radar import raw_root
from sm.core.atomic import write_json

CON_WORDS = ("아쉽", "불편", "소음", "시끄", "무겁", "냄새", "고장", "느리", "비싸", "짧", "약하", "깨짐", "단점")
SAFETY_WORDS = ("화재", "과열", "감전", "화상", "누전", "발열", "폭발", "리콜", "유해", "알레르기", "질식")
PRO_WORDS = ("좋", "만족", "편하", "빠르", "조용", "가볍", "튼튼", "추천", "깔끔")


INCIDENT_WORDS = ("느껴", "났", "났다", "뜨거워", "탔", "문제", "위험", "걱정", "주의", "우려", "사고", "이상", "있었", "생겼", "타는", "과열이", "과열됐", "과열되", "중 과열")  # 실제 이상 징후 서술
PROTECT_WORDS = ("방지", "차단", "인증", "안심", "안전", "꺼집", "꺼지", "없어서", "없고", "걱정 없", "걱정이 없")
RELEVANT_WORDS = ("제품", "매트", "전기", "카본", "탄소", "열선", "조절기", "전원", "온도", "세탁", "두께", "무게", "크기", "소음", "발열", "열이", "열은", "배송", "가격", "코드", "선이", "장판", "요가", "무겁", "줄어", "구김")


def is_relevant(text: str, tokens: list[str] | None = None) -> bool:
    """제품과 무관한 문장(다른 상품 후기 등) 거르기: 제품 어휘 또는 입력 키워드 토큰이 있어야 한다."""
    return any(w in text for w in RELEVANT_WORDS) or any(t in text for t in (tokens or []))


def classify_review(text: str) -> str:
    """후기 한 줄 → safety > con > pro > neutral. '단점' 단어 자체는 단서가 아니다(제목·소개 문구에 흔함)."""
    text = text.replace("장단점", "").replace("단점", "")
    if any(w in text for w in SAFETY_WORDS) and not any(w in text for w in PROTECT_WORDS) and any(w in text for w in INCIDENT_WORDS):
        return "safety"
    if any(w in text for w in CON_WORDS):
        return "con"
    if any(w in text for w in PRO_WORDS):
        return "pro"
    return "neutral"


def refine_reviews(reviews: list[str]) -> list[str]:
    """잘린 문장 조각 제거(완결 문장만) + 중복 제거. 단독 완결 한 줄은 그대로 통과."""
    from sm.collectors.web_fetch import clean_review_sentences, dedupe_sentences
    out: list[str] = []
    for r in reviews:
        out += clean_review_sentences(r)
    return dedupe_sentences(out)


def summarize_reviews(reviews: list[str]) -> dict:
    reviews = refine_reviews([str(r) for r in reviews])
    out = {"pros": [], "cons": [], "safety": [], "n": len(reviews)}
    for r in reviews:
        r = str(r).strip()
        k = classify_review(r)
        if k != "neutral":
            out[{"pro": "pros", "con": "cons", "safety": "safety"}[k]].append(r)
    # L4 에 쓰일 첫 단점은 서술어로 끝나는 완결 문장을 앞에(없으면 원래 순서)
    out["cons"].sort(key=lambda c: (0 if re.search(r"(다|요|죠|네|음|함)$", c) else 1, len(c) > 45, -sum(w in c for w in RELEVANT_WORDS)))
    return out


def validate(doc: dict) -> list[str]:
    errs = []
    if doc.get("schema") != "sm_product_v1":
        errs.append("schema != sm_product_v1")
    for k in ("id", "name"):
        if not doc.get(k):
            errs.append(f"{k} 없음")
    if not doc.get("specs"):
        errs.append("specs 비어 있음(실측 스펙 필수)")
    if not doc.get("reviews", {}).get("cons"):
        errs.append("후기 단점 0건 — L4 단점 선공개 불가")
    return errs


def collect(pid: str, seed: dict, fetch: Callable[[str], dict] | None = None) -> dict:
    """seed(로컬) + 선택 fetch(외부 수집 어댑터) → 표준 문서. 가격은 seed.prices 의 최저값."""
    extra = fetch(pid) if fetch else {}
    warnings = list(extra.pop("warnings", [])) if extra else []
    src = {**seed, **extra}
    prices = [int(p["price"]) for p in src.get("prices", []) if p.get("price")]
    reviews = summarize_reviews(src.get("reviews", []))
    return {"schema": "sm_product_v1", "id": pid, "name": src.get("name", ""),
            "specs": src.get("specs", {}), "price_min": min(prices) if prices else None,
            "prices": src.get("prices", []), "reviews": reviews,
            "compare_rows": src.get("compare_rows", []),
            "competitor_videos": src.get("competitor_videos", []), "warnings": warnings,
            "collected_at": time.strftime("%Y-%m-%d")}


def ingest(pid: str, seed: dict, fetch=None) -> Path:
    doc = collect(pid, seed, fetch)
    errs = validate(doc)
    if errs:
        raise ValueError(f"제품 raw 검증 실패: {errs} 수집경고: {doc.get('warnings')}")
    p = raw_root() / f"product_{pid}.json"
    write_json(p, doc)
    return p


def load(path: Path) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    errs = validate(d)
    if errs:
        raise ValueError(f"제품 raw 검증 실패: {errs}")
    return d
