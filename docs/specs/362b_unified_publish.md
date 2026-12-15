# #362b 통합 배포 파이프라인(publish_all) + 통합 스케줄·랜덤 지터 — 설계서

설계=클로드 / 구현=무료 5단 체인(`studio.fallback_coder`). 한 청크=새 파일 1개(≤50줄). 이어붙이기·기존 파일 edit 금지(1차 #362 실패 원인).
범위 밖: 실발행·실업로드·리틀리 저장·작업 스케줄러 변경(전부 0회). `blog_auto/*`·`naver_blog_poster.py`·`youtube_uploader.py` 수정 금지.

## 1. 모듈 의존 표

| # | 파일(신규) | import | 제공 | 줄 |
|---|---|---|---|---|
| T1 | studio/publish_schedule.py | json,copy,datetime,pathlib + `studio.core.paths.ROOT` | SCHEMA·CHANNELS·LATE_SKIP_MIN·RUNS_MAX·SCHEDULE_FILE·STATUS_FILE·DEFAULT_SCHEDULE·load_schedule | 50 |
| T2 | studio/publish_times.py | random,datetime + publish_schedule.DEFAULT_SCHEDULE | jitter_for·planned_times | 50 |
| T3 | studio/publish_due.py | json,datetime,pathlib + publish_times.planned_times + publish_schedule.LATE_SKIP_MIN | due_slots·skip_reasons(추가) | 50 |
| T4 | studio/publish_status.py | json,os,datetime,pathlib + publish_schedule.SCHEMA,RUNS_MAX,STATUS_FILE | write_status_atomic·record_status·status | 50 |
| T5 | studio/publish_channels.py | json,pathlib,datetime + publish_schedule.CHANNELS,STATUS_FILE | youtube_status·naver_status·channel_status | 50 |
| T6 | studio/publish_channels_blog.py | json,pathlib,datetime | blogger_status·littly_status | 40 |
| T7 | studio/publish_run.py | subprocess,datetime,pathlib,json,os,sys + publish_due.due_slots,skip_reasons + publish_status.record_status,status + publish_schedule.CHANNELS,load_schedule | default_runner·run | 55 |
| T8 | studio/publish_all.py | 위 모듈 재노출 + sys,argparse,json,datetime | main + 재노출 | 50 |
| T9 | studio/publish_mini.py | json,pathlib + ROOT | PUBLISH_STATUS·read_publish_status·publish_summary | 30 |

## 2. 함수 계약
시그니처는 코더 지시서 T1~T9 에 그대로 있다(원본: 지시서 §2-C). 요지:
- `load_schedule(path=None)`: 없음/깨짐 → `copy.deepcopy(DEFAULT_SCHEDULE)`.
- `jitter_for(slot, day, cfg)`: `random.Random(f"{seed}:{day}:{slot}").randint(min,max)`; jitter 설정 없으면 0.
- `planned_times(day, cfg=None)`: 슬롯별 `base+jitter` → 분이 5의 배수면 +1(최대 3회) → target 오름차순 → 앞 슬롯과 5분 미만이면 +7분(5배수 검사 반복). `enabled:false` 슬롯과 `weekday` 가 안 맞는 슬롯은 뺀다.
- `due_slots(now, *, cfg, rows, retry_failed, root)`: `target<=now<=target+90분` 이고 오늘 published 가 아닌 슬롯 `reason:"due"`; `retry_failed` 면 어제·오늘 failed(같은 날짜·슬롯에 published 없음) `reason:"retry"`. kill_switch/enabled false 면 `[]`.
- `skip_reasons(now, *, cfg, rows)`: 오늘 published(target<=now) → `already_published`, 미발행인데 target+90분 초과 → `late_skip`.
- `run(...)`: dry_run 이면 `planned` 만(호출 0). 실행은 `state/publish_all.lock` 잡고, 채널별 실행 후 `record_status`.

## 3. 채널 어댑터
| 채널 | 상태(읽기) | run(publish) | 재시도 |
|---|---|---|---|
| youtube | rendered/*_upload_report.json 에피소드별 최신 1건 | 자동 업로드 안 함 → `skipped:"no_auto_upload"` | 없음 |
| naver | blog_auto/state/status.json 오늘 naver/magazine 슬롯 + blog_drafts 대기 수 | slot_runner(slot, now, publish=True, force=) | 어제·오늘 failed 슬롯 1회 |
| blogger | status.json blogger_0800 + blogger_indexing.load_state() | slot_runner("blogger_0800", …) | 오늘 failed 1회 |
| littly | rendered/littly_sync_report.json | runner([PY,"scripts/littly_sync.py","--list"]) 읽기 전용 | 마지막 run 이 needs_login 이면 안 함 |

이번 판에서 뺀 것(다음 후보): youtube 대기 에피소드 드라이런, naver `blog_drafts` 대기 1건 `--post`.
`--channel all` 틱은 naver·blogger 슬롯만 실행한다. youtube/littly 는 `--channel` 로 명시했을 때만.

## 4. 지터 설계
- `config/publish_schedule.json` 한 곳(발행 시각 진실은 blog_auto 쪽, 지터 정책은 여기). 5슬롯 값은 `DEFAULT_SCHEDULE` 과 동일(magazine_sat 만 `weekday:5` 추가).
- 같은 날·슬롯·seed → 항상 같은 지터(결정론). seed 를 바꾸면 전체 재추첨. 음수 허용.
- target 분은 5의 배수 금지, 슬롯 간 ≥5분.
- 창 이탈: `guard_check` 가 `"outside_window"` 일 때만 `force=True`. `mode_hold`·`disabled`·`already_published` 등은 존중(발행 없이 skipped).
- 실행: `python -m studio.publish_all --tick` 을 5분마다. 기존 `blog-auto` 작업은 사용자가 직접 끈다(이 작업은 등록·해제 안 함).

## 5. 상태 파일 `state/publish_status.json`
`{"schema":"publish_status_v1","generated_at","channels":{youtube,naver,blogger,littly},"runs":[…≤200]}`. 원자적 쓰기(`.tmp`→`os.replace`), 깨진 파일은 새로 시작. 커밋 금지.

## 6. 실패·재시도
각 실행은 `record_status`. failed/needs_login 은 `alert` 1회(예외 삼킴). 한 채널 실패가 다른 채널을 막지 않는다. needs_login 은 자동 재시도 안 함. 락은 `run(dry_run=False)` 에서만(90분 stale).
CLI `--root PATH`(테스트·개발용)를 추가했다: 모든 경로 기준.

## 7. 위험
1. 이중 발행: blog_auto 의 ledger/락이 최종 방어선, publish_all 은 published 슬롯을 먼저 거른다.
2. 지터로 창 이탈: `outside_window` 만 force, 나머지 사유는 존중.
3. 드라이브 경로 없음: `blog_drafts` 대기 수는 0 으로 처리(예외 없음).

## 8. 게이트
G0~G12 는 지시서 §7 그대로(보고서에 실측).
