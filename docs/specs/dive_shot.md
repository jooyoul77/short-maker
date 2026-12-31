# dive_shot — 창 단위 화면 사진 (주열님 2026-12-31 "원격처럼, 2번")

## 목적
지정한 **창 하나만** 사진으로 저장한다(다른 창이 가려도, 포커스를 뺏지 않고). 글자로 안 읽히는 앱(텔레그램 말풍선 등)을 제가 눈으로 볼 때 쓴다. 전체 화면 캡처는 다른 개인 화면이 같이 찍히므로 쓰지 않는다.

## 재사용
- `bg_backend.CuaClient` : `ensure_daemon()`, `call("list_windows", {})`, `call("get_window_state", {"pid","window_id","include_screenshot":True,"max_elements":1})` → 결과 dict 에 `screenshot_png_b64`(base64 PNG), `screenshot_width`, `screenshot_height`.
- `bg_backend.title_matches(title, fragment)` (dive_ext) 로 창 제목 고른다. 제목이 정확히 같은 창을 먼저 고른다(`BgBackend._win` 과 같은 규칙).

## `Test/gui_agent_v1/dive_shot.py`
- `pick_window(wins, title) -> dict | None`: `wins` 는 창 dict 목록(`title`, `pid`, `window_id`). 제목 일치(`title_matches`) 후보 중 정확히 같은(대소문자·앞뒤 공백 무시) 것 우선, 없으면 첫 후보, 없으면 None.
- `shot_window(title, out_dir, client=None, now=time.time) -> dict`:
  - `client` 가 None 이면 `bg_backend.CuaClient()` 를 지연 import 해 만들고 `ensure_daemon()`.
  - `list_windows` 결과는 `{"windows": [...]}` 이거나 리스트다. `pick_window` 로 고른다. 없으면 `{"ok": False, "error": "window_not_found", "title": title}`.
  - `get_window_state(... include_screenshot=True, max_elements=1)`; `screenshot_png_b64` 가 없거나 비면 `{"ok": False, "error": "no_screenshot"}`.
  - base64 를 풀어 `out_dir/shot_<정수 now()>.png` 로 저장(폴더 없으면 만든다). 반환 `{"ok": True, "path": 문자열, "width": int, "height": int, "title": 창 제목}`.
  - Cua 호출 예외는 `{"ok": False, "error": "cua_error", "detail": str(e)[:200]}`.
- 기본 저장 폴더 `DEFAULT_DIR = Path(__file__).resolve().parent / "logs" / "shots"`.

## CLI
`python Test/gui_agent_v1/dive_shot.py --title 조각 [--out 폴더]` → 결과 JSON 한 줄 print, 실패 종료 코드 2.
