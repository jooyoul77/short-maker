# DIVE_ASSETS_ROOT — 다이브 자산 폴더 지정 (주열님 허가 2026-12-31, MCP 등록용)

## 문제
Test 트리에는 읽기 환경(`gui_engines/ufo2`, `gui_engines/cua`)과 `deskdive/lite_agent` 가 없어서, MCP 서버를 Test 코드로 띄우면 눈·손이 `ufo2 venv missing` 으로 실패한다. 자산은 운영 쪽 `Test/` 폴더에 있다.

## 규칙
- 환경변수 `DIVE_ASSETS_ROOT` 가 설정돼 있으면 그 폴더를 **자산 루트**로 쓴다(없으면 기존 동작 = 이 파일 위치 기준 `parents[1]`).
- `bg_backend.py`: `GUI = (자산 루트) / "gui_engines"`.
- `action_backend.py`: sys.path 에 넣는 lite_agent 경로 = `(자산 루트) / "deskdive" / "lite_agent"`.
- 자산 루트 계산 함수는 `action_backend.assets_root() -> Path` 하나로 두고 `bg_backend` 가 재사용한다(`ab.assets_root()`).
- 그 외 동작은 바꾸지 않는다.
