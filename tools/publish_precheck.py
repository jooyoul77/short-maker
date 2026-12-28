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


def default_validator(entry: dict) -> list[str]:
    """채널 실제 검증기. 네이버 블로그 원고(draft/spec)는 naver_blog_poster.validate_post. 그 외 채널은 해당 없음."""
    kind = entry.get("kind")
    if kind == "naver_blog" and entry.get("draft"):
        src = entry["draft"]
    elif kind == "naver_blog_update" and isinstance(entry.get("spec"), (dict, str)):
        src = entry["spec"]
    else:
        return []
    from tools import naver_blog_ops  # 지연 import — 실패하면 precheck 가 '검증기 실행 실패'로 차단
    try:
        naver_blog_ops._load(src)
    except ValueError as e:
        return [str(e)]
    return []


def _channel(entry: dict):
    ch = entry.get("channel")
    if ch in cc.CHANNELS:
        return ch
    if entry.get("kind") == "naver_clip_upload":
        return "naver_clip"
    return entry.get("kind") if entry.get("kind") in cc.CHANNELS else None  # 수정·삭제 kind 는 해당 없음


def precheck(entry: dict, *, validator=None, link_check=None, base=None) -> dict:
    """validator=None → default_validator. 검증 생략하려면 validator=lambda e: [] 를 명시."""
    problems: list[str] = []
    try:
        mc.publish_mode(entry)
    except ValueError as e:
        problems.append(str(e))
    try:
        problems += [str(x) for x in ((validator or default_validator)(entry) or [])]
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
    ch = _channel(entry)
    if ch and cc.load(ch, base):
        problems += cc.check_publishable(ch, base)
    return {"ok": not problems, "problems": problems}
