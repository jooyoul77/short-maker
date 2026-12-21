"""UserPromptSubmit 훅: 마지막 활동이 60분 넘은 세션의 재사용(이어 쓰기)을 막는다 (Test 전용, 아직 settings 에 연결 안 함).

입력(stdin JSON): transcript_path, session_id. transcript 파일의 마지막 수정 시각이 MAX_IDLE_MIN 분보다 오래됐으면
exit 2 + 안내(새 세션 권장). 같은 세션에서 한 번 막은 뒤 다시 보내면(표식 파일) 통과시켜 사용자를 가두지 않는다.
설정: env SESSION_MAX_IDLE_MIN(기본 60), SESSION_GUARD_OFF=1 이면 항상 통과.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_MAX_IDLE_MIN = 60


def decide(data: dict, now: float | None = None, marker_dir: Path | None = None) -> tuple[int, str]:
    if os.environ.get("SESSION_GUARD_OFF") == "1":
        return 0, ""
    tp = data.get("transcript_path")
    if not tp:
        return 0, ""
    try:
        idle_min = ((now if now is not None else time.time()) - Path(tp).stat().st_mtime) / 60
    except OSError:
        return 0, ""
    try:
        limit = float(os.environ.get("SESSION_MAX_IDLE_MIN") or DEFAULT_MAX_IDLE_MIN)
    except ValueError:
        limit = DEFAULT_MAX_IDLE_MIN
    if idle_min <= limit:
        return 0, ""
    marker = (marker_dir or Path(tempfile.gettempdir())) / f"session_age_{data.get('session_id', 'nosession')}.blocked"
    if marker.exists():                      # 이미 한 번 경고했다 → 사용자가 계속하겠다는 뜻
        return 0, ""
    try:
        marker.write_text(str(int(time.time())))
    except OSError:
        pass
    return 2, (f"이 세션은 {idle_min:.0f}분째 쉬었습니다(캐시 만료 → 전체 컨텍스트 재과금). "
               f"새 세션(/clear 또는 새 `claude`)으로 시작하세요. 그래도 이어가려면 같은 메시지를 다시 보내면 통과합니다.")


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = {}
    code, msg = decide(data)
    if msg:
        print(msg, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
