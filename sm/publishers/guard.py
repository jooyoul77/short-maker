"""발행기 가드: 테스트계(SM_ENV != prod)에서는 외부 발행을 항상 차단한다."""
from __future__ import annotations

import os


def publish_allowed() -> bool:
    return os.environ.get("SM_ENV") == "prod"


def publish(*_a, **_k):
    if not publish_allowed():
        raise PermissionError("테스트계: 외부 발행 차단(SM_ENV=prod 아님)")
    raise NotImplementedError("프로덕션 발행은 기존 uploader 경로 사용")
