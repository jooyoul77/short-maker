"""쇼츠 영상 내 가격대 표기 규칙 (short_27~): 커버·대본·자막은 범위 표현만, 정확한 가격은 meta.txt·리틀리 배지에만.

- to_range(59900) → "5만 원대" / to_range(8900) → "8천 원대" / 1천 원 미만은 "1천 원 미만".
- exact_prices(text): `59,900원`·`59900 원` 같은 정확한 가격 표현 목록(범위 표현 `5만 원대` 는 통과).
- scrub(text): 정확한 가격을 범위 표현으로 바꾼다. 생성기 프롬프트용 규칙문은 PROMPT_RULE.
"""
from __future__ import annotations

import re

EXACT_RE = re.compile(r"\d[\d,]*\s*원(?!\s*대)")      # 59,900원 / 9800 원 (뒤에 '대'가 붙으면 범위 표현)
PROMPT_RULE = ("가격은 영상(커버 제목·음성·자막)에서 'N만 원대'/'N천 원대' 범위로만 말한다. "
               "'59,900원' 같은 정확한 가격 금지 — 정확한 가격은 meta.txt(설명란·고정댓글)와 리틀리 배지에만 쓴다.")


def to_range(price: int) -> str:
    p = int(price)
    if p >= 10000:
        return f"{p // 10000}만 원대"
    if p >= 1000:
        return f"{p // 1000}천 원대"
    return "1천 원 미만"


def exact_prices(text: str) -> list[str]:
    return [m.group().strip() for m in EXACT_RE.finditer(str(text or ""))]


def scrub(text: str) -> str:
    return EXACT_RE.sub(lambda m: to_range(int(re.sub(r"\D", "", m.group()))), str(text or ""))


def violations(label: str, text: str) -> list[str]:
    return [f"{label} 정확한 가격 노출: '{x}' → '{to_range(int(re.sub(r'[^0-9]', '', x)))}' 로 표기" for x in exact_prices(text)]
