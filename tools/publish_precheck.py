"""버튼 발송 전 precheck — 터질 버튼은 발송 차단."""
from __future__ import annotations

from pathlib import Path

from tools import channel_current as cc
from tools import mode_contract as mc


def _default_link_check(link) -> bool:
    return bool(link) and str(link).startswith("https://")


def _images(entry: dict) -> list:
    spec = entry.get("spec") if isinstance(entry.get("spec"), dict) else {}
    out = list(entry.get("images") or []) + list(spec.get("images") or [])
    if spec.get("image"):
        out.append(spec["image"])
    return out


def precheck(entry: dict, *, validator=None, link_check=None, base=None) -> dict:
    problems: list[str] = []
    try:
        mc.publish_mode(entry)
    except ValueError as e:
        problems.append(str(e))
    if validator is not None:
        try:
            problems += [str(x) for x in (validator(entry) or [])]
        except Exception as e:  # noqa: BLE001
            problems.append(f"검증기 실행 실패: {type(e).__name__}: {e}")
    for img in _images(entry):
        if not Path(str(img)).is_file():
            problems.append(f"이미지 파일 없음: {img}")
    if entry.get("product") or entry.get("requires_partners_link"):
        spec = entry.get("spec") if isinstance(entry.get("spec"), dict) else {}
        link = entry.get("partners_link") or spec.get("partners_link")
        if not (link_check or _default_link_check)(link):
            problems.append("파트너스 링크 미검증")
    ch = entry.get("channel")
    if ch in cc.CHANNELS and cc.load(ch, base):
        problems += cc.check_publishable(ch, base)
    return {"ok": not problems, "problems": problems}
