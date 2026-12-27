r"""구글 블로거 수정·삭제·등록 어댑터 (Test 계). 기본 dry_run=True — 네트워크 0회.

실제 호출은 dry_run=False + confirm 일치 + client 주입이 모두 있어야 한다.
client 는 Blogger API v3 래퍼(update/delete/insert 메서드)이며 이 모듈은 자격증명을 다루지 않는다.
confirm 규칙: update/delete 는 confirm == post_id, create_post 는 confirm == 초안 파일명(확장자 제외).
"""
from __future__ import annotations

import re
from pathlib import Path

_POST_ID = re.compile(r"^\d{6,}$")


def _check(post_id: str, confirm: str) -> str:
    pid = str(post_id or "").strip()
    if not _POST_ID.match(pid):
        raise ValueError("postId 는 숫자 6자리 이상")
    if str(confirm or "").strip() != pid:
        raise ValueError("confirm 과 postId 불일치 — 차단")
    return pid


def update(post_id: str, html: str, confirm: str, *, dry_run: bool = True, client=None) -> dict:
    pid = _check(post_id, confirm)
    if "<" not in (html or ""):
        raise ValueError("본문이 HTML 이 아님")
    plan = {"action": "update", "post_id": pid, "html_chars": len(html), "dry_run": dry_run}
    if dry_run:
        return plan
    _need(client)
    return {**plan, "result": client.update(pid, html)}


def delete(post_id: str, confirm: str, *, dry_run: bool = True, client=None) -> dict:
    pid = _check(post_id, confirm)
    plan = {"action": "delete", "post_id": pid, "dry_run": dry_run}
    if dry_run:
        return plan
    _need(client)
    return {**plan, "result": client.delete(pid)}


def create_post(draft_path: str, confirm: str, *, dry_run: bool = True, client=None) -> dict:
    p = Path(draft_path)
    if str(confirm or "").strip() != p.stem:
        raise ValueError("confirm 과 초안 파일명 불일치 — 차단")
    if not p.is_file():
        raise ValueError(f"초안 파일 없음: {p}")
    html = p.read_text(encoding="utf-8")
    if "<" not in html:
        raise ValueError("본문이 HTML 이 아님")
    plan = {"action": "create", "draft": p.name, "html_chars": len(html), "dry_run": dry_run}
    if dry_run:
        return plan
    _need(client)
    return {**plan, "result": client.insert(html)}


def _need(client) -> None:
    if client is None:
        raise ValueError("dry_run=False 는 client 주입 필요")
