"""4호기(#128) 썸네일 — #123 3원칙 템플릿(stats_longform/thumb_template.py)으로 그린다.

make_thumb_auto_tax(bg, dst) → dst(A안) + dst_B/dst_C + dst_variants.json
"""
from __future__ import annotations

from pathlib import Path

SPEC = {
    "badge": "특집 리포트", "series": "숫자로 읽는 세상",
    "subject": "솔로 연말정산", "big": "최대 39만 원", "sub": "부모님 공제 한 줄",
    "source": "소득세법 §50·§51 · 국세청 안내 · 2026.12 · 세무 자문 아님",
    "title": "12월 30일 지나면 끝? 솔로 직장인 연말정산, 부모님 공제 39만 원·연금 148만 원 (2026.12 기준)",
    "hooks": ["부모님만 올려도 39만 원?", "12월 30일, 뭘 먼저 해야 하나?", "연금 900만, 아직 안 넣었습니까?"],
    "focus": (0.5, 0.34, 0.55, 0.50),
}


def make_thumb_auto_tax(bg: Path, dst: Path, spec: dict | None = None) -> dict:
    from stats_longform.thumb_template import render_variants
    return render_variants(bg, dst, {**SPEC, **(spec or {})})
