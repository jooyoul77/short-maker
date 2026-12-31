# dive_do — 다이브의 "손": 단계 목록을 검증하고 안전하게 실행 (주열님 2026-12-31 "세밀하게 컨트롤")

## 목적
화면(브라우저·앱)을 **한 단계씩 확인하면서** 조작한다. 이미 있는 `BgBackend`(`bg_read`·`bg_expect`·`bg_click`·`bg_type`, 포커스 안 뺏는 Cua + UIA)를 그대로 쓰고,
그 위에 "실행 전 검증 · 대기 · 단계별 확인 · 재시도 · 안전 정지 · 추적 기록"만 얹는다. 발행·공개·삭제는 호출자가 사용자 1탭을 받은 뒤 `user_ok: true` 를 줄 때만 허용한다.

## 재사용(새로 만들지 않는다)
- 실행기: `bg_backend.BgBackend().execute(act)` (테스트에서는 같은 인터페이스의 가짜 객체를 주입)
- 예외: `action_backend.StepFailed`(단계 실패), `action_backend.SafetyStop`(즉시 정지)

## 단계(step) 형식 — `Test/gui_agent_v1/dive_do.py`
`{"op": ..., "title": 창 제목 조각, ...}`
- `ALLOWED_OPS = {"bg_read", "bg_expect", "bg_click", "bg_type", "wait_for"}`
- `bg_click`: `name` 또는 `id` 필요. `bg_type`: `name`/`id` 와 `text` 필요. `bg_expect`·`wait_for`: `any`(문자열 목록) 필요.
- 선택 키: `verify: {"any": [...]}`(실행 뒤 `bg_expect` 로 확인), `retries`(기본 1, 실패 시 추가 시도 횟수), `timeout`(wait_for 기본 10초), `interval`(wait_for 기본 1.0초), `user_ok`(기본 False), `note`.

## 순수 함수
- `CONFIRM_WORDS = ("삭제", "발행", "공개", "게시", "승인", "결제", "delete", "publish", "remove")`
- `validate_steps(steps) -> list[str]`: 문제 목록(빈 목록이면 통과). 검사 = 단계 수 30 이하 / op 허용 목록 / title 필수 / op 별 필수 키 / `bg_click` 의 `name`·`id` 또는 `bg_type` 의 `name`·`id`·`text` 중 CONFIRM_WORDS 가 (대소문자 무시) 하나라도 들어 있는데 `user_ok` 가 True 가 아니면 "사용자 확인 필요" 문제.
- `run_steps(steps, backend, *, sleep=time.sleep, clock=time.monotonic) -> dict`
  - 먼저 `validate_steps`; 문제가 있으면 아무것도 실행하지 않고 `{"ok": False, "problems": [...], "trace": []}`.
  - 단계마다: `wait_for` 는 `interval` 마다 `backend.execute({"op": "bg_expect", "title":..., "any":...})` 를 `timeout` 까지 반복(성공하면 통과, 끝까지 실패하면 단계 실패). 그 외 op 는 `note`·`verify`·`retries`·`user_ok`·`timeout`·`interval` 키를 뺀 단계 그대로 `backend.execute`. 단계가 StepFailed 이면 `retries` 번까지 `sleep(1.0)` 후 다시 시도.
  - `verify` 가 있으면 성공한 단계 뒤에 `backend.execute({"op": "bg_expect", "title":..., "any": verify["any"]})`; 실패하면 그 단계 실패(재시도 대상).
  - `SafetyStop` 이면 즉시 중단: `{"ok": False, "stopped": "safety", "reason": str(e), "trace": [...]}`.
  - 단계가 끝내 실패하면 중단하고 `{"ok": False, "failed_at": 단계번호(1부터), "trace": [...]}`.
  - 모두 성공이면 `{"ok": True, "trace": [...]}`. trace 항목 = `{"i": 번호, "op": op, "ok": bool, "tries": 시도횟수}` (실패면 `"error": 메시지` 추가).

## CLI
`python Test/gui_agent_v1/dive_do.py --steps 파일.json [--dry-run]` — `--dry-run` 이면 검증 결과만 JSON 으로 print(실행 없음). 아니면 `BgBackend()` 를 만들어 `run_steps` 실행 후 JSON 한 줄 print, 실패 시 종료 코드 2, 안전 정지 3.

## 개선 1 — 터미널 (주열님 2026-12-31 "터미널을 켜서 타이핑도", "내가 제어하기 힘들 때가 있어서")
- 직통 실행 op `term_run`: `{"op":"term_run","cmd":문자열,"cwd":선택,"timeout":선택(기본 60),"expect_any":[글자...] 선택,"retries","user_ok","note"}`. 창(title)은 필요 없다. 실행기는 `terminal_tool.run_cmd(cmd, cwd=None, timeout_s=60)` (결과 dict: stdout, stderr, exit_code, timed_out, blocked). `ALLOWED_OPS` 에 추가.
- `run_steps(steps, backend, *, sleep, clock, runner=None)`: `runner` 가 None 이면 `terminal_tool.run_cmd` 를 **지연 import**. `term_run` 은 backend 가 아니라 runner 로 실행한다.
- 성공 조건: `exit_code == 0` 이고 `timed_out` 이 거짓이고, `expect_any` 가 있으면 `stdout+stderr` 에 (대소문자 무시) 하나라도 들어 있음. 아니면 단계 실패(retries 적용, 실패 메시지에 exit_code 포함). trace 항목에 `exit_code` 와 `out`(stdout 앞 200자) 추가.
- `validate_steps`: `term_run` 은 `cmd`(비어 있지 않은 문자열) 필수, title 불필요. `terminal_tool.is_blocked(cmd)` 가 사유를 주면 `차단: 사유` 문제(user_ok 로도 풀 수 없음). `bg_type` 의 `text` 도 같은 차단 검사. `term_run` 의 cmd 에 `CMD_CONFIRM_WORDS = ("git push", "taskkill", "rm ", "del ", "rmdir", "shutdown")` 또는 기존 CONFIRM_WORDS 가 있으면 `user_ok` 필요.
- 터미널 창에 눈으로 보이게 타이핑하는 경우는 기존 `bg_type`(창 title + name) + `bg_expect` 로 하며, 위 차단 검사가 똑같이 적용된다.

## 개선 2 — 알림 연결
- `report_and_notify(result, name, notifier=None) -> str`: `dive_notify.format_report(name, result)` 로 요약을 만들고 `notifier`(기본 `dive_notify.notify`)에 넘긴 뒤 요약 문자열을 반환한다. 알림 예외는 삼킨다. `dive_notify` 는 함수 안에서 지연 import.
- CLI 에 `--notify` 옵션: 실행(dry-run 제외) 결과를 `report_and_notify(result, 스텝 파일 이름(확장자 제외))` 로 알린다.
