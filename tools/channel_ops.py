r"""통합 ChannelOps — 4채널(naver_blog/blogger/naver_clip/youtube) 공통 create/update/delete.

dispatch(channel, action, payload, confirm_title='', dry_run=True)
- payload: create {"spec":{...}} / update {"post_id":..,"spec":{...}} / delete {"post_id":..}
- 공통 안전장치: confirm_title 가드(update/delete), verify_result(url:null 차단), elapsed_ms.
- naver_blog·blogger 는 기존 *_ops 모듈 재사용. naver_clip·youtube 는 얇은 어댑터 —
  dry_run 만 구현, 실행(dry_run=False)은 not_wired 로 차단(주열님 1탭 컨펌 대상).
외부 변경은 dry_run=False 명시 + 각 채널 모듈의 자체 가드를 통과할 때만.
"""
from __future__ import annotations

import time

ACTIONS = ("create", "update", "delete")


def _blog_adapter(modname: str):
    def run(action, payload, confirm_title, dry_run):
        import importlib
        m = importlib.import_module(f"tools.{modname}")
        spec, pid = payload.get("spec"), payload.get("post_id")
        if action == "create":
            return m.create(spec, dry_run=dry_run)
        if action == "update":
            return m.update(pid, spec, confirm_title, dry_run=dry_run)
        return m.delete(pid, confirm_title, dry_run=dry_run)
    return run


def _thin_adapter(channel: str, required: tuple):
    """naver_clip/youtube — dry_run 계획만. 실행은 실기 연결 전까지 not_wired."""
    def run(action, payload, confirm_title, dry_run):
        spec = payload.get("spec") or {}
        if action == "create":
            miss = [k for k in required if not spec.get(k)]
            if miss:
                return {"ok": False, "state": "failed", "error": f"필수 항목 누락: {miss}"}
        elif not payload.get("post_id"):
            return {"ok": False, "state": "failed", "error": "post_id 필요"}
        plan = {"channel": channel, "action": action, "post_id": payload.get("post_id"),
                "title": spec.get("title"), "mode": "draft" if channel == "naver_clip" else "private"}
        if dry_run:
            return {"ok": True, "state": "dry_run", **plan}
        return {"ok": False, "state": "not_wired", "error": "실기 연결 전 — 실행 차단", **plan}
    return run


REGISTRY = {
    "naver_blog": _blog_adapter("naver_blog_ops"),
    "blogger": _blog_adapter("blogger_blog_ops"),
    "naver_clip": _thin_adapter("naver_clip", ("title", "video")),
    "youtube": _thin_adapter("youtube", ("title", "video")),
}


def guard_confirm(action: str, confirm_title: str) -> str | None:
    if action in ("update", "delete"):
        t = str(confirm_title or "")
        if not t.strip():
            return "confirm_title 필수(update/delete)"
        if t != t.strip():
            return "confirm_title 앞뒤 공백 — 차단"
    return None


def verify_result(res: dict, action: str, dry_run: bool) -> dict:
    """실제 create/update 성공인데 url 이 비면 실패로 돌린다(url:null 차단)."""
    ok = res.get("ok", res.get("state") not in ("failed", "needs_login", "not_wired"))
    if not dry_run and action in ("create", "update") and ok and not res.get("url"):
        return {**res, "ok": False, "state": "url_null", "error": "발행 결과에 url 없음 — 실패 처리"}
    return {**res, "ok": bool(ok)}


def dispatch(channel: str, action: str, payload: dict | None = None, confirm_title: str = "",
             dry_run: bool = True) -> dict:
    t0 = time.perf_counter()
    base = {"channel": channel, "action": action, "dry_run": dry_run}

    def done(res):
        return {**res, **base, "elapsed_ms": int((time.perf_counter() - t0) * 1000)}

    if channel not in REGISTRY:
        return done({"ok": False, "state": "failed", "error": f"알 수 없는 채널: {channel}"})
    if action not in ACTIONS:
        return done({"ok": False, "state": "failed", "error": f"알 수 없는 액션: {action}"})
    err = guard_confirm(action, confirm_title)
    if err:
        return done({"ok": False, "state": "blocked", "error": err})
    try:
        res = REGISTRY[channel](action, payload or {}, confirm_title, dry_run)
    except Exception as e:  # 재시도 0회
        return done({"ok": False, "state": "failed", "error": f"{type(e).__name__}: {e}"})
    return done(verify_result(res, action, dry_run))
