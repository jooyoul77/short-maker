"""6호기(#293) 썸네일 — #123 3원칙 템플릿(stats_longform/thumb_template.py)으로 그린다.

make_thumb_auto_jp_rates(bg, dst) → dst(A안) + dst_B/dst_C + dst_variants.json
"""
from __future__ import annotations

from pathlib import Path

from stats_longform.episodes_auto_jp_rates import TITLE

SPEC = {
    "badge": "일본 금리", "series": "숫자로 읽는 세상",
    "subject": "100엔", "big": "816원", "sub": "19년 만에 최저",
    "source": "재무성·일본은행·연준 · 2026.12.14 · 투자 권유 아님",
    "title": TITLE,
    "hooks": ["금리 올리는데 엔화가 왜?", "나랏빚 1,323조 엔", "차트 4장으로 정리"],
    "focus": (0.5, 0.34, 0.55, 0.50),
}


def make_thumb_auto_jp_rates(bg: Path, dst: Path, spec: dict | None = None) -> dict:
    from stats_longform.thumb_template import render_variants
    return render_variants(bg, dst, {**SPEC, **(spec or {})})
