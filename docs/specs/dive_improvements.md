# 다이브(gui_agent_v1) 개선 설계 — A~D

배경(2026-12-29 실사용 중 겪은 문제): 사용자 PC 사용 중 충돌, 백그라운드 클릭 실패 시 말없이 물리 클릭으로 폴백, 키 매핑 부족, 스크롤 없음, chrome:// 열기 실패, 창 제목 매칭 실패.
원칙: 기존 안전선(`safety_check`·FORBIDDEN·STOP_UI·캡차/로그인 중단)은 그대로 보존한다. 순수 로직은 신규 `Test/gui_agent_v1/dive_ext.py` 에 두고(테스트 가능), `action_backend.py`·`bg_backend.py` 는 얇게 연결만 한다.

## A. 사용자 활동 감지
- `class UserBusy(RuntimeError)`.
- `user_active(last_input_ms, baseline_ms, now_ms, min_idle_ms) -> bool`: 사용자가 방금 입력 중이면 True. 우리 자신의 입력도 `GetLastInputInfo` 를 갱신하므로 `baseline_ms`(우리가 마지막으로 입력을 보낸 직후의 last_input 값, 없으면 None)와 비교한다.
  - baseline 이 None: `now - last < min_idle` 이면 True.
  - baseline 이 있음: `last > baseline`(우리 입력 이후 새 입력이 생김) **그리고** `now - last < min_idle` 이면 True. `last <= baseline` 이면 항상 False.
- `ensure_user_idle(get_last_input_ms, get_now_ms, sleep, baseline_ms=None, min_idle_s=3.0, timeout_s=60.0) -> float`: 사용자가 비활동일 때까지 `sleep(0.5)` 로 기다린다. 대기한 총 초를 반환. `timeout_s` 가 지나도 활동 중이면 `UserBusy`.
- `win_last_input_ms()`: 윈도우 `GetLastInputInfo` 로 마지막 입력 tick(ms) 반환, `win_now_ms()` 는 `GetTickCount`. (윈도우 전용, 테스트 대상 아님)
- 연결: `LiteSendInputBackend.execute` 가 **물리 입력 op**(`hotkey, press, paste, type, click, scroll, open_url` — `focus` 포함 안 함)를 실행하기 전 `ensure_user_idle` 호출(환경변수 `GUI_AGENT_IDLE_GUARD=0` 이면 건너뜀), 실행 후 `baseline` 을 현재 last_input 으로 갱신. `UserBusy` 는 `StepFailed` 로 감싸 올린다(`"user busy"` 포함).

## B. 폴백 정책
- `fallback_allowed(action: dict, env: dict) -> bool`: `action.get("allow_physical") is True` 또는 `env.get("GUI_AGENT_BG_PHYSICAL_FALLBACK") == "1"` 일 때만 True.
- `BgBackend._bg_click`: Cua 가 `BgUnavailable` 이면 `fallback_allowed(s, os.environ)` 가 True 일 때만 기존처럼 lite SendInput 폴백. 아니면 `StepFailed("cua click failed; physical fallback disabled (allow_physical=true 로 허용)")` 를 올리고 lite 를 호출하지 않는다. 결과 dict 의 `via` 규칙·`fallbacks` 카운트는 폴백 시 기존대로.

## C. 조작 보강
- `VK_EXTRA: dict[str,int]`: backspace 0x08, tab 0x09, enter 0x0D, esc 0x1B, space 0x20, pgup 0x21, pgdn 0x22, end 0x23, home 0x24, left 0x25, up 0x26, right 0x27, down 0x28, delete 0x2E, 숫자 '0'~'9' = 0x30~0x39, 문자 'a'~'z' = 0x41~0x5A, f1~f12 = 0x70~0x7B, ctrl 0x11, shift 0x10, alt 0x12. `LiteSendInputBackend.__init__` 에서 `agent.VK.update(VK_EXTRA)` 로 반영.
- `wheel_delta(clicks: int) -> int`: 휠 클릭 수 × 120(양수=위, 음수=아래). int 가 아니면(bool 포함) `TypeError`, 0 이면 `ValueError`.
- 신규 op `scroll`(`OPS` 에 추가): `{"op":"scroll","x":..,"y":..,"clicks":-5}` → 좌표로 커서 이동 후 `mouse_event(MOUSEEVENTF_WHEEL=0x0800, 0,0, wheel_delta(clicks), 0)`. 물리 입력이므로 A 의 가드 대상.

## D. 크롬 도우미
- `chrome_open_steps(url: str, new_window: bool = False) -> list[dict]`: `[{"op":"hotkey","keys":["ctrl","n" if new_window else "t"]}, {"op":"sleep","sec":1}, {"op":"type","text":url}, {"op":"press","key":"enter"}]`. url 이 비어 있으면 `ValueError`. (chrome://·chrome-extension:// 은 커맨드라인으로 열면 빈 탭이 되므로 키 입력 방식으로 연다.)
- `extension_reload_steps(ext_id: str) -> list[dict]`: ext_id 가 `[a-p]{32}` 가 아니면 `ValueError`. 그렇지 않으면 `chrome_open_steps(f"chrome-extension://{ext_id}/popup.html?run=reload")`(확장 popup 이 `?run=reload` 를 지원할 때 쓴다).
- `title_matches(title: str, query: str) -> bool`: `query` 는 `|` 로 구분된 대안들. 대소문자 무시 부분 일치, 대안 중 하나라도 맞으면 True. 빈 query·빈 대안은 무시(전부 비면 False).
- 연결: `BgBackend._win` 이 `title_matches(w.get("title") or "", s["title"])` 로 창을 고른다(기존 단일 문자열 동작과 호환).

## 테스트
`Test/gui_agent_v1/tests/test_dive_ext.py` (계약, 수정 금지). 실행: `D:\shorts-maker\studio\.venv\Scripts\python.exe -m pytest Test/gui_agent_v1/tests -q`.
