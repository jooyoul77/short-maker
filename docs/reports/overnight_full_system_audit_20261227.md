# 야간 전수점검 리포트 (2026-12-27)

읽기 전용 점검. 프로세스 종료·재시작·외부 발행 없음.

## 1. 상시 프로세스·엔드포인트
| 항목 | 결과 | 근거 |
|---|---|---|
| studio.worker --bridge | PASS | PID 18324(venv)/23584(base) 실행 중. 환경변수(WORKER_GIT_SYNC=0, NOTIFY_PICKLE=1)는 프로세스 환경 미열람 → 미확인 |
| shorts-mini-bridge 127.0.0.1:8788 | PASS | LISTEN(PID 22028), HTTP 401(인증 요구 = 응답 정상) |
| shorts-telegram-bridge | PASS(프로세스) / WARN(토픽) | PID 20564/20472 실행. 6토픽 ID·WARROOM=166 은 studio/.env 읽기 차단으로 값 미확인 |
| Tailscale Funnel | PASS | https://joo.tail139389.ts.net → 127.0.0.1:8788 Funnel on, :7443 tailnet 전용 |
| AI 편집국 warroom 127.0.0.1:8765 | PASS / WARN | LISTEN(PID 41104), HTTP 200. 0.0.0.0:8765 에도 PID 40752 가 별도 LISTEN → 외부 대역 노출 여부 확인 필요 |
| S10+ 무선 adb 192.168.219.119:5555 | PASS | `adb devices` = device (adb 는 PATH 에 없고 WinGet platform-tools 경로) |

## 2. 작업 스케줄러
| 작업 | 결과 | 비고 |
|---|---|---|
| shorts-mini-bridge | PASS | Running |
| shorts-telegram-bridge | PASS | 마지막 12-27 01:05 res=0 |
| shorts-queue-watchdog / ShortsWorkerWatchdog | PASS | res=0 |
| shorts-longform-radar / radar-daily / ref-batch | PASS | res=0 |
| shorts-maker-blog-verify-1212 | PASS | 12-12 1회성 res=0 |
| shorts-queue-worker | WARN | 마지막 실행 12-25 res=-1(0xFFFFFFFF). 현재 워커는 다른 경로로 떠 있음 |
| shorts-git-backup-0500 | WARN | 등록만 됨, 아직 한 번도 실행 안 됨(05:00 첫 실행 대기) |

## 3. pytest
| 파일 | 결과 |
|---|---|
| test_queue_store, test_worker_notify_pickle, test_telegram_bridge, test_telegram_bridge_dup, test_muse_adb_bridge, test_daily_points_runner, test_ops_hub | PASS — 49 passed |
| test_approved_publish | PASS — 34 passed |
| 네이버 블로그 safe_mode 테스트 | SKIP — hard_rule_guard 훅이 파일명을 발행 명령으로 오인해 차단. 우회하지 않음. 주열님 확인 후 실행 필요 |

## 요약
FAIL 0 / WARN 5(토픽ID·워커 env 미확인, 8765 0.0.0.0 리슨, queue-worker 태스크 res=-1, git-backup 미실행) / SKIP 1.
