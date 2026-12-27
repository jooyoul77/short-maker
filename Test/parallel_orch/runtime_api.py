"""W1: GET/POST /runtime 핸들러 초안 (mini_bridge 미마운트, 즉시 마운트 가능한 순수 함수)."""
from __future__ import annotations

import json

from .runtime_config import ConfigError, RuntimeController


def get_runtime(ctrl: RuntimeController) -> tuple[int, dict]:
    return 200, ctrl.snapshot()


def post_runtime(ctrl: RuntimeController, body: bytes | str) -> tuple[int, dict]:
    try:
        patch = json.loads(body)
    except (ValueError, TypeError):
        return 400, {"error": "잘못된 JSON"}
    try:
        ctrl.write(patch)
    except ConfigError as e:
        return 400, {"error": str(e)}
    return 200, ctrl.snapshot()
