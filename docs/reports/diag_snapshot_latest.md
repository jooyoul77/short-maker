# 진단 스냅샷 (2026-12-22 15:35:29)

## 생존
- studio.worker: 살아있음
- github_chat_worker: 살아있음
- ComfyUI: 살아있음

## 데몬 상태(3단)
- studio.worker: HEALTHY (대기 0건, 로그 무갱신 12.9분)
- github_chat_worker: HEALTHY (대기 0건, 로그 무갱신 23.8분)

## 로그
- worker.log: 마지막 2026-12-22 15:22:36 | [2026-12-22 15:22:36] === 클로드 task 완료: claude_task_chat_7939357486 (126s) -> done\20261222
  - 에러: are terminated then try again. If it still fails, a git process
  - 에러: [2026-12-22 12:19:17] === 클로드 task 실패: claude_task_chat_7935515436: git 스냅샷 실패 - 안전을 위해 실행하지 않습니다. ===
  - 에러: [2026-12-22 14:46:25] [queue] pull --ff-only 실패(작업 중이라 다음에): ing tree.
  - 완료: [2026-12-22 15:22:36] === 클로드 task 완료: claude_task_chat_7939357486 (126s) -> done\20261222-152030_claude_task_
- chat/worker.log: 마지막 2026-12-22 15:11:43 | 2026-12-22 15:11:43 답글 완료 id=7939357486 (집 PC 클로드)
  - 에러: 2026-12-19 04:08:25 폴링 오류(1): HTTPError: HTTP Error 503: Service Unavailable
  - 에러: 2026-12-21 00:22:45 폴링 오류(1): URLError: <urlopen error [Errno 11001] getaddrinfo failed>
  - 에러: 2026-12-22 07:03:41 폴링 오류(1): HTTPError: HTTP Error 503: Service Unavailable
  - 완료: 2026-12-22 15:11:43 답글 완료 id=7939357486 (집 PC 클로드)
- queue_watchdog.log: 마지막 2026-12-22 15:34:45 | [2026-12-22 15:34:45] level=ok pending=0 processing=0 dead_letter=18

## 최근 결과 5건
- claude_task_chat_7939357486 | exit=0 | 126s | 12-22 15:22 | 
- claude_task_chat_7938910135 | exit=0 | 127s | 12-22 15:19 | 
- claude_task_chat_7938767439 | exit=0 | 1644s | 12-22 15:16 | 
- claude_task_chat_7938717436 | exit=0 | 77s | 12-22 14:46 | 
- claude_task_chat_7938642859 | exit=0 | 64s | 12-22 14:43 | 
