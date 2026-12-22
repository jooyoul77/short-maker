"""blog_auto 초안 생성 → typed_router 검증 재시도 루프 연결(스위치 USE_TYPED_ROUTER=1, 꺼짐이면 기존 경로 그대로).

검증: 본문 N자+(BLOG_TYPED_MIN_CHARS, 기본 1300) · `##` 소제목 6개+ · 비교표 table_rows 3행+.
실패 항목만 피드백으로 붙여 최대 2회 재요청한다. 배정 단이 모두 실패하면 None → 호출자가 기존 체인으로 폴백.
"""
from __future__ import annotations

import json
import os
import re

from ai_gateway import typed_router

TASK_TYPE = "table_draft"
HEADING = re.compile(r"^#{2,3}\s+\S", re.M)


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


def _body(text: str):
    from .draft import parse_json
    return parse_json(text)


def v_chars(text: str):
    d = _body(text)
    if d is None:
        return "JSON 으로 읽히지 않음 — body_markdown 이 든 JSON 하나만 출력"
    n, lo = len(str(d.get("body_markdown") or "").strip()), _int("BLOG_TYPED_MIN_CHARS", 1300)
    return None if n >= lo else f"본문 {n}자 — {lo:,}자 이상으로 보강"


def v_headings(text: str):
    d = _body(text)
    if d is None:
        return None
    n, lo = len(HEADING.findall(str(d.get("body_markdown") or ""))), _int("BLOG_TYPED_MIN_HEADINGS", 6)
    return None if n >= lo else f"소제목(##) {n}개 — {lo}개 이상(6단 골격)으로"


def v_table(text: str):
    d = _body(text)
    if d is None:
        return None
    rows = d.get("table_rows")
    ok = isinstance(rows, list) and len(rows) >= 3 and all(isinstance(r, list) and r for r in rows)
    return None if ok else "비교표 table_rows 가 3행(머리글 포함) 미만"


VALIDATORS = (v_chars, v_headings, v_table)


def inspect(text: str) -> dict:
    """드라이런 리포트용: 세 검증 결과."""
    return {"chars_ok": v_chars(text) is None, "headings_ok": v_headings(text) is None, "table_ok": v_table(text) is None}


def make_gen(fallback, *, router=None, log=None):
    """gen(prompt, config=None) 래퍼. 스위치 꺼짐이면 fallback 그대로 반환."""
    if not typed_router.enabled():
        return fallback
    route = router or typed_router.route_text_validated

    def gen(prompt, config=None):
        r = route(TASK_TYPE, prompt, VALIDATORS, config)
        info = {k: r.get(k) for k in ("provider", "model", "validated", "retries", "violations")}
        if log:
            log("typed_router " + json.dumps(info, ensure_ascii=False))
        gen.last = {**info, **(inspect(r["text"]) if r.get("text") else {})}
        if r.get("text"):
            return {"text": r["text"], "error": None, "provider": r.get("provider"), "model": r.get("model")}
        return fallback(prompt, config=config)    # 배정 단 전부 실패 → 기존 체인
    gen.last = {}
    return gen
