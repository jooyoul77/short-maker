"""publish mode 계약 단일 소스 — 전 계층 허용값은 draft|live 2개뿐."""
from __future__ import annotations

MODES = ("draft", "live")
_LEGACY_QA = ("safe", "normal")  # naver_blog 큐의 콘텐츠 QA 값(발행 mode 아님) → draft 로 취급


def check_mode(m) -> str:
    if m not in MODES:
        raise ValueError(f"mode 는 {'/'.join(MODES)} 만 허용: {m!r}")
    return m


def publish_mode(entry: dict) -> str:
    m = (entry or {}).get("mode")
    if m in (None, "", "draft") or m in _LEGACY_QA:
        return "draft"
    return check_mode(m)
