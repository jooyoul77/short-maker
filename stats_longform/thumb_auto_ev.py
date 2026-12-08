"""3호기(#108) 썸네일 — #123 3원칙 템플릿(stats_longform/thumb_template.py)으로 그린다.

make_thumb_auto_ev(bg, dst) → dst(A안) + dst_B/dst_C + dst_variants.json
"""
from __future__ import annotations

from pathlib import Path

SPEC = {
    "badge": "특집 리포트", "series": "숫자로 읽는 세상",
    "subject": "팔수록 덜 남는 한국차", "big": "원가 4.5배", "sub": "테슬라·중국차·유럽차",
    "source": "독일 4,850유로 vs 중국 1,078유로 · 기준 2026.12 · 투자·구매 권유 아님",
    "title": "한국차는 팔수록 덜 남는다? 테슬라·중국차·유럽차 원가 격차 4.5배 (2026.12 기준)",
    "hooks": ["팔수록 덜 남는 한국차, 왜?", "원가 4.5배, 왜?", "같은 차인데 원가가 4.5배?"],
    "focus": (0.5, 0.34, 0.55, 0.50),
}


def make_thumb_auto_ev(bg: Path, dst: Path, spec: dict | None = None) -> dict:
    from stats_longform.thumb_template import render_variants
    return render_variants(bg, dst, {**SPEC, **(spec or {})})
