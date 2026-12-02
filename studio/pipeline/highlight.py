"""바이럴 자막 강조: 숫자·가격·핵심어를 색(+약간 확대)으로 강조하는 ASS 오버라이드 태그 삽입. 표준 라이브러리만.

반드시 ass_text() 를 먼저 통과한 문자열(줄바꿈이 리터럴 \\N)을 넣는다. 반대 순서면 ass_text 가 { } 를 ( ) 로 바꿔 태그가 깨진다.
"""
from __future__ import annotations

import re

HIGHLIGHT_DEFAULT = {
    "enabled": True,
    "color": "&H0000FFFF",        # ASS 는 BGR. &H00 00 FF FF = 노랑
    "number_color": "&H0000FFFF",
    "keywords": ["종결템", "무조건", "딱 하나", "완판", "역대급", "오늘만", "가성비"],
    "scale": 104,                 # 0 이면 크기 변화 없음
    "bold": False,
}
MAX_PAIRS = 6      # 한 줄에 강조가 이보다 많으면 앞 KEEP_PAIRS 개만 (도배 방지)
KEEP_PAIRS = 3

_UNITS = r"(?:만원|원|%|％|개|매|팩|세트|배|초|분|시간|kg|g|ml|mL|L|종|가지)"
_NUM = (r"(?<![A-Za-z])(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*" + _UNITS + r"(?![A-Za-z])"
        r"|\d{1,3}(?:,\d{3})+(?![\d,]))")
NUM_RE = re.compile(_NUM)
TAG_RE = re.compile(r"(\{[^}]*\})")


def style_cfg(style: dict) -> dict:
    """스타일 dict 의 'highlight' 키를 기본값과 병합해 돌려준다."""
    return {**HIGHLIGHT_DEFAULT, **((style or {}).get("highlight") or {})}


def _kw_re(keywords) -> re.Pattern | None:
    ks = sorted({k for k in (keywords or []) if k}, key=len, reverse=True)   # 긴 것부터 ("딱 하나" > "하나")
    return re.compile("|".join(re.escape(k) for k in ks)) if ks else None


def _spans(seg: str, kre) -> list[tuple[int, int, str]]:
    out = [(m.start(), m.end(), "num") for m in NUM_RE.finditer(seg)]
    if kre:
        for m in kre.finditer(seg):
            if not any(m.start() < e and s < m.end() for s, e, _ in out):   # 숫자 우선, 겹치면 키워드 버림
                out.append((m.start(), m.end(), "kw"))
    return sorted(out)


def _tags(cfg: dict, primary: str):
    def col(c):
        return f"\\1c{c}&"
    pre_extra = (f"\\fscx{cfg['scale']}\\fscy{cfg['scale']}" if cfg["scale"] else "") + ("\\b1" if cfg["bold"] else "")
    post_extra = ("\\fscx100\\fscy100" if cfg["scale"] else "") + ("\\b0" if cfg["bold"] else "")
    return (lambda c: "{" + col(c) + pre_extra + "}"), "{" + col(primary) + post_extra + "}"


def _line(line: str, cfg: dict, kre, primary: str) -> str:
    parts = TAG_RE.split(line)             # 기존 ASS 태그 구간은 건드리지 않는다
    found = []                             # (part_index, start, end, kind)
    for pi, seg in enumerate(parts):
        if pi % 2 == 1 or not seg:
            continue
        found += [(pi, s, e, k) for s, e, k in _spans(seg, kre)]
    if not found:
        return line
    if len(found) > MAX_PAIRS:
        found = found[:KEEP_PAIRS]
    open_tag, close_tag = _tags(cfg, primary)
    by_part: dict[int, list] = {}
    for pi, s, e, k in found:
        by_part.setdefault(pi, []).append((s, e, k))
    for pi, spans in by_part.items():
        seg, out, pos = parts[pi], [], 0
        for s, e, k in spans:
            out.append(seg[pos:s])
            out.append(open_tag(cfg["number_color"] if k == "num" else cfg["color"]) + seg[s:e] + close_tag)
            pos = e
        out.append(seg[pos:])
        parts[pi] = "".join(out)
    return "".join(parts)


def markup(text: str, style: dict) -> str:
    """ass_text() 를 거친 문자열(줄바꿈 \\N)에 강조 태그를 넣어 돌려준다. 태그는 줄을 넘지 않는다."""
    cfg = style_cfg(style)
    if not cfg["enabled"] or not text or not text.strip():
        return text
    kre = _kw_re(cfg["keywords"])
    primary = (style or {}).get("primary") or "&H00FFFFFF"
    out = r"\N".join(_line(ln, cfg, kre, primary) for ln in text.split(r"\N"))
    return out if TAG_RE.sub("", out).strip() else text      # 태그만 남으면 원문 유지
