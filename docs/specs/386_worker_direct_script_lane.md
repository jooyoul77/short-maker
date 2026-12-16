# #386 worker.py 직행 스크립트 레인 (Direct Script Lane) 설계서

작성: 클로드(설계·테스트 계약만). 구현은 `studio/fallback_coder.py`(무료 5단 체인)가 20~25줄 청크로 생성한다.

## 1. 목적·범위
- `claude_task_*.txt` 의 **첫 유의미한 줄**이 `DIRECT_SCRIPT:` 이면 `claude -p` 없이 허용 목록(`ALLOWED_SCRIPTS`) 스크립트만 `studio/.venv` 파이썬으로 직접 실행한다. claude 비용 0원.
- 기존 claude 레인과 `studio/direct_run.py`(`direct_run_*.json`)는 무변경. 종류는 여전히 "task"이고 레인만 `direct_script` 로 갈린다.
- 완료 후 `queue/done` 이동·`<이름>.result.json` 리포트·커밋/푸시는 기존 `store.complete` 경로를 그대로 쓴다.

## 2. 주문 형식
```
DIRECT_SCRIPT: scripts/rv_sian_html.py
DIRECT_ARGS: ["--out", "out/x.html"]
DIRECT_TIMEOUT: 900
DIRECT_NAME: rv_sian
(빈 줄)
본문(무시)
```
- 앞의 빈 줄·`#` 주석·BOM 은 건너뛴다. 첫 유의미한 줄이 `DIRECT_SCRIPT` 여야 한다. 헤더는 빈 줄 또는 지시어가 아닌 줄에서 끝난다.
- 헤더 안 `DIRECT_` 미등록 키는 ValueError, 중복도 ValueError.
- `DIRECT_TIMEOUT` 30~7200(기본 1800), `DIRECT_NAME` 은 `^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$`.

## 3. 허용 목록 (6개)
| 스크립트 | 모드 | 플래그 | 위치 인자 |
|---|---|---|---|
| scripts/rv_sian_html.py | file | --workdir path, --out path, --url url, --index bool, --scan path | 0 |
| scripts/wan22_5b_i2v.py | file | --image path, --out path, --prompt text, --seconds float, --fps/--steps/--seed/--width/--height int, --dry-run bool | 0 |
| studio/ref_batch.py | module studio.ref_batch | --limit int, --dry-run bool, --min-views int, --urls urls, --days int, --db/--db-dir/--radar-db/--out/--drive-dir path, --no-drive bool, --summary-top int, --min-duration/--max-duration float | 0 |
| studio/pipeline/focus_short.py | module studio.pipeline.focus_short | --out path, --no-upload/--reuse/--clip bool | 1 (path) |
| studio/radar_batch.py | module studio.radar_batch | --keywords/--channels/--only text, --list/--no-channels/--refresh/--dry-run/--force/--selftest bool, --max-keywords/--max-units/--transcripts int | 0 |
| scripts/collect_raw_and_brief.py | file | --date date, --queue path, --dry-run/--no-llm/--no-gemini/--gemini-probe bool, --model/--gemini-model text, --ollama-url url | 0 |

`scripts/wan22_5b_i2v.py` 는 HEAD 에 파일이 없다 → 실행 시 subprocess 0회로 ok:false.

## 4. 인자 타입 검증
int `^\d{1,7}$` · float `^\d{1,5}(\.\d{1,3})?$` · date `YYYY-MM-DD` 유효 날짜 · bool 값 없음(`--flag=값` 금지) · path 1~400자·제어문자 금지·`..` 금지·절대경로는 `allowed_path_roots()` 안, 상대경로는 ROOT 안 · url http/https+netloc, 1~300자, 공백 금지 · urls 토큰 1~10개(11자 영상 ID 또는 url), 1~500자 · text 1~200자. `--` 거부, 짧은 옵션(`-c`) 거부, `--flag=값` 은 `[--flag, 값]` 로 정규화. 인자는 최대 32개, 각 1~400자 문자열.

