# due_public_tick — 유튜브 일부공개 → 1시간 뒤 공개 전환을 주기 실행 (2026-12-31)

## 배경
`scripts/approved_publish.py run --due --execute` 는 업로드 때 받은 같은 승인으로, `unlisted_done` 이고 `public_at` 이 지난 econ 영상을 공개 전환한다(`exec_econ_public`). 그런데 이 명령을 **주기적으로 부르는 곳이 없다**(피클 확인 2026-12-31: 스케줄러·데몬 없음). 그래서 오늘 영상은 주열님이 수동 전환했다.

## `tools/due_public_tick.py`
- `parse_output(text) -> dict`: 출력 줄 `"<id>: <stage> <note>"` 을 읽는다. `{"done": [id...], "failed": [id...], "waiting": [id...]}`. stage 가 `public_done` → done, `public_failed` → failed, `unlisted_done` → waiting. 그 외 줄은 무시.
- `run_tick(runner=None, log_path=None, notify=None, now=None) -> dict`:
  - `runner()` 는 `(returncode, stdout_text)` 를 반환한다. 기본 runner = `[sys.executable, ROOT/"scripts"/"approved_publish.py", "run", "--due", "--execute"]` 를 `cwd=ROOT`, `CREATE_NO_WINDOW`, timeout 300 초로 실행하고 stdout+stderr 를 합친 글자를 돌려준다(예외·시간초과는 `(-1, "")`). ROOT = 이 파일 기준 `parents[1]`.
  - 결과 dict = `{"rc", **parse_output 결과}`.
  - `log_path` 가 있으면 한 줄 JSON(`ts` 초 단위 ISO 문자열 포함, `now` 가 있으면 `now()` 사용, rc·done·failed·waiting 개수)을 append(폴더 자동 생성). 로그에는 출력 원문을 넣지 않는다.
  - `done` 또는 `failed` 가 비어 있지 않을 때만 `notify(text)` 를 호출한다. text 형식: 첫 줄 `🌐 자동 공개 전환: 완료 N · 실패 M`, 이어서 `✅ id` / `❌ id` 줄. `notify` 예외는 삼킨다. rc 가 -1(실행 실패)이면 `⚠️ 자동 공개 전환 실행 실패` 한 줄을 notify.
- `main()`: 기본 로그 경로 `ROOT/"logs"/"due_public.log"`, notify = `telegram_notify.send_text`(지연 import, `ROOT/"tools"` 를 sys.path 에 추가), 종료 코드 0.
