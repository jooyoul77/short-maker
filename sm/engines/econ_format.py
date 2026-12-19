"""경제 쇼츠 포맷 게이트(감사 §5): focus25(25초 집중형) ↔ standard(기존 45~60초) 선택식.

주문서 `format` 키(없으면 standard). focus25 규칙:
- 길이 ≤25초(target_sec 상한, 대본 글자수 ÷ 6자/초 추정 모두)
- 첫 3초(첫 장면 대사)에 결론 숫자 또는 손실 표현, 인사·채널명 금지
- 시리즈 번호 `N/M` (주문서 series:{n,m} 또는 제목에 'N/M')
standard: target_sec 가 45~60 안이어야 한다(키가 있을 때만 검사 — 기존 에피소드 호환).
"""
from __future__ import annotations

import re

CPS = 6.0  # 한국어 TTS 대략 초당 글자수(공백 제외)
GREET = re.compile(r"(안녕|환영|여러분|반갑|채널|구독자|오늘은|오늘도)")
LOSS = re.compile(r"(손해|놓치|놓칩|잃|날리|손실|못 받|못받|더 내|더 냅|추징|폭락|떨어)")
SERIES = re.compile(r"(\d+)\s*/\s*(\d+)")
FORMATS = ("standard", "focus25")


def _chars(t: str) -> int:
    return len(re.sub(r"\s+", "", t or ""))


def series_label(ep: dict) -> str | None:
    s = ep.get("series")
    if isinstance(s, dict) and s.get("n") and s.get("m") and 1 <= int(s["n"]) <= int(s["m"]):
        return f"{int(s['n'])}/{int(s['m'])}"
    for t in [ep.get("title", ""), *ep.get("title_candidates", [])]:
        m = SERIES.search(str(t))
        if m and 1 <= int(m.group(1)) <= int(m.group(2)):
            return m.group(0).replace(" ", "")
    return None


def est_seconds(ep: dict) -> float:
    return sum(_chars(s.get("narration", "")) for s in ep.get("scenes", [])) / CPS


def check(ep: dict, fmt: str | None = None) -> list[str]:
    fmt = fmt or ep.get("format") or "standard"
    if fmt not in FORMATS:
        return [f"format 은 {'|'.join(FORMATS)} 중 하나: {fmt!r}"]
    errs: list[str] = []
    ts = ep.get("target_sec")
    if fmt == "standard":
        if ts and not (45 <= min(ts) and max(ts) <= 60):
            errs.append(f"standard 는 target_sec 45~60 (현재 {ts})")
        return errs
    if ts and max(ts) > 25:
        errs.append(f"focus25 는 target_sec 상한 25초 이내 (현재 {ts})")
    est = est_seconds(ep)
    if est > 25:
        errs.append(f"focus25 대본 추정 {est:.0f}초 > 25초 (글자수 ÷ {CPS:.0f}자/초)")
    scenes = ep.get("scenes") or []
    first = (scenes[0].get("narration", "") if scenes else "")
    head = first[: int(CPS * 3 * 1.3)]  # 첫 3초 안에 읽히는 앞부분
    if GREET.search(head):
        errs.append(f"첫 3초 인사·채널명 금지: {head!r}")
    if not (re.search(r"\d", head) or LOSS.search(head)):
        errs.append(f"첫 3초에 결론 숫자 또는 손실 훅이 없음: {head!r}")
    if not series_label(ep):
        errs.append("시리즈 번호 N/M 없음 (series:{n,m} 또는 제목에 '3/5')")
    return errs
