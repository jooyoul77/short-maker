"""TTS 대본(tts_text_src)·STT 결과 사전 점검 규칙. 합성 전/후 경고용(차단 아님)."""
from __future__ import annotations

import difflib
import re

_DIG = "일이삼사오육칠팔구"
# '점 팔공'·'일점일영'처럼 소수점 뒤 끝자리 0 을 영/공으로 읽는 표기 → 어색(5,177.80 → 5,177.8 로 읽는 게 자연스럽다)
TRAIL_ZERO_RE = re.compile(rf"점\s*[{_DIG}]+[영공](?=$|[^가-힣]|으로|이|은|는|을|를|와|과|도|에|의|가|로|만)")


def trailing_zero_decimals(text: str) -> list[str]:
    return [m.group(0) for m in TRAIL_ZERO_RE.finditer(text or "")]


def last_word_incomplete(script: str, stt: str, min_ratio: float = 0.6) -> dict | None:
    """STT 마지막 어절이 대본 마지막 어절보다 짧게 끝났거나(접두 일치) 유사도가 낮으면 어미 잘림."""
    def last(t: str) -> str:
        w = re.sub(r"[^가-힣0-9A-Za-z\s]", " ", t or "").split()
        return w[-1] if w else ""
    a, b = last(script), last(stt)
    if not a or not b or a == b:
        return None
    if a.startswith(b) and len(b) < len(a):
        return {"script": a, "stt": b, "why": "prefix"}
    r = difflib.SequenceMatcher(None, a, b).ratio()
    return {"script": a, "stt": b, "why": f"ratio={r:.2f}"} if r < min_ratio else None


def lint_tts_lines(lines: list[str]) -> list[str]:
    out = []
    for i, l in enumerate(lines, 1):
        for z in trailing_zero_decimals(l):
            out.append(f"{i}문단 '{z}': 소수 끝자리 0 은 빼고 읽게 쓴다")
    return out
