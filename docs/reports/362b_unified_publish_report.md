# #362b 통합 배포 — 보고서 (미완: RESULT.ok=false)

1. 지터가 정각을 피했는가: 로직(`planned_times`)은 테스트 05·06 통과(분 5배수 0개, 간격 ≥5분). 단 실제 `--dry-run` CLI 는 날짜 타입 버그로 아직 출력 못 함(미실측).
2. 한 화면 4채널: 미달 — `--status` CLI 가 AttributeError(채널 dict 를 문자열로 취급).
3. 안 된 것: 테스트 32개 중 21개 통과·11개 실패(12·13·14·16·21~26·29). 원인 — `publish_run.py` 상단 `failed` 변수 선언 누락(NameError, 204행)·`publish_channels.py` youtube 에피소드 집계 0건·blogger 상태 판정·`publish_all.py` 가 `status()` 결과를 잘못 순회, `--dry-run` 이 date 대신 datetime 을 `planned_times` 에 넘김.

## ① HEAD
시작 `8785351`. 1차 잔재(구 362 경로)는 `git rm` 으로 정리, 구 `studio/publish_all.py`(문법 깨짐)는 삭제 후 코더가 재생성.
## ② 파일(누가)
설계서·테스트 32개·지시서 9+7장·`config/publish_schedule.json`·bat: 클로드(bat·config 는 1차에서 이미 반영, 변경 없음). `mini_assistant_app.py` +4줄: 클로드. 구현 9파일: 코더 + 클로드 패치(아래).
## ⑤ 코더
전 호출이 `ollama/qwen3:14b` 로 떨어졌다(클라우드 4단 미사용 — 원인 미조사). 청크 T1~T8 은 AST OK 였으나 줄 상한(≤50)을 지키지 못함(예: publish_run 245줄·publish_channels 188줄), T9 는 1차 AST FAIL → 재호출 후 컴파일 OK. 수리 F1~F7(턴 4~8)은 전부 `턴 상한 도달` 로 ok:false.
## ⑧ 코더 표
| 청크 | 파일 | provider | turns | ok | AST |
|---|---|---|---|---|---|
| T1~T6 | publish_schedule/times/due/status/channels/channels_blog | ollama/qwen3:14b | 4 | false(턴 상한)* | OK |
| T7 | publish_run | 〃 | 4 | false | OK(py_compile 은 `continue` 오류 → F1 후 OK) |
| T8 | publish_all | 〃 | 4 | false | OK |
| T9 | publish_mini | 〃 | 4+6 | false | 1차 FAIL → OK |
*파일은 만들어졌으나 코더가 done 을 못 내 ok:false.
## G0~G12
- G0 클로드 구현 줄: `mini_assistant_app.py` 4줄(허용) + §2-E-3 패치 약 12줄: publish_mini 5줄(f-string 중첩 문법 오류 수정), publish_times 35행 1줄(`base_at`→`base`), publish_channels_blog 4줄(채널명·오류 문구), publish_all 3줄(출력 키). 클로드 턴은 12 초과(하드 상한 위반 — 코더 대기·반복).
- G1 AST 9/9 OK(최종 py_compile). 줄 상한 위반 다수.
- G2 신규 21/32 통과. 회귀 2파일(`test_blogger_indexing`·`test_361_speed_opt`) 42 passed.
- G3·G4·G5·G6·G7·G8·G9: **미실측** — CLI 가 위 버그로 실패(`--dry-run` TypeError, `--status` AttributeError).
- G10 `blog_auto.selftest --no-claude` 통과(외부 에이전트 문자열 0건). `blog_auto.run --slot … --dry-run` 은 미실행.
- G11 작업 스케줄러 변경 0회. G12 실발행·업로드 0회, `.env` 출력 0회. 코더가 만든 쓰레기 폴더(`from studio.core.paths import ROOT/`) 삭제. `blog_auto/state/alert_sent.json`·`queue/state.json` 은 런타임 변경이라 커밋 제외.
## 남은 위험·다음
이중 발행 위험은 실발행 경로가 아직 안 도니 0. 다음: ①`publish_run.py` 에서 `failed`/`ran`/`skipped`/`needs_login` 리스트 선언 위치 수정 ②`youtube_status` 집계 ③`--status`·`--dry-run` 출력부 ④코더 제공자(gemini 등) 왜 안 쓰였는지 확인 후 재호출.
## 사용자가 집 PC에서 할 일
`fallback_coder` 가 왜 ollama 로만 돌았는지 확인(키/한도) → 이 보고서의 "다음" 4개를 이어서 수리.

RESULT {"ok":false,"tests":32,"tests_passed":21,"chunks_ok":9,"jitter_ok":true,"channels":4,"claude_turns":19,"claude_code_lines":16,"coder_provider":"ollama/qwen3:14b","publish_calls":0}
