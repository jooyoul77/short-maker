# dive_yt — 유튜브 영상 공개 상태 확인 (창 이동 없이, 로그인 없이) (주열님 2026-12-31 "이 정도는 다이브로")

## 목적
영상 주소나 ID 로 현재 상태(공개/일부공개/볼 수 없음)를 읽는다. 크롬 탭을 옮기지 않고 포커스도 뺏지 않는다. 오늘 12/27 영상 상태 확인에 쓴 방식을 정식 도구로 만든다. 읽기 전용.

## `Test/gui_agent_v1/dive_yt.py`
- `video_id(url_or_id: str) -> str | None`: 11자 ID(`[A-Za-z0-9_-]{11}`) 하나만 입력되면 그대로. `youtube.com/shorts/<ID>`, `youtube.com/watch?v=<ID>`, `youtu.be/<ID>` 에서 ID 추출. 아니면 None.
- `parse_status(html: str) -> dict`: `{"state": "public"|"unlisted"|"unavailable"|"unknown", "title": str|None}`.
  - `"playabilityStatus":{"status":"X"` 의 X 가 `OK` 가 아니면 `unavailable`(비공개·삭제·연령제한 등을 구분하지 않는다).
  - `OK` 이고 `"isUnlisted":true` → `unlisted`, `"isUnlisted":false` → `public`.
  - 위 표시가 하나도 없으면 `unknown`. title = `<title>…</title>` 내용(없으면 None, 끝의 ` - YouTube` 는 제거, 공백 정리).
- `check(url_or_id: str, fetch=None) -> dict`: ID 를 못 얻으면 `{"ok": False, "error": "bad_id"}`. `fetch(url) -> str`(기본: urllib, User-Agent `Mozilla/5.0`, Accept-Language `ko`, timeout 20초)로 `https://www.youtube.com/shorts/<ID>` 를 읽어 `{"ok": True, "id": ID, "state": ..., "title": ...}`. fetch 예외는 `{"ok": False, "error": "fetch_failed", "detail": str(e)[:200]}`. state 가 `unknown` 이면 `ok` 는 False 로 하고 `error` 에 `"unknown_state"`.
- CLI: `python dive_yt.py <url_or_id> [...]` 여러 개 가능, 결과 JSON 한 줄씩 print, 하나라도 ok False 면 종료 코드 2.

## MCP 도구 추가 (`dive_mcp.build_tools`)
- `yt_status`(`urls`: 문자열 배열 필수): 각 항목에 `dive_yt.check` → `{"ok": 모두 ok, "results": [...]}`. `urls` 없으면 `{"ok": False, "error": "missing: urls"}`.
- `explore`(`title` 필수, `query` 문자열 배열 선택, `limit` 기본 40): `bg_backend.uia_snapshot` + `check_stop_ui` 후 `query` 가 있으면 `dive_explore.draft_steps(snap, title, query)`(+`"ok": True`), 없으면 `{"ok": True, "elements": dive_explore.actionable(snap, limit=limit)}`.
- 두 도구도 기존처럼 `SafetyStop` 을 `{"ok": False, "safety_stop": ...}` 로 바꾸는 래퍼(`_wrap_tool`)를 쓴다.
