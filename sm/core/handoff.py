"""실패 인계(handoff_context.json) — MODEL_CODING_GUIDELINES.md 규약.

모델이 실패(타임아웃·빈 응답·구문 오류·pytest 실패)하면 부분 diff·실패 테스트·에러 요약·금지 접근을
묶어 다음 모델에 넘기고, 다음 모델은 처음부터가 아니라 이어서 고친다.
"""
from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Callable, Sequence

from .atomic import read_json, write_json

# 무료/로컬 우선 라우트(STANDARDS §0). 클로드는 마지막 최소 패치용.
CODING_ROUTE = ("gemini", "groq", "openrouter", "nvidia", "ollama", "claude")
MAX_TRACE = 1500


def build_handoff(task: str, failed_model: str, reason: str, partial_diff: str = "",
                  failed_tests: Sequence[str] = (), trace: str = "",
                  forbidden: Sequence[str] = (), prior: dict | None = None) -> dict:
    h = {
        "task": task,
        "failed_model": failed_model,
        "reason": reason,
        "partial_diff": partial_diff,
        "failed_tests": list(failed_tests),
        "trace_summary": trace[-MAX_TRACE:],
        "forbidden_approaches": list(forbidden),
        "history": (prior or {}).get("history", []) + [failed_model],
        "at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    return h


def save(path: Path, handoff: dict) -> None:
    write_json(path, handoff)


def load(path: Path) -> dict | None:
    return read_json(path)


def next_model(history: Sequence[str], route: Sequence[str] = CODING_ROUTE) -> str | None:
    return next((m for m in route if m not in history), None)


def run_route(task: str, runners: dict[str, Callable[[dict | None], tuple[bool, dict]]],
              handoff_path: Path, route: Sequence[str] = CODING_ROUTE) -> tuple[str | None, dict | None]:
    """runner(handoff) -> (ok, info{reason,partial_diff,failed_tests,trace,forbidden}).

    실패 즉시 대기 없이 다음 모델로 전환하며 handoff_context.json 을 갱신한다. 성공 시 (모델, None).
    """
    h = load(handoff_path)
    for m in route:
        if m not in runners or (h and m in h["history"]):
            continue
        ok, info = runners[m](h)
        if ok:
            return m, None
        h = build_handoff(task, m, info.get("reason", "fail"), info.get("partial_diff", ""),
                          info.get("failed_tests", ()), info.get("trace", ""),
                          info.get("forbidden", ()), h)
        save(handoff_path, h)
    return None, h
