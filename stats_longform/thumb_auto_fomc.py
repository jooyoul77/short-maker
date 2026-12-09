"""5호기(#159) 썸네일 — #123 3원칙 템플릿(stats_longform/thumb_template.py)으로 그린다.

make_thumb_auto_fomc(bg, dst) → dst(A안) + dst_B/dst_C + dst_variants.json
"""
from __future__ import annotations

from pathlib import Path

SPEC = {
    "badge": "속보", "series": "숫자로 읽는 세상",
    "subject": "12월 FOMC", "big": "4.6%", "sub": "2027년 금리 전망",
    "source": "연준 SEP · 2026.12.09 · 투자 권유 아님",
    "title": "미국 금리 4.00~4.25% 인상, 진짜 변수는 2027년 4.6% 점도표 (2026.12.10 FOMC 결과)",
    "hooks": ["금리 또 올렸다, 왜?", "2027년 4.6%, 무슨 뜻?", "점도표가 진짜 변수"],
    "focus": (0.5, 0.34, 0.55, 0.50),
}


def make_thumb_auto_fomc(bg: Path, dst: Path, spec: dict | None = None) -> dict:
    from stats_longform.thumb_template import render_variants
    return render_variants(bg, dst, {**SPEC, **(spec or {})})
