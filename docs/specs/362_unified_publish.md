# #362 통합 배포 `studio/publish_all.py` — 설계서 (구현은 무료 코더 체인)

## 1. 목적·범위 밖
- 목적: 유튜브·네이버·블로거·리틀리 상태를 한 화면(`--status`), 한 실행(`--channel`), 부분 재시도(`--retry-failed`)로 모으고, 슬롯별 랜덤 지터 스케줄을 `config/publish_schedule.json` 한 곳에서 계산한다.
- 범위 밖: `blog_auto/*`·`naver_blog_poster.py`·`youtube_uploader.py`·`littly_sync.py` 수정, 작업 스케줄러 등록, 실발행. youtube·littly 쓰기 위임(`--video`, `--number`)은 이번 범위 밖(후속) — 두 채널은 상태 조회만, run 은 `skipped:"no_action"`.

## 2. 함수 계약 (시그니처 고정)
상수: `ROOT SCHEMA="publish_status_v1" CHANNELS=("youtube","naver","blogger","littly") SCHEDULE_FILE STATUS_FILE LATE_SKIP_MIN=90 RUNS_MAX=200 MIN_GAP_MIN=5 LOCK_STALE_MIN=90`, `DEFAULT_SCHEDULE`(= config 파일 내용).

| 함수 | 계약 |
|---|---|
| `load_schedule(path=None)->dict` | 없음/깨짐 → DEFAULT_SCHEDULE 깊은 복사본 |
| `jitter_for(slot,day,cfg)->int` | `random.Random(f"{seed}:{day}:{slot}").randint(min,max)`, jitter 없으면 0 |
| `planned_times(day,cfg=None)->list[dict]` | `{slot,channel,base_at,jitter_min,target_at}`; enabled 슬롯·weekday 일치만; target 오름차순 |
| `due_slots(now,*,cfg=None,rows=None,retry_failed=False,root=ROOT)->list[dict]` | `{slot,channel,target_at,reason:"due"|"retry"}`; 발행완료 제외; 창 target..target+90분 |
| `channel_status(channel,*,root=ROOT,now=None)->dict` | `{channel,ok,state,last{at,url,error},items,pending,failed,error,summary}`; 읽기 전용·예외 없음 |
| `status(*,root=ROOT,now=None,write=True)->dict` | `{schema,generated_at,channels,runs}`; write 면 `root/state/publish_status.json` |
| `record_status(entry,*,path=None)` | 원자적 쓰기, runs 최대 200, 깨진 파일 복구, 예외 없음 |
| `run(channel="all",*,dry_run=True,retry_failed=False,force=False,now=None,root=ROOT,runner=None,status_path=None)->dict` | `{ok,dry_run,ran,skipped,failed,needs_login,planned}` |
| `main(argv=None)->int` | 0 정상·1 실패·2 needs_login |

주입 지점(테스트가 monkeypatch): `_guard_reason(slot,now,force=False)->str|None`(blog_auto `guard.check` 래퍼), `_run_slot(slot,now,*,force=False)->dict`(`blog_auto.run.run_slot(..., publish=True)` 래퍼, 반환 `state/url/error_code/error`), `alerts`(`from studio import alerts`). `runner` 는 서브프로세스용(`naver_blog_poster.py` 드래프트 큐).
모든 경로는 `root / ...`. 일정 파일은 `root/config/publish_schedule.json`(없으면 DEFAULT).

## 3. 지터
- target = base + jitter(분). 슬롯 순서대로: ①분이 5의 배수면 +1 ②직전 슬롯과 5분 미만이면 직전+7분 후 ①재적용. 결정론(seed·day·slot).
- 슬롯 `weekday`(0=월) 가 있으면 그 요일만. 슬롯 `enabled:false` 제외. 전체 `enabled:false`/`kill_switch:true` → 아무것도 실행 안 함(`skipped:"disabled"`).
- 창 이탈: `_guard_reason` 이 `"outside_window"` 일 때만 `force=True`. `mode_hold`·`disabled`·`already_published` 는 존중(skipped).

## 4. 채널 어댑터
- youtube: `rendered/*_upload_report.json` 에피소드별 최신 1건, `*_final.mp4`+`*_meta.txt` 에 리포트 없으면 pending. 실행 없음.
- naver: `blog_auto/state/status.json`(오늘 naver 슬롯) + `blog_drafts/` 대기 수. 실행=슬롯 `_run_slot` + 드래프트 1건 `naver_blog_poster.py --post <파일> --publish`(rc0→done/, rc2→needs_login 유지, 그 외→failed/).
- blogger: `blogger_0800` 상태 + `studio.tools.blogger_indexing.load_state()` 요약(`indexing`). 실행=슬롯.
- littly: `rendered/littly_sync_report.json`. 없으면 `ok:false,error:"리포트 없음"`.
- run: channel=="all" 은 창 90분(틱), 특정 채널은 오늘 도달한 모든 슬롯(수동). 한 채널 실패가 다른 채널을 막지 않는다. 실행 구간은 `state/publish_all.lock`(pid+시각, 90분 stale)로 보호.

## 5. 상태 스키마
`{"schema":"publish_status_v1","generated_at":ISO,"channels":{4키},"runs":[{"at","channel","action","ok","state","subject","detail","report"}]}`. git 커밋 안 함.

## 6. 실패 정책
failed → `alerts.record("publish_failed",slot,err,source="publish_all")`, needs_login(state 또는 error_code 에 포함) → `alerts.record("needs_login",...)`, 둘 다 1회·재시도 대상 아님·rc 2.

## 7. 위험 3개
이중 발행(ledger+guard 멱등+전역 락) / 지터로 창 이탈(force 는 outside_window 만) / 드라이브 경로 없음(`blog_drafts` 없으면 pending 0, 예외 없음).

## 8. 게이트
G0~G12 는 지시서 §7 그대로. 테스트: `tests/test_362_unified_publish.py`(32).
