"""워커 2트랙(lane_main / lane_side) 라우터 + 태스크 하드 타임아웃 (순수 함수, 부수효과 없음).

규칙은 docs/specs/worker_dual_lane.md. 모호하면 항상 lane_main (안전 우선).
기존 studio.worker 의 heavy/code/light 락과는 별개의 상위 분류이며, 워커 연동은 옵트인이다.
"""
from __future__ import annotations

import os
import re
from typing import Callable

LANE_MAIN = "lane_main"
LANE_SIDE = "lane_side"

DEFAULT_TASK_TIMEOUT_SEC = 25 * 60

# lane_side 대상 경로 (소문자·슬래시 정규화 후 비교)
SIDE_PREFIXES = ("d:/roblox-deck-survival/", "d:/shorts_preview/")
SIDE_REL_PREFIXES = ("docs/",)
# 경로에 하나라도 들어 있으면 무조건 lane_main (실전 코드·렌더·발행)
MAIN_PATHS = ("d:/shorts-maker", "shorts-queue/", "studio/", "blog_auto", "tools/", "scripts/", "tests/")
MAIN_WORDS = re.compile(r"git\s+(?:commit|push)|git_push|커밋|푸시|렌더|render|blog_auto|업로드|발행", re.I)
INDEPENDENT_TAG = re.compile(r"\[독립\]")
_PATH_RE = re.compile(r"[a-z]:/[^\s'\"`)\]]*|(?<![\w/])(?:[\w.-]+/)+[\w.-]*")


def _norm(text: str) -> str:
    return text.replace("\\", "/").lower()


def _is_side_path(p: str) -> bool:
    return p.startswith(SIDE_PREFIXES) or p.startswith(SIDE_REL_PREFIXES)


def route(text: str, name: str = "") -> str:
    """태스크 본문(+파일명)으로 레인을 정한다.

    1) main 신호(실전 경로·git·렌더 등)가 있으면 lane_main — [독립] 태그보다 우선(안전).
    2) [독립] 태그, 또는 발견된 모든 경로가 side 경로면 lane_side.
    3) 그 외(경로 없음 포함)는 lane_main.
    """
    body = f"{name}\n{text or ''}"
    if MAIN_WORDS.search(body):
        return LANE_MAIN
    paths = _PATH_RE.findall(_norm(body))
    if any(m in p for p in paths for m in MAIN_PATHS):
        return LANE_MAIN
    if INDEPENDENT_TAG.search(body):
        return LANE_SIDE
    if paths and all(_is_side_path(p) for p in paths):
        return LANE_SIDE
    return LANE_MAIN


def task_timeout_sec(env: dict | None = None) -> float:
    e = os.environ if env is None else env
    try:
        v = float(e.get("WORKER_TASK_TIMEOUT_SEC", DEFAULT_TASK_TIMEOUT_SEC))
        return v if v > 0 else float(DEFAULT_TASK_TIMEOUT_SEC)
    except (TypeError, ValueError):
        return float(DEFAULT_TASK_TIMEOUT_SEC)


def run_with_timeout(fn: Callable[[], object], timeout: float, *, name: str = "",
                     record: Callable[[str, str], None] | None = None,
                     alert: Callable[[str], None] | None = None) -> tuple[str, object]:
    """fn 을 별도 스레드에서 돌리고 timeout 초과 시 ('timeout', None) 을 돌려 다음 건으로 넘어간다.

    스레드는 강제 종료하지 못하므로 자식 프로세스 트리 종료는 호출부(worker.run_bounded)가 맡는다.
    초과 시 record('timeout', name) 와 텔레그램 1줄 alert 를 호출한다(실패해도 무시).
    """
    import threading

    box: dict = {}

    def _run():
        try:
            box["v"] = fn()
        except BaseException as e:  # noqa: BLE001
            box["e"] = e

    th = threading.Thread(target=_run, daemon=True)
    th.start()
    th.join(timeout)
    if th.is_alive():
        if record:
            try:
                record("timeout", name)
            except Exception:  # noqa: BLE001
                pass
        if alert:
            try:
                alert(f"워커 태스크 타임아웃 {int(timeout)}초: {name}")
            except Exception:  # noqa: BLE001
                pass
        return "timeout", None
    if "e" in box:
        raise box["e"]
    return "ok", box.get("v")
