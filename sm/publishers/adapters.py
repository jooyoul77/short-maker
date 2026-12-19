"""유튜브·리틀리 발행 어댑터(프로덕션 uploader 위임). 테스트계에서는 guard 가 항상 차단한다."""
from __future__ import annotations

from pathlib import Path

from . import guard

CHANNELS = {"youtube": "youtube_uploader.py", "littly": "studio.uploaders(리틀리 경로)"}


def publish(channel: str, video: Path, *, confirmed: bool = False) -> dict:
    """외부 공개 발행은 1탭 컨펌(confirmed) + SM_ENV=prod 둘 다 필요."""
    if channel not in CHANNELS:
        raise ValueError(f"알 수 없는 채널: {channel}")
    if not confirmed:
        raise PermissionError("외부 발행은 1탭 컨펌 필요(confirmed=False)")
    guard.publish(channel, video)  # 테스트계면 PermissionError
    return {"channel": channel, "uploader": CHANNELS[channel], "video": str(video)}
