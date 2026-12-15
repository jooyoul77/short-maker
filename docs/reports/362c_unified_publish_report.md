# 362c publish_all 잔여 버그 수리 보고

1. pytest tests/test_362b_unified_publish.py: 32 passed (시작 21/11)
2. --dry-run 지터 실제 계산값 표시(예: naver_1030 -15, 분이 5의 배수 아님), 결정론 확인, 토요일 magazine_sat 포함 5줄
3. 못 고친 것: 없음

- 시작 HEAD ae75525 (지시서 기준 199ca8f 이후 큐 커밋만 추가)
- 바뀐 파일 6개 +68/-47: publish_times(F01,F02 코더) / publish_schedule(F03 코더) / publish_all(F04~F06 기계치환) / publish_run(F07,F09,F12,F15 코더, F08,F10,F11,F13,F14 기계치환) / publish_channels(F16 기계치환) / publish_channels_blog(F17 코더)
- 코더(fallback_coder) 1회차: 8청크 적용(F01~F04,F07,F09,F12,F15,F17 중). F05 가 문법오류(`:` 누락)를 내 publish_all.py 를 되돌리고 재시도했으나 2회 실패.
- 폴백 `--apply` 청크(script_patch): F04 F05 F06 F08 F10 F11 F13 F14 F16 (클로드 직접 타이핑 0줄)
- 되돌리기 후 CRLF 복원돼 --normalize 재실행.
- G5 --status 4줄·--status --json schema=publish_status_v1 / G6 17/17 / G7 test_blogger_indexing 10 passed (test_361 미실행)
- G8 state/·queue/state.json·data/ 는 add 하지 않음
- 실발행(--publish) 0회
- 다음 후보: 82_mini_assistant.bat --status / --dry-run 직접 확인

RESULT {"ok":true,"tests":32,"chunks":17,"chunks_coder_ok":8,"script_patch":["F04","F05","F06","F08","F10","F11","F13","F14","F16"],"publish_calls":0,"claude_code_lines":0,"refactor":0}
