# queue/ — 작업 큐의 단일 원본 (#190)

워커(`python -m studio.worker --bridge`, 기본 `--git-store`)는 이 폴더만 원본으로 본다.

## 새 작업 넣는 법
`queue/orders/` 에 파일을 추가하고 **push 하면 끝**. 워커가 60초 안에 pull 해서 집는다.
- `claude_task_*.txt` (지시서, `--bridge` 필요) · `*.json` (주문서) · `direct_run_*.json` (직행)
- 같은 내용은 이름이 달라도 한 번만 실행된다(키 `qk_<sha1 16자리>`, 줄바꿈·BOM 차이는 무시). 다시 돌리려면 내용을 바꾼다.

## 상태 = 폴더
| 상태 | 위치 | 의미 |
|---|---|---|
| pending | `orders/` | 대기 |
| processing | `processing/` | 워커가 lease 보유 |
| done | `done/` + `<이름>.result.json` | 완료 |
| failed | `orders/` | 실패 후 재시도 대기(1분, 3분) |
| dead_letter | `dead_letter/` + `<이름>.error.json` | 3회 실패 격리 |
| archived | `orders/` | 컷오버 이전 파일, 실행 안 함 |

`queue/archived/` = 실행·집계 대상이 아닌 옛 페이로드 보관소(컷오버 이전 archived·고아 processing 파일). **여기로 옮겨도 `state.json` 은 고치지 않는다**(archived 항목은 payload 가 없어도 보정 대상이 아니다).
※ `queue/dead_letter/archived/` 와 같은 취지이며, `payloads()` 가 `orders`/`processing`/`done`/`dead_letter` 만 읽으므로 이 폴더는 워커가 보지 않는다. `orders/` 로 되돌리면 새 pending 으로 재실행되니 금지.

폴더와 `state.json` 이 어긋나면 폴더가 맞다. `dead_letter/`·`done/` 파일을 `orders/` 로 옮기면 수동 재시도다.

`dead_letter/archived/` 는 해결돼서 정리한 옛 항목을 모아 두는 곳이다(집계·재실행 대상 아님, 하위 폴더라 워커·관제탑이 읽지 않는다).
`state.json` 의 `dead_letter` 집계는 폴더 기준 R-05 만 쓰므로, 파일을 옮겨도 `state.json` 은 손대지 않는다.

## state.json
`{"schema":"queue_state_v1","cutover_at":…,"items":{키:{name,kind,state,attempts,lease_recoveries,lease{owner,pid,acquired_at,expires_at,renewed_at},created_at,updated_at,pending_since,next_retry_at,last_error,result,source,archived_at}},"counters":{consecutive_failures,last_success_at},"archive":[이름]}`
전이마다 `queue/` 만 `[queue] …` 로 커밋·push 한다(force 없음, 실패하면 로컬 커밋만 남기고 계속).

## lease
10분, 작업 중 60초마다 연장. 만료돼도 소유 워커가 살아 있으면 뺏지 않는다. 죽은 게 확인될 때만 pending 으로 되돌리고, 5회를 넘으면 dead_letter.
클로드 로그인이 풀리면 시도 횟수 없이 pending 에 남는다.

## 워치독 (`shorts-queue-watchdog`, 1분)
설치 `80_install_watchdog_task.bat`, 제거 `81_uninstall_watchdog_task.bat`, 초기화 `python -m studio.queue.watchdog --reset`.
텔레그램은 3종만(같은 원인 60분 1회): ① 워커 다운 10분+ (자동 재시작 1·2·5분 간격, 3회 실패 시 중단) ② 큐 정체 30분+ ③ 작업 3회 실패.
**일부러 워커를 멈출 때(`27_stop_worker.bat`)는 워치독도 끈다**(안 끄면 10분 뒤 다시 켠다).
상태: `output/worker/status.json`·`heartbeat.json`·`queue_watchdog_state.json`·`queue_watchdog.log`·`alerts.jsonl`.

## 로그온 여부 관계없이 실행
기본 등록은 `InteractiveToken`(로그온 중에만 실행)이다. 로그오프 중에도 감시하려면 `powershell -ExecutionPolicy Bypass -File install_watchdog_task.ps1 -Mode s4u`(권한 오류가 나면 관리자 PowerShell).
1. S4U 는 비밀번호 없이 "로그온 여부 관계없이 실행"이 되지만 네트워크 드라이브(G:)는 안 보일 수 있다(워치독은 로컬 저장소·git 만 쓰므로 문제 없음).
2. 이때 워커 작업(`shorts-queue-worker`)도 같은 S4U 로 등록해야 재시작이 의미가 있다.
3. 로그오프 상태에서 `schtasks /Run` 이 세션 없음(0x800710E0)으로 실패하면 워치독은 재시작 실패로 세지 않고 "로그오프 상태 — 알림만" 으로 기록한다.

## 텔레그램 설정
`TELEGRAM_BOT_TOKEN`·`TELEGRAM_CHAT_ID` 를 환경변수 → `studio/.env` → `config/telegram.json`(`{"bot_token","chat_id"}`, 커밋 금지) 순으로 찾는다. 확인 `python -m studio.queue.notify --test`.

## 드라이브
mp4·png 같은 큰 파일 전달용. 드라이브 `orders/*.json`·루트 `claude_task_*.txt` 는 **읽기만 해서** 이 큐로 가져온다(옮기거나 지우지 않음, 컷오버 이전 파일은 무시).
예전 방식으로 되돌리기: 워커에 `--no-git-store`.
