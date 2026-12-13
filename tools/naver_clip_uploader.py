"""[deprecated] 네이버 클립 업로더 얇은 래퍼 — 정식 진입점은 studio.uploaders.naver_clip_uploader.

기존 호출 형태(--video/--meta/--title/--description-file/--tags/--category/--product/--product-link/
--cover-index/--ai-use/--publish/--dry-run/--login-check/--dump/--timeout/--profile)를 그대로 정식 모듈에 넘긴다.
브라우저·셀렉터·리포트 로직은 갖지 않는다(정본 리포트: rendered/naver_clip_upload_report.json).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv: list[str] | None = None) -> int:
    print("deprecated: tools/ 경로 대신 python -m studio.uploaders.naver_clip_uploader 를 쓰세요", flush=True)
    try:
        from studio.uploaders import naver_clip_uploader as clip
    except ImportError as e:
        print(f"정식 모듈을 불러오지 못했습니다({e}). studio/.venv 의 python 으로 실행하세요.", file=sys.stderr)
        return 1
    return clip.main(argv)


if __name__ == "__main__":
    sys.exit(main())
