"""#260 호환 래퍼 — 본체는 video_motion_analyzer(#260b). 코드 중복 금지."""
from studio.tools.video_motion_analyzer import *  # noqa: F401,F403
from studio.tools.video_motion_analyzer import build_parser, main  # noqa: F401
if __name__ == "__main__":
    raise SystemExit(main())
