"""Blender 방법론 4종 정식 경로 (스키마 → 가드 → 심판 → nodekit).

신규 씬은 `from studio.blender_kit import schema, guard, judge, nodekit, log_event` 로 쓴다.
원본 실험본 `Test/blender_lab_v2/` 는 기존 씬 호환용으로 그대로 둔다.
"""
from . import schema, guard, judge, nodekit, extensions  # noqa: F401
from .events import log_event  # noqa: F401
