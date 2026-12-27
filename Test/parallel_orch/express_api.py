"""W2-1: POST /express 긴급 직통 패스트 레인 핸들러 초안 (mini_bridge 미마운트, 순수 함수).

읽기 전용 긴급 확인 전용. 큐 대기·git 스냅샷 없이 즉시 실행(1슬롯, 타임아웃 60초 상한).
쓰기·삭제·외부 반영·gpu/phone 락 작업은 400 거부.
"""
from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
from typing import Callable

TIMEOUT_CAP = 60.0
READ_KINDS = {"url_check", "fact_check", "file_stat", "status_check"}
DENY_KINDS = {"write", "delete", "publish", "upload", "render", "deploy"}
DENY_NEEDS = {"gpu", "phone", "gpu_lock", "phone_lock"}
DENY_WORDS = re.compile(r"(삭제|발행|업로드|덮어쓰|\brm\b|\bdel\b|git\s+(push|reset|commit)|--publish|>\s*\S)", re.I)

_slot = threading.Semaphore(1)  # 1슬롯


def validate(req: dict) -> str | None:
    """거부 사유 문자열 또는 None(통과)."""
    kind = str(req.get("kind") or "")
    if kind in DENY_KINDS:
        return f"쓰기/외부 반영 작업 거부: {kind}"
    if kind not in READ_KINDS:
        return f"읽기 전용 종류만 허용: {sorted(READ_KINDS)}"
    needs = {str(n).lower() for n in (req.get("needs") or [])}
    if needs & DENY_NEEDS:
        return "gpu_lock/phone_lock 작업 거부"
    if req.get("write") or req.get("readonly") is False:
        return "readonly=true 필수"
    if DENY_WORDS.search(str(req.get("target") or "") + " " + str(req.get("prompt") or "")):
        return "쓰기·삭제·발행 의도 감지"
    return None


def post_express(body: bytes | str, runner: Callable[[dict], object]) -> tuple[int, dict]:
    try:
        req = json.loads(body)
        if not isinstance(req, dict):
            raise ValueError
    except (ValueError, TypeError):
        return 400, {"error": "잘못된 JSON"}
    why = validate(req)
    if why:
        return 400, {"error": why}
    try:
        timeout = min(float(req.get("timeout") or TIMEOUT_CAP), TIMEOUT_CAP)
    except (TypeError, ValueError):
        return 400, {"error": "timeout 은 숫자"}
    if timeout <= 0:
        return 400, {"error": "timeout 은 양수"}
    if not _slot.acquire(blocking=False):
        return 429, {"error": "express 슬롯 사용 중(1슬롯)"}
    try:
        pool = ThreadPoolExecutor(max_workers=1)  # 호출마다 새로: 타임아웃 난 러너가 다음 요청을 막지 않게
        fut = pool.submit(runner, req)
        try:
            return 200, {"result": fut.result(timeout=timeout)}
        except FutTimeout:
            fut.cancel()
            return 504, {"error": f"타임아웃 {timeout:g}초"}
        except Exception as e:  # 러너 오류는 내용 노출 최소화
            return 500, {"error": type(e).__name__}
    finally:
        pool.shutdown(wait=False)
        _slot.release()
