"""자모 CER·핵심어 검사 (작업 지시서 #189). 선검증(voice_precheck)이 쓴다. 업로드 게이트 연결(항목 C)은 보류 중.

임계값의 단일 출처. ai_gateway.quality_gate 는 순환을 피해 함수 안에서만 import 한다.
"""
from __future__ import annotations

import json
import re
import unicodedata

from studio.core.paths import ROOT

CUT_CER_MAX = 0.18          # 컷 전체 CER (선검증 기준, 게이트보다 엄격해야 한다)
TERM_NUMBER_MAX = 0.0       # 숫자+단위
TERM_SHORT_MAX = 0.15       # 도메인 명사·고유명사 2음절 이하
TERM_LONG_MAX = 0.25        # 3음절 이상
CRITICAL_PATH = ROOT / "studio" / "pipeline" / "critical_terms.json"


def jamo(s: str) -> str:
    return unicodedata.normalize("NFD", s or "").replace(" ", "")


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def jamo_cer(ref: str, hyp: str) -> float:
    ref, hyp = jamo(ref), jamo(hyp)
    return edit_distance(ref, hyp) / max(1, len(ref))


def canon(text: str) -> str:
    """숫자·한글수사·영문약어를 한 표준형으로 (게이트와 같은 함수)."""
    from ai_gateway.quality_gate import _canon
    return _canon(text)


def best_match_cer(term: str, hyp: str) -> tuple[float, str]:
    """hyp 안에서 term 과 가장 가까운 창(자모 길이 -1·0·+1) → (CER, 창 문자열)."""
    t, h = jamo(term), jamo(hyp)
    best = (1.0, "")
    for size in (len(t) - 1, len(t), len(t) + 1):
        if size < 1 or not h:
            continue
        for i in range(max(1, len(h) - size + 1)):
            seg = h[i:i + size]
            cer = edit_distance(t, seg) / max(1, len(t))
            if cer < best[0]:
                best = (cer, seg)
    return best


def term_threshold(term: str) -> float:
    c = canon(term)
    if re.search(r"\d", c):
        return TERM_NUMBER_MAX
    return TERM_SHORT_MAX if len(re.findall(r"[가-힣]", c)) <= 2 else TERM_LONG_MAX


def _in_display(key: str, display: str) -> bool:
    from studio.pipeline.number_ko import _LATIN_KEY
    if _LATIN_KEY.match(key):
        return bool(re.search(rf"(?<![A-Za-z]){re.escape(key)}(?![A-Za-z])", display))
    return key in display


def _fixed_terms() -> list[str]:
    try:
        d = json.loads(CRITICAL_PATH.read_text(encoding="utf-8-sig"))
        return [str(t) for t in d.get("terms") or []]
    except (OSError, ValueError, AttributeError):
        return []


def _collect(display: str, spoken: str, extra=None) -> list[tuple[str, str]]:
    """[(핵심어, 출처 number|dict|list|order)] — canon 이 같으면 먼저 것만."""
    from ai_gateway.quality_gate import _fmt_num, native_items, number_items
    from studio.pipeline.number_ko import load_pronunciation
    display = display or ""
    found = [(_fmt_num(v, u), "number") for v, u in number_items(spoken or "") + native_items(spoken or "") if u]
    found += [(val, "dict") for key, val in load_pronunciation()["replace"].items() if _in_display(key, display)]
    found += [(t, "list") for t in _fixed_terms() if t and _in_display(t, display)]
    found += [(str(t), "order") for t in extra or [] if str(t) and _in_display(str(t), display)]
    out, seen = [], set()
    for term, kind in found:
        key = canon(term)
        if key and key not in seen:
            seen.add(key)
            out.append((term, kind))
    return out


def critical_terms(display: str, spoken: str, extra=None) -> list[str]:
    return [t for t, _ in _collect(display, spoken, extra)]


def critical_violations(display: str, spoken: str, heard: str, *, extra=None, context: str = "") -> list[dict]:
    hyp = jamo(canon(heard))
    out = []
    for term, kind in _collect(display, spoken, extra):
        c = canon(term)
        if context and c in context:          # 컷 경계를 넘어간 단어
            continue
        cer, seg = best_match_cer(c, hyp)
        limit = term_threshold(term)
        if round(cer, 3) > limit:
            out.append({"term": term, "cer": round(cer, 3), "threshold": limit,
                        "heard": unicodedata.normalize("NFC", seg), "kind": kind})
    return out


def without_reported(violations: list[dict], values) -> list[dict]:
    """숫자 누락·단위 오인으로 이미 보고한 값의 숫자 위반은 뺀다 (숫자 검사가 우선)."""
    seen = {float(v) for v in values}

    def value(term: str) -> float | None:
        m = re.match(r"-?\d+(?:\.\d+)?", term)
        return float(m.group(0)) if m else None
    return [v for v in violations if not (v["kind"] == "number" and value(v["term"]) in seen)]
