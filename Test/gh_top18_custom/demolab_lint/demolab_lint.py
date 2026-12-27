"""DemoLab 패턴(리서치 원문 검증·산출물 재열람·탈-AI 디자인)의 결정론적 검사기.
1) verify_claims: 대본/차트 수치 vs 원문 레코드(값·단위·출처·날짜) 교차검증
2) lint_html: 폰트 크기 3단계 이하, 흔한 AI 레이아웃 패턴 탐지
"""
from __future__ import annotations
import re


def verify_claims(claims: list[dict], sources: dict[str, dict], tol=1e-9) -> list[str]:
    """claims: {id,value,unit,source_id}. sources: {source_id:{value,unit,url,date}}. 문제 목록(빈 목록=통과)."""
    errs = []
    for c in claims:
        s = sources.get(c.get("source_id"))
        if not s:
            errs.append(f"{c['id']}: 출처 없음")
            continue
        if not s.get("url") or not s.get("date"):
            errs.append(f"{c['id']}: 출처 url/date 누락")
        if c["unit"] != s["unit"]:
            errs.append(f"{c['id']}: 단위 불일치 {c['unit']}≠{s['unit']}")
        elif abs(c["value"] - s["value"]) > tol:
            errs.append(f"{c['id']}: 수치 불일치 {c['value']}≠{s['value']}")
    return errs


_AI_PATTERNS = {
    "gradient-text": r"background-clip\s*:\s*text",
    "purple-gradient": r"linear-gradient\([^)]*(#8b5cf6|#7c3aed|#a855f7|purple)",
    "emoji-bullet": r"<li[^>]*>\s*[\U0001F300-\U0001FAFF✅✨⭐]",
    "glassmorphism": r"backdrop-filter\s*:\s*blur",
    "neon-glow": r"box-shadow\s*:[^;]*0 0 \d{2,}px",
}


def lint_html(html: str, max_font_tiers=3) -> list[str]:
    errs = []
    sizes = set(re.findall(r"font-size\s*:\s*([\d.]+)(px|rem|em|vw)", html))
    if len(sizes) > max_font_tiers:
        errs.append(f"폰트 크기 {len(sizes)}단계 > {max_font_tiers}")
    for name, pat in _AI_PATTERNS.items():
        if re.search(pat, html, re.I):
            errs.append(f"AI 레이아웃 패턴: {name}")
    return errs
