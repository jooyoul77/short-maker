# dive_check — 다이브 "확인 스킬": 화면 상태를 이름 붙인 검사로 확인 (주열님 2026-12-31)

## 목적
"유튜브 Studio 목록에 [TEST] 영상이 남았나?", "영상이 공개 상태인가?" 같은 확인을 **명령 한 줄**로 하고 합격/불합격과 근거를 돌려준다. 읽기 전용(눈만), 포커스를 뺏지 않는다.

## 재사용
- `dive_see.report`, `dive_see.has_text`, `dive_see.page_elements` (페이지 본문 요소만)
- `bg_backend.uia_snapshot(title)`, `bg_backend.check_stop_ui(snap)` (로그인·캡차 화면이면 `action_backend.SafetyStop`)

## 검사 정의 파일 — `Test/gui_agent_v1/checks/<이름>.json`
`{"name": 이름, "title": 창 제목 조각, "must_have": [글자...], "must_not_have": [글자...], "note": 설명}`
- 본문(페이지) 요소만 본다(`page_elements` 후 `PAGE_TYPES`).

## 순수 함수 — `Test/gui_agent_v1/dive_check.py`
- `load_checks(folder) -> dict[str, dict]`: 폴더의 `*.json` 을 `name` 키로 읽는다(깨진 파일은 건너뜀).
- `evaluate(snap, check) -> dict`: `{"name", "ok", "found", "missing": [must_have 중 없는 것], "present": [must_not_have 중 있는 것]}`. 창을 못 찾으면(`snap["found"]` False) `ok` False, `found` False, `missing` 은 must_have 전체, `present` 는 빈 목록. 글자 비교는 대소문자 무시, 본문 요소의 이름에서 찾는다. `ok` = found 이고 missing·present 가 모두 비었을 때.
- `run_check(name, checks, snapshot_fn, title=None) -> dict`: `checks[name]` 이 없으면 `{"ok": False, "error": "unknown_check", "name": name}`. 있으면 `snapshot_fn(title or check["title"])` 로 snap 을 받아 `evaluate`. `SafetyStop` 이면 `{"ok": False, "name": name, "safety_stop": str(e)}`.

## 기본 제공 검사(JSON 파일)
- `studio_no_test`: title `Studio`, must_not_have `["[TEST]"]` — 영상 목록에 테스트 잔여 없음
- `studio_has_public`: title `Studio`, must_have `["공개"]`
- `clip_no_test`: title `클립`, must_not_have `["[TEST]"]`
- `blog_no_test`: title `블로그`, must_not_have `["[TEST]"]`

## CLI
`python Test/gui_agent_v1/dive_check.py --check 이름 [--title 조각] [--list]` — `--list` 는 검사 이름들을 출력. 아니면 결과 JSON 한 줄 print, 불합격 종료 코드 2, 안전 정지 3.