## 5. `studio/direct_lane.py` 함수 계약
상수: ROOT, SCHEMA="direct_lane_v1", MAX_TEXT_BYTES=65536, MAX_ARGS=32, MAX_ARG_LEN=400, TIMEOUT_DEFAULT=1800, TIMEOUT_MIN/MAX=30/7200, DIRECTIVE_KEYS, NAME_RE, VENV_PY, VENV_PY_POSIX, NOWIN.
함수: `allowed_path_roots()` · `is_direct_order(text)` · `validate_args(script, args)` · `parse_order(text)` · `venv_python()` · `build_argv(order, *, python=None)` · `fixed_env()` · `run_order(order, *, timeout=None, python=None)` · `result_line(result)` · `format_report(name, order, res, outputs=None)`.
`allowed_path_roots`: ROOT, ROOT.parent/"cache", (Windows) `G:/내 드라이브/shorts-queue`·`G:/My Drive/shorts-queue`, env `SHORTS_DIRECT_LANE_ROOTS`.
`run_order`: `subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=…, shell=False, env=fixed_env(), creationflags=NOWIN)`. TimeoutExpired → rc 124 "시간 초과(N초)", OSError → rc None "실행 실패: …". 파일 모드에서 파일이 없으면 실행 없이 "스크립트 파일이 없습니다: <script>".

## 6. worker.py 통합 4지점
1. import: `from studio import direct_lane, gitlock`
2. `lane_of` 첫 줄: `if data and direct_lane.is_direct_order(data): return "direct_script"` (data=None 이면 기존 동일). `lane_lock` 무수정(HEAVY_LOCK).
3. `process_task` 초입(`result.update(executed=False…)` 직후, `claude_logged_in` 앞): 파일 읽어 직행 주문이면 `process_direct_lane`.
4. 신규 `process_direct_lane(q, f, fh, result=None) -> bool`: 파일을 `done/{stamp}_{name}` 로 이동 → parse_order → run_order → `done/{stamp}_{stem}_result.log` 에 format_report. 검증 실패도 executed=True 로 실패 처리(무한 재시도 방지) + `failed/{name}_error.log`. claude 관련 코드 금지.

## 7. runner.py 통합 3지점
1. `execute`: lane == "direct_script" 면 `w.process_direct_lane`.
2. 성공 payload 에 `claude_cost`·`result`·`ok`·`script` 복사.
3. `step`: `heavy_lane = lane in ("heavy","direct_script")` 로 직렬화, task 게이트(`bridge`·claude 로그인)는 direct_script 에선 건너뜀.

## 8. 실행·로그·RESULT 흐름
claim → lane_of=direct_script → HEAVY_LOCK → process_direct_lane → 로그(`format_report`, 마지막 줄 `RESULT {…}`) → payload `{rc, seconds, log, outputs, claude_cost:0.0, result, ok, script}` → `store.complete`(done 이동·result.json·커밋/푸시).

## 9. 검토 결과 (턴 9 기록 — 아래에 채운다)
- 계약↔구현: `direct_lane.py` 는 §5 와 일치. 설계 변경 1건 — `process_direct_lane` 실패 처리를 외곽 try/except 대신 모듈 함수 `_direct_fail(name, e, result, log_path, failed, fh)` 로 분리(코더가 외곽 try 를 못 만들어서). 동작(reason·로그 `"ok":false`·`failed/*_error.log`·executed=True)은 §6 과 같다.
- 회귀: `lane_of` data=None/일반 경로 불변 — 기존 12개 파일과 합쳐 173 passed.
- 안전 3종(테스트로 실제 실행 0 확인): 허용 밖 스크립트·허용 밖 인자(`--`·`-c`·`--x=y`)·경로 이탈(`..`·절대경로). 검증 실패 주문은 `run_order` 호출 0회.
- 한계: `wan22_5b_i2v.py` 는 파일이 생기기 전까지 실행 0회 실패.

## 10. 위험 5개와 대응
1. claude 레인 오염 → `is_direct_order` 는 첫 유의미한 줄만 본다.
2. 인자 주입 → 허용 플래그 표 + 타입 + 경로 루트 + `shell=False`.
3. `lane_of` 회귀 → data=None/일반 데이터 경로 불변(기존 #333 테스트 고정).
4. 코더 `edit` 불일치 → 청크마다 old 를 파일에서 정확히 복사.
5. 검증 실패 무한 재시도 → 검증 실패도 executed=True 실패 처리.
