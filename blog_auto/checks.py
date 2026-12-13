"""결정론 검사 — LLM 판단 금지. 차단(block)/경고(warn)로 나눠 돌려준다."""
from __future__ import annotations

import re

from . import config, feedback, slots

ZERO_WIDTH = "​‌‍⁠﻿"
COUPANG_RE = re.compile(r"link\.coupang\.com|coupang\.com/vp|coupa\.ng", re.I)
NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(만\s*)?(?:(\d[\d,]*)\s*)?(%|원|달러|엔|℃|도씨|W|와트)")
CAPTCHA_WORDS = ["자동입력 방지", "캡차", "보안 인증", "비정상적인 접근", "이용이 제한"]
TITLE_PATTERNS = ["단점", "비교", "vs", "VS", "차이", "사용법", "주의점", "후기", "추천", "정리", "순위", "가격", "전기세", "원가"]


def _num(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def extract_numbers(text: str) -> list[tuple[str, float]]:
    """(원문, 값). 3자리 이상 숫자(단위 동반)만. '2만 3,800원' 은 23800."""
    out = []
    for m in NUM_RE.finditer(text):
        first, man, rest, unit = m.group(1), m.group(2), m.group(3), m.group(4)
        v = _num(first)
        if v is None:
            continue
        if man:
            v *= 10000
            if rest and _num(rest) is not None:
                v += _num(rest)
        digits = re.sub(r"\D", "", first + (rest or ""))
        if len(digits) < 3 and not man and unit != "%":      # 퍼센트는 한 자리도 지어내기 쉬워 대조한다
            continue
        out.append((m.group(0).strip(), v))
    return out


def fact_values(facts) -> list[float]:
    """facts(dict/list/str) 안의 모든 숫자 + 만 단위 환산 + 쌍별 합·차(파생값)."""
    blob = facts if isinstance(facts, str) else __import__("json").dumps(facts, ensure_ascii=False)
    vals = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", blob):
        v = _num(m.group(0))
        if v is not None:
            vals.add(v)
    for s, v in extract_numbers(blob):
        vals.add(v)
    base = [v for v in vals if v >= 100]
    for i, a in enumerate(base[:40]):
        for b in base[:40][i + 1:]:
            vals.update((a + b, abs(a - b)))
    if len(base) >= 2:
        vals.add(sum(base[:4]))
    return sorted(vals)


def _match(v: float, vals: list[float]) -> bool:
    tol = max(0.5, abs(v) * 0.005)
    return any(abs(v - f) <= tol or (f > 0 and abs(round(f, -1) - v) < 1) for f in vals)


def unverified_numbers(text: str, facts) -> list[str]:
    vals = fact_values(facts)
    bad = []
    for raw, v in extract_numbers(text):
        if not _match(v, vals) and raw not in bad:
            bad.append(raw)
    return bad


def count_items(body: str) -> tuple[int | None, int]:
    """본문이 '3가지/4종' 처럼 말한 개수와 실제 번호·불릿 리스트 개수."""
    m = re.search(r"(\d)\s*(?:가지|종|개|선)", body)
    said = int(m.group(1)) if m else None
    listed = len(re.findall(r"^\s*(?:\d+[.)]|[-*•])\s+\S", body, re.M))
    return said, listed


def run_checks(draft: dict, slot: str, fb: dict, facts=None, image_count: int | None = None, asg: dict | None = None) -> dict:
    body = str(draft.get("body_markdown") or "")
    title = str(draft.get("title") or "")
    tags = draft.get("tags") or []
    info = {**slots.SLOTS[slot], **{k: v for k, v in (asg or {}).items() if k in ("revenue", "chars", "kind")}}
    viol = []

    def add(rule_id, check, severity, msg):
        viol.append({"rule_id": rule_id, "check": check, "severity": severity, "msg": msg})

    plain = re.sub(r"!\[[^\]]*\]\([^)]*\)|\{\{[^}]*\}\}", "", body)
    plain = re.sub(r"^\|.*\|\s*$", "", plain, flags=re.M)          # 표는 글자수에서 제외
    chars = len(plain.strip())
    rng = tuple(asg["chars"]) if asg and asg.get("degraded") else (feedback.chars_range(fb, slot) or info["chars"])
    if not (rng[0] <= chars <= rng[1]):
        add("CHK-LEN", "length", "block", f"글자수 {chars}자 (허용 {rng[0]}~{rng[1]})")
    for p in fb["banned_phrases"]:
        if p in body or p in title:
            add("CHK-BAN", "banned_phrases", "block" if p in ("결론적으로", "지금 바로 확인하세요", "놀라운 성능", "완벽한") else "warn", f"금지어 '{p}'")
    if any(z in body + title for z in ZERO_WIDTH):
        add("CHK-ZW", "zero_width", "block", "제로폭·BOM 문자 포함")
    links = len(COUPANG_RE.findall(body))
    notice = config.AFFILIATE_NOTICE in body
    if info["revenue"]:
        if links < 1:
            add("CHK-AFF", "affiliate_required", "block", "수익형인데 쿠팡 링크 0건")
        if not notice:
            add("CHK-AFF2", "affiliate_required", "block", "수익형인데 대가성 문구 없음")
    else:
        if links:
            add("CHK-NOAFF", "no_affiliate", "block", f"정보글에 쿠팡 링크 {links}건")
        if notice:
            add("CHK-NOAFF2", "no_affiliate", "block", "정보글에 대가성 문구가 있음")
    if len(tags) != 5:
        add("CHK-TAG", "tag_count", "block", f"태그 {len(tags)}개 (5개여야 함)")
    if not title or len(title) > 100:
        add("CHK-TITLE", "title_longtail", "block", f"제목 길이 {len(title)}자")
    elif info["platform"] == "naver" and not any(k in title for k in TITLE_PATTERNS):
        add("CHK-TITLE2", "title_longtail", "warn", "제목에 검색형 패턴(단점·비교·vs·차이·사용법·주의점) 없음")
    has_table = bool(draft.get("table_rows")) and len(draft["table_rows"]) >= 2
    if not has_table:
        add("CHK-TABLE", "table_required", "block", "비교표 없음")
    said, listed = count_items(body)
    if said and listed and said != listed:
        add("CHK-ITEMS", "free_text", "warn", f"본문은 {said}개라 했는데 리스트 {listed}개")
    unv = unverified_numbers(body + " " + " ".join(" ".join(map(str, r)) for r in draft.get("table_rows") or []), facts) if facts else []
    if unv:
        add("CHK-NUM", "number_grounding", "block", "근거 없는 숫자: " + ", ".join(unv[:6]))
    if image_count is not None and not (4 <= image_count <= 8):
        add("CHK-IMG", "free_text", "warn", f"이미지 {image_count}장 (4~8)")
    if info["kind"] == "foreign" and re.search(r"\d[\d,]*\s*(엔|달러)", body) and not re.search(r"\d[\d,]*\s*원", body):
        add("CHK-FX", "free_text", "warn", "외화만 있고 원화 환산이 없음")
    warn_ai = []
    try:
        from ai_gateway import anti_ai_check
        r = anti_ai_check.check(body, channel="blog")
        warn_ai = [str(x) for x in (r.get("warnings") or r.get("issues") or [])][:5] if isinstance(r, dict) else []
    except Exception:
        pass
    return {"violations": viol, "block": [v for v in viol if v["severity"] == "block"],
            "warn": [v for v in viol if v["severity"] == "warn"], "chars": chars, "links": links,
            "unverified_numbers": unv, "anti_ai_warnings": warn_ai}
