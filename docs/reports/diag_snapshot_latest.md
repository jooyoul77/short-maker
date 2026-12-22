# 진단 스냅샷 (2026-12-22 14:46:22)

## 생존
- studio.worker: 살아있음
- github_chat_worker: 꺼짐
- ComfyUI: 살아있음

## 로그
- worker.log: 마지막 2026-12-22 14:45:25 | [2026-12-22 14:45:25] (2) claude -p 실행
  - 에러: [2026-12-22 12:18:48] [queue] pull --rebase 실패: From https://github.com/jooyoul77/short-maker
  - 에러: are terminated then try again. If it still fails, a git process
  - 에러: [2026-12-22 12:19:17] === 클로드 task 실패: claude_task_chat_7935515436: git 스냅샷 실패 - 안전을 위해 실행하지 않습니다. ===
  - 완료: [2026-12-22 14:43:30] === 클로드 task 완료: claude_task_chat_7938642859 (64s) -> done\20261222-144226_claude_task_c
- chat/worker.log: 마지막 2026-12-22 14:46:01 | 2026-12-22 14:46:01 답글 완료 id=7938767439 (집 PC 클로드)
  - 에러: 2026-12-19 04:08:25 폴링 오류(1): HTTPError: HTTP Error 503: Service Unavailable
  - 에러: 2026-12-21 00:22:45 폴링 오류(1): URLError: <urlopen error [Errno 11001] getaddrinfo failed>
  - 에러: 2026-12-22 07:03:41 폴링 오류(1): HTTPError: HTTP Error 503: Service Unavailable
  - 완료: 2026-12-22 14:46:01 답글 완료 id=7938767439 (집 PC 클로드)
- queue_watchdog.log: 마지막 2026-12-22 14:45:45 | [2026-12-22 14:45:45] level=ok pending=0 processing=1 dead_letter=18

## 최근 결과 5건
- claude_task_chat_7938642859 | exit=0 | 64s | 12-22 14:43 | 
- claude_task_chat_7938606871 | exit=0 | 146s | 12-22 14:41 | {'ok': True, 'rc': 0, 'seconds': 146.5, 'claude_cost': 0.0, 'script': 'youtube_uploader.py'}
- claude_task_chat_7937481303 | exit=0 | 47s | 12-22 13:49 | 
- claude_task_chat_7936521681 | exit=0 | 239s | 12-22 13:10 | 
- claude_task_chat_7936521228 | exit=0 | 40s | 12-22 13:05 | 
