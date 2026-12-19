"""제품 쇼츠 수집기 어댑터: 주문서 로드 + 기존 1차 필터(ai_gateway.quality_gate) 호출.

기존 프로덕션 코드는 수정하지 않고 import 만 한다(외부 호출 없음).
"""
from __future__ import annotations

from pathlib import Path

from .local import load_json


def load_product_order(path: Path) -> dict:
    d = load_json(path)
    if not (d.get("script") or d.get("narration") or d.get("scenes")):
        raise ValueError("주문서에 script/narration/scenes 없음")
    d.setdefault("title", d.get("hook_text") or "제품 쇼츠")
    return d


def script_gate(order: dict) -> dict:
    from ai_gateway.quality_gate import check_shorts_order
    return check_shorts_order(order)


def script_lines(order: dict) -> list[str]:
    from ai_gateway.quality_gate import _script_lines
    return _script_lines(order)
