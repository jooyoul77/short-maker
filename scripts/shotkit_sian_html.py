#!/usr/bin/env python3
"""#392 shotkit 방식 HTML 시안 — 무료 모델 JSON 한 번 → 검증 → 원본 shotkit 렌더 1커맨드.

집 PC(리포 루트):

    studio\\.venv\\Scripts\\python.exe scripts/shotkit_sian_html.py ^
      --spec docs/specs/392_smoke_rabbit_living.json --channel living ^
      --out out/shotkit_sian/392_living/preview.html

  - 브랜드 락: `living`(오늘의 리빙픽) · `economy`(숫자로 읽는 세상) 고정, `--channel` 로 고른다.
  - 무료 체인 호출: `studio.gemini_text.generate()` 만 쓴다(클로드 $0).
  - 검증: `studio/shotkit_sian/vendor/tools/validate_shots.py` (스키마·enum·타이밍·참조·브랜드).
  - 렌더: `vendor/tools/shots-to-html.py` + `vendor/skills/storyboard-html-preview/templates/preview.html.tpl`.
  - `--json-in <json>`: LLM 없이 같은 JSON 으로 조립·검증·렌더만(재현·점검).
  - `--check <run-dir>`: 이미 만든 실행 폴더를 다시 검증·렌더.
  - 기본은 웹폰트 링크 없음 → 오프라인에서도 열리는 단일 HTML. `--web-fonts` 로 켠다.
  - 마지막 줄 `RESULT {...}` 1줄. 종료코드 0 성공 / 1 실패 / 2 인자 오류.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio.shotkit_sian.pipeline import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
