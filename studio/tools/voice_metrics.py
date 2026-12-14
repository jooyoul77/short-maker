"""자모 CER·핵심어 검사 (작업 지시서 #189). 선검증(voice_precheck)과 업로드 게이트가 같은 임계값·같은 숫자 비교를 쓴다(#197).

임계값의 단일 출처. ai_gateway.quality_gate 는 순환을 피해 함수 안에서만 import 한다.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from decimal import Decimal

from studio.core.paths import ROOT

CUT_CER_MAX = 0.18          # 컷 전체 CER (선검증 기준, 게이트보다 엄격해야 한다)
TERM_NUMBER_MAX = 0.0       # 숫자+단위
TERM_SHORT_MAX = 0.15       # 도메인 명사·고유명사 2음절 이하
TERM_LONG_MAX = 0.25        # 3음절 이상
CRITICAL_PATH = ROOT / "studio" / "pipeline" / "critical_terms.json"


# ---------------------------------------------------------------- 소수 숫자 비교 (#197 A)
def decimal_digits(v: float) -> str:
    """소수부 자릿 문자열 (105.76→"76", 105.0→""). 끝 0 은 버린다."""
    s = format(Decimal(repr(float(v))), "f")
    return s.split(".", 1)[1].rstrip("0") if "." in s else ""


def numbers_match(a: float, b: float) -> bool:
    """같은 값이거나, 정수부가 같고 소수 자릿수만 잘린 값이면 True. 반올림 근사는 쓰지 않는다."""
    if a == b:
        return True
    if int(a) != int(b) or (a < 0) != (b < 0):
        return False
    x, y = decimal_digits(a), decimal_digits(b)
    return x.startswith(y) or y.startswith(x)


def match_values(want: list[float], heard, tol: bool = True):
    """(못 맞춘 want, 남은 heard Counter, [(want, heard)] 자릿수 차이로 맞춘 짝). heard 값 하나는 한 번만 쓴다."""
    left = Counter(heard)
    rest, missing, rounded = [], [], []
    for v in want:                      # 완전 일치를 먼저 다 소비한다
        if left[v] > 0:
            left[v] -= 1
        else:
            rest.append(v)
    for v in rest:
        h = next((h for h, n in left.items() if n > 0 and numbers_match(v, h)), None) if tol else None
        if h is None:
            missing.append(v)
        else:
            left[h] -= 1
            rounded.append((v, h))
    return missing, +left, rounded


def missing_values(want: list[float], heard, tol: bool = True) -> list[float]:
    return match_values(want, heard, tol)[0]


def number_diff(want: list[float], got: list[float]) -> tuple[list[float], list[float]]:
    """(missing, extra) — 자막 대조용."""
    missing, left, _ = match_values(want, Counter(got))
    return missing, list(left.elements())


def _decimal_term_heard(term: str, hyp: str) -> bool:
    """소수 핵심어: 원문 숫자의 자릿수 접두사(정수부 이상)가 hyp 에 숫자 경계로 있으면 들은 것이다."""
    m = re.match(r"-?(\d+)\.(\d+)", term)
    if not m:
        return False
    ip, digits = m.group(1), m.group(1) + m.group(2)
    return any(re.search(rf"(?<![0-9]){digits[:k]}(?![0-9])", hyp) for k in range(len(ip), len(digits) + 1))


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


_TERM_COMMA = re.compile(r"(?<!\d),(?!\d)")


def _term_head(term: str) -> str:
    """#305: 사전 값이 구두점으로 이어져 있으면 숫자가 든 앞 조각만 비교한다.

    사전 값 '100엔, 이' 는 canon 에서 '100엔이' 가 되어, 조사를 적지 않은 STT('100엔 816원')와
    0.25 차이로 헛걸림이 났다(#303 후보 1 은 cer 0.0·누락 0 이었는데 이것만으로 탈락).
    쉼표 뒤 조사는 핵심어가 아니다. 숫자 사이 쉼표(7,000)·소수점(105.76)은 자르지 않고,
    숫자가 든 조각이 없으면(예: '미·일') 원문을 그대로 둔다.
    """
    parts = [x.strip() for x in _TERM_COMMA.split(term or "") if x.strip()]
    if len(parts) < 2:
        return term
    return next((x for x in parts if re.search(r"\d", canon(x))), term)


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
        term = _term_head(term)          # #305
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
        if _decimal_term_heard(term, hyp):    # canon 은 소수점을 지우므로 원문에서 판정 (#197)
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
