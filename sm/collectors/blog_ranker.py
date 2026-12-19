"""블로그 상위 10위 랭커 수집·분석기 → raw/blog_bench_{id}.json (sm_blog_bench_v1).

수집(검색 결과 + 글 HTML)은 주입 가능한 fetch 로만 한다(기본 = 로컬 시드, 네트워크 없음).
글 한 편 분석은 규칙 기반(무료·로컬): 제목 패턴, H2/H3 흐름, 글자수, 이미지·표·체크리스트, 질문 소제목, CTA 위치.
저장하는 것은 구조 수치와 소제목 뿐이다 — 본문 문장은 저장하지 않는다(복제·짜깁기 방지).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable

from sm.collectors.radar import raw_root
from sm.core.atomic import write_json

TOP_N = 10
MIN_POSTS = 5
CTA_WORDS = ("설명란", "고정댓글", "구매", "링크", "최저가", "확인하기", "신청", "문의")
QUESTION_RE = re.compile(r"(\?|왜|어떻게|무엇|뭐가|얼마|괜찮|될까|일까|할까|인가요)")
TITLE_RULES = (("number", re.compile(r"\d")), ("question", QUESTION_RE),
               ("compare", re.compile(r"(vs|VS|비교|차이)")), ("review", re.compile(r"(후기|리뷰|써보니|솔직)")),
               ("rec", re.compile(r"(추천|best|BEST|순위|TOP)", re.I)))


def title_patterns(title: str) -> list[str]:
    return [k for k, rx in TITLE_RULES if rx.search(title)] or ["plain"]


def analyze_post(post: dict) -> dict:
    """post: {rank,title,url,markdown}. markdown 은 ## 소제목·표(|)·![]·- [ ] 를 쓰는 정규화 본문."""
    md = post.get("markdown") or ""
    lines = md.splitlines()
    heads = [(len(m.group(1)), m.group(2).strip()) for ln in lines if (m := re.match(r"^(#{2,3})\s+(.*)$", ln))]
    plain = re.sub(r"\s+", "", re.sub(r"^(#{1,3}\s.*|\|.*|!\[.*)$", "", md, flags=re.M))
    n = max(len(plain), 1)
    cta_pos = [round(m.start() / max(len(md), 1), 2) for m in re.finditer("|".join(CTA_WORDS), md)]
    return {"rank": post.get("rank"), "title": post.get("title", ""), "title_len": len(post.get("title", "")),
            "title_patterns": title_patterns(post.get("title", "")),
            "h2": [t for lv, t in heads if lv == 2], "h3": [t for lv, t in heads if lv == 3],
            "chars": len(plain), "images": len(re.findall(r"!\[", md)),
            "tables": len(re.findall(r"^\|\s*-{2,}", md, flags=re.M)),
            "checklist": len(re.findall(r"^\s*(- \[ \]|□|☑)", md, flags=re.M)),
            "question_heads": [t for _, t in heads if QUESTION_RE.search(t)],
            "cta_count": len(cta_pos), "cta_pos": cta_pos[:1] + cta_pos[-1:] if cta_pos else [], "density": round(len(cta_pos) / n * 1000, 2)}


def collect(bid: str, keyword: str, seed: dict, fetch: Callable[[str], dict] | None = None) -> dict:
    """seed(로컬) + 선택 fetch(검색 수집 어댑터) → 상위 10위 분석 문서."""
    extra = dict(fetch(keyword)) if fetch else {}
    warnings = list(extra.pop("warnings", []))
    src = {**seed, **extra}
    posts = sorted(src.get("posts", []), key=lambda p: p.get("rank") or 99)[:TOP_N]
    return {"schema": "sm_blog_bench_v1", "id": bid, "keyword": keyword, "engine": src.get("engine", "seed"),
            "facts": src.get("facts", {}), "reader_questions": src.get("reader_questions", []),
            "posts": [analyze_post(p) | {"url": p.get("url", "")} for p in posts], "warnings": warnings,
            "collected_at": time.strftime("%Y-%m-%d")}


def validate(doc: dict) -> list[str]:
    errs = []
    if doc.get("schema") != "sm_blog_bench_v1":
        errs.append("schema != sm_blog_bench_v1")
    if not doc.get("keyword"):
        errs.append("keyword 없음")
    n = len(doc.get("posts", []))
    if n < MIN_POSTS:
        errs.append(f"랭커 {n}건 < {MIN_POSTS}건(상위 10위 벤치마킹 불가)")
    if any(len(str(p.get("body", ""))) for p in doc.get("posts", [])):
        errs.append("본문 저장 금지(구조 수치만)")
    f = doc.get("facts", {})
    if not f.get("specs"):
        errs.append("facts.specs(실측 스펙) 없음")
    if not f.get("cons"):
        errs.append("facts.cons(단점) 없음 — 단점 선공개 불가")
    return errs


def ingest(bid: str, keyword: str, seed: dict, fetch=None) -> Path:
    doc = collect(bid, keyword, seed, fetch)
    errs = validate(doc)
    if errs:
        raise ValueError(f"블로그 벤치 raw 검증 실패: {errs} 수집경고: {doc.get('warnings')}")
    p = raw_root() / f"blog_bench_{bid}.json"
    write_json(p, doc)
    return p


def load(path: Path) -> dict:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    errs = validate(d)
    if errs:
        raise ValueError(f"블로그 벤치 raw 검증 실패: {errs}")
    return d
