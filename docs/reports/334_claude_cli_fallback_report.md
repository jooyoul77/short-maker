# #334 클로드 CLI 한도 소진 시 백업 코딩 워커 보고서

## ① 결과
- 신규 테스트 21개 통과(`test_fallback_coder_334` 8 + `test_worker_claude_limit_334` 13). 회귀 38개(gitq_lock·queue_store·usage_290·watchdog_290·gate_alert_295), #332·#330 25개, #333 13개 통과(고치지 않음).
- `--self-test`: 전부 OK. `--check`: gemini·groq·openrouter·nvidia 키 있음(마스킹 출력), ollama 기동 중(qwen3:14b 등).
- 스모크: **성공** · groq/openai/gpt-oss-120b · 2턴 · 165초(앞 단계 Gemini 재시도 대기로 느림). `output/worker/334_smoke.txt` 에 `ok` 기록.

## ② 바꾼 파일
| 파일 | 내용 |
|---|---|
| `studio/fallback_coder.py` (신규, ~300줄) | 경량 에이전트·도구 7개·샌드박스·명령 거부·CLI |
| `studio/worker.py` (+~165) | 한도 판정·상태 파일·`_run_fallback`·`process_task` 분기 |
| `studio/queue/runner.py` (+4) | `complete` 에 `fallback` 필드 |
| `tests/test_fallback_coder_334.py`, `tests/test_worker_claude_limit_334.py` | 신규 |

## ③ 흐름
| 상황 | 동작 |
|---|---|
| 평소 | 클로드 실행, rc 0 이면 한도 상태 파일 삭제. 기존과 동일 |
| 한도 감지 | rc≠0/`is_error` + 한도 문구 → 상태 기록 → 같은 지시서를 백업이 수행 → 결과 로그에 `[fallback-coder: …]` |
| 한도 대기 중 | 상태 파일이 유효하면 클로드 호출 없이 바로 백업 |
| 백업 없음 | `executed=False` + 지시서를 큐로 되돌림 → `release`(시도 횟수 없음, 10분 뒤 재시도) |

`CLAUDE_FALLBACK=0` 이면 한도 감지·백업 모두 건너뛰고 이전 동작(`RuntimeError` → `failed/`).

## ④ 사실
- 한도: 종료 코드 1, `api_error_status: 429`, `You've hit your 5-hour limit · resets 3:45pm` 등. 성공(rc 0 + `is_error` 거짓)은 본문에 `rate limit` 이 있어도 한도가 아니다.
- 백업 체인: gemini → groq → openrouter(`:free`) → nvidia NIM → 로컬 Ollama. 이번 성공 제공자: groq.
- 한도·비용: Gemini·Groq 무료 쿼터, OpenRouter `:free` 제한, NIM 비공개 RPM, 로컬은 쿼터 0(대신 느림).
- 백업 로그의 `worker.py` 변경: 지시서 코드 수정이 `queue/state.json` 은 워커 상태일 뿐 이 작업 산출물이 아니다(커밋 제외).
- **백업은 커밋·푸시하지 않는다.** 작업 트리 수정 + `git diff --stat` 까지. (코드 레인은 기존처럼 워커가 `code_lane_finalize` 로 처리)
- 백업은 코드 레인이면 worktree(`work`)를 root 로 쓴다.

## ⑤ 로그
```
21 passed (신규) · 38 passed (회귀) · 25 passed (#330/#332) · 13 passed (#333)
```

## ⑥ 실패 시 다음 한 수
- 한도 문구가 안 잡히면 실제 문장을 결과 로그에서 찾아 `LIMIT_PATTERNS` 에 한 줄 추가.
- 수동 대안(**검증 안 함**):
```
set ANTHROPIC_BASE_URL=https://openrouter.ai/api & set ANTHROPIC_AUTH_TOKEN=%OPENROUTER_API_KEY% & set ANTHROPIC_API_KEY= & claude --model @preset/claude-code
set ANTHROPIC_BASE_URL=http://127.0.0.1:11434 & set ANTHROPIC_AUTH_TOKEN=ollama & set ANTHROPIC_API_KEY= & claude --model qwen3-coder
```
- `aider-chat`·`OpenCode` 설치형은 사용자 승인 뒤 별도 작업.
