# 침묵 실패(Silent Failure) 전수 진단 — 2026-12-23 (#93671)

기준 시각 12-23 11:50. 읽기 전용 진단. 기존 파이프라인은 건드리지 않음.

## 1. 작업 스케줄러 (이름 패턴 + 사용자 등록분)
| 작업 | 최근 실행 | 종료코드 | 판정 |
|---|---|---|---|
| blog-auto | 12-23 10:30 | 0 | 실행됨. 단 산출은 `review_failed`(dry) — 아래 참고 |
| blog-index-check | 12-23 09:30 | 0 | **종료 0인데 `blogger_indexed.json` 12-16 이후 미갱신 → 침묵 실패** |
| shorts-queue-watchdog / ShortsWorkerWatchdog | 12-23 11:49 | 0 | 정상(10분 주기, `output/worker/status.json` 갱신) |
| shorts-queue-worker | 12-22 07:54 | 4294967295(-1) | 워커 프로세스 종료됨. 워치독이 재기동 담당(경보 기록 확인 필요) |
| shorts-radar-daily / longform-radar / ref-batch | 12-23 03:30 / 04:10 / 04:30 | 0 | 정상 (`ref_summary_latest.md` 7h 전) |
| shorts-maker-blog-verify-1212 | 12-12 | 0 | 일회성 잔존 작업 |
| PointBot_Live_11/12/18~22 | 12-22~23 | **1** | 실패 반복 — 원인 미조사 |
| PointBot_Morning | 12-23 09:00 | **2** | 실패 |
| PointBot_Live_09/10 | 12-23 | 0 | 정상 |
| control-tower-mvp | 12-22 07:54 | 267009(실행 중) | 하루 넘게 Running |
| livingpick-health | 12-22 20:00 | 0 | 12-23 실행 흔적 없음(확인 필요) |

없는 것: `ref_*`·`blogger_0800` 이름의 스케줄러 작업(blogger_0800 은 blog-auto 안의 슬롯), `worker_watchdog_latest.json` 파일.

## 2. 상태 파일 freshness
| 파일 | 마지막 갱신 | 판정 |
|---|---|---|
| `blog_auto/state/status.json` | 12-22 12:02 | 23.8h, 12-23 슬롯은 아직 발행 없음 |
| `blog_auto/state/inventory.json` | 12-14 01:22 | **226h(9일) 정지** |
| `blog_auto/state/blogger_indexed.json` | 12-16 01:13 | **178h 정지** |
| `blog_auto/state/runs.jsonl` | 12-23 10:34 | 갱신됨 — 그러나 12-23 두 슬롯 모두 `review_failed`(mode=dry) |
| `blog_auto/state/alert_sent.json` | 12-19 19:30 | 이후 경보 없음 |
| `out/ref_summary_latest.md` | 12-23 04:39 | 정상 |
| `output/worker/status.json`(워치독) | 12-23 11:48 | 정상 |

## 3. 핵심 원인(추정)
1. 파일이 "갱신된 것처럼" 보이는 실행(`blog-auto` 종료 0)이 실제로는 `review_failed`로 발행 없음 → 종료코드만 보면 못 잡음. runs.jsonl 의 state 도 봐야 함.
2. `blog-index-check`·인벤토리 갱신은 종료 0 이면서 산출 파일을 안 씀.
3. 경보가 "종료코드/프로세스" 기준뿐이고 "산출물 나이" 기준이 없었음.

## 4. 수리(이번 지시서 범위)
- 신규 `tools/freshness_check.py`: 8개 상태 파일을 N시간 기준으로 점검 → 초과분만 1줄로 텔레그램(`studio.queue.notify.send`)+GitHub 채팅방 경보. 같은 항목은 12시간에 1회(`output/worker/freshness_alert.json`). `--dry-run` 지원. 종료코드 1=stale.
- 테스트 `tests/test_freshness_check.py` 3건 통과.
- 현재 dry-run 결과: `blog_inventory`·`blogger_indexed` 2건 STALE.

## 5. 후속 제안(승인 필요)
1. 작업 스케줄러에 `freshness_check.py`를 1시간 주기로 등록(미등록 상태).
2. blog-auto 의 `review_failed` 2연속 시 경보 추가, `blog-index-check`·`inventory` 갱신 코드가 파일을 안 쓰는 이유 조사.
3. PointBot 종료코드 1/2 원인 조사, control-tower-mvp 장기 Running 확인.
