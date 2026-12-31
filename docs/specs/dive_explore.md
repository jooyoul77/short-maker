# dive_explore — 화면에서 눌러볼 수 있는 요소를 찾아 단계(step) 초안 만들기 (주열님 2026-12-31 "디버깅·컴퓨터 제어를 빨리 처리하는 도구")

## 목적
새 화면(클립 삭제, 블로그 발행 등)을 자동화할 때 요소 이름을 눈으로 찾느라 시간이 걸린다. 화면을 읽어 **조작 가능한 요소 목록**과 `dive_do` 단계 초안(JSON)을 바로 만든다. 읽기 전용.

## 재사용
`dive_see.page_elements`(문서 본문 요소만), `dive_see.PAGE_TYPES`, `bg_backend.uia_snapshot/check_stop_ui`(CLI 에서만 지연 import), `dive_do.validate_steps`(초안 검증).

## `Test/gui_agent_v1/dive_explore.py`
- `ACTION_TYPES = {"ButtonControl", "HyperlinkControl", "EditControl", "CheckBoxControl", "RadioButtonControl", "ComboBoxControl", "TabItemControl", "ListItemControl"}`
- `actionable(snap, query=None, limit=40) -> list[dict]`: `page_elements(snap)` 중 종류가 `ACTION_TYPES` 이고 이름이 비어 있지 않은 요소. 항목 `{"type": "Button"(Control 뺀 이름), "name": 공백 정리·60자 자름, "id": 원래 id}`. `query` 가 있으면 이름에 (대소문자 무시) 포함된 것만. `(type, name)` 중복 제거(처음 것 유지), 순서 유지, `limit` 개까지.
- `step_for(el, title) -> dict`: 종류가 Edit·ComboBox 면 `{"op": "bg_type", "title": title, "name": el["name"], "text": ""}`, 그 외는 `{"op": "bg_click", "title": title, "name": el["name"]}`. `id` 가 비어 있지 않으면 `"id": el["id"]` 도 넣는다.
- `draft_steps(snap, title, queries) -> dict`: `queries` 각각에 대해 `actionable(snap, query, limit=1)` 의 첫 요소로 `step_for`. 반환 `{"steps": [...], "missing": [찾지 못한 query...], "problems": validate_steps(steps) 결과}` (steps 가 비면 problems 는 빈 목록).
- CLI: `python dive_explore.py --title 조각 [--query 글자 ...] [--limit N]`. `--query` 가 없으면 `actionable` 목록을 JSON 으로, 있으면 `draft_steps` 결과를 JSON 한 줄로 print. 로그인·캡차면 SafetyStop 처리로 종료 코드 3.
