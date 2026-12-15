# #333 2차선(영상 heavy + 코드 code) 멀티 워커 보고서

## ① 결과
- 신규 13건 + 기존 `test_worker_gitq_lock.py` 11건 = 24 passed (무수정 통과). 큐 테스트 4개 파일 통과(아래 ⑤).
- `python -c "...lane_of..."` 출력: `code heavy D:\shorts-maker-code-lane`
- `tests\test_worker_queue_235.py` 는 저장소에 없어 건너뜀. 실제 `test_queue*.py` 는 store·heartbeat·notify·watchdog 4개(runner 전용 테스트 없음).

## ② 바꾼 파일
| 파일 | 변화 |
|---|---|
| studio/gitlock.py | 신규 (push 락) |
| tools/git_push_locked.py | 신규 |
| studio/worker.py | lane_of·lane_lock·CODE_LOCK·worktree prepare/finalize, process_task(lane), snapshot/_git(root), 예전 루프 라우팅 |
| studio/queue/runner.py | lane(), self.code, step/execute 분기 |
| studio/queue/store.py | pull/sync 를 push_lock 으로 한 겹 더 감쌈 |
| CLAUDE.md | 4줄 추가 |
| tests/test_worker_dual_lane_333.py | 신규 13건 |

## ③ 라우팅·락
| lane | 락 | cwd | 비고 |
|---|---|---|---|
| light | 없음 | ROOT | haiku, progress 미기록(그대로) |
| code | CODE_LOCK | worktree | 끝나면 워커가 커밋·push |
| heavy | HEAVY_LOCK | ROOT | 기존과 동일 |
동시 허용: heavy+code O, heavy+heavy X, code+code X, light 무제한.
`git_push.lock` 통과 4곳: store.pull, store.sync, code_lane_finalize, tools/git_push_locked.py.

## ④ 사실·위험
- worktree 경로 `D:\shorts-maker-code-lane` — 이번 작업에서는 만들지 않았다(코드 task 가 처음 돌 때 생성). D 드라이브 여유 328G.
- worktree 에는 `.venv`·`studio/.env` 가 없다 → 환경변수(`SHORTS_MAIN_ROOT` 등)와 venv python 절대경로(PATH 앞)로 처리.
- 준비 실패 시 task 는 실행되지 않고 보류(재시도). push 실패는 task 실패가 아니며 worktree 에 커밋이 남는다.
- heavy 지시서가 `tools/git_push_locked.py` 를 안 쓰면 여전히 락 밖에서 push 한다(잔여 위험).
- 적용 시점: 다음 워커 재시작 때. 이번 작업에서 재시작하지 않았다.
- 기존 fake `process_task` 시그니처 호환을 위해 lane 인자는 code 일 때만 넘긴다.

## ⑤ pytest
```
........................                                                 [100%]
24 passed in 5.23s
```
(큐 4개 파일 결과는 실행 로그 참조)

## ⑥ 실패 시 다음 한 수
지시서 5절 표 그대로(락 상수 캐시 확인 → worktree prune 후 1회 재시도 → rebase 충돌은 abort·강제 push 금지 등).
