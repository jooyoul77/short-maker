# dive_see — 다이브의 "눈": 클로가 화면 상태를 글자로 확인 (주열님 2026-12-31)

## 목적
유튜브 Studio·네이버 클립 크리에이터·블로그 임시저장함 같은 화면의 **현재 상태를 클로가 직접 확인**한다(공개 여부, 목록에 [TEST] 잔여 여부 등).
조작은 하지 않는다(읽기 전용). 주열님 PC 포커스를 뺏지 않는다(UIA 읽기 + 창 캡처만).

## 재사용(새로 만들지 않는다)
- `bg_backend.uia_snapshot(title)` → `{"found": bool, "title": str, "elements": [{"type","name","id","rect"}]}`
- `bg_backend.check_stop_ui(snap)` (로그인·캡차·2단계 화면이면 `action_backend.SafetyStop`)
- `perception.capture(window_title)` → `(png_path, meta)`
- 텔레그램 발송: `scripts/send_preview_tg.py "캡션" 파일` 를 subprocess 로 호출(옵션 `--send` 일 때만)

## 순수 함수(테스트 대상) — `Test/gui_agent_v1/dive_see.py`
- `mask(text) -> str`: 이메일 주소와 11자리 이상 숫자열을 `***` 로 가린다. 한글·짧은 숫자(예: 2026, 1.16)는 그대로.
- `visible_lines(snap, limit=60) -> list[str]`: 이름이 있는 요소만 `"종류: 이름"` 한 줄(종류는 `Control` 접미사 제거). 같은 줄은 한 번만(순서 유지), 이름 앞뒤 공백 제거, 80자로 자름, 모든 줄에 `mask` 적용, 최대 limit 줄.
- `has_text(snap, needle) -> bool`: 요소 이름 중 하나에 needle 이 (대소문자 무시) 들어 있으면 True.
- `report(snap, needle=None, limit=60) -> dict`: `{"found": bool, "title": str, "lines": [...], "needle": needle, "has_needle": bool|None}`. found 가 False 면 lines 는 빈 목록, has_needle 은 False(needle 이 있을 때) 또는 None.

## CLI `python Test/gui_agent_v1/dive_see.py --title "조각" [--needle 글자] [--shot] [--send] [--limit N]`
- `uia_snapshot` → `check_stop_ui` → `report` 를 JSON 한 줄로 print.
- `--shot` 이면 `perception.capture` 로 PNG 저장 후 경로를 결과 JSON 의 `shot` 에 넣는다.
- `--send` 이면 `--shot` 을 암묵 포함하고, 요약 3줄을 캡션으로 텔레그램에 보낸다.
- SafetyStop 이면 JSON `{"safety_stop": 이유}` 를 print 하고 종료 코드 3.
