# #330 Gemini → Groq → OpenRouter 폴백 보고서

## ① 결과
- 폴백 구현 완료. 단위 테스트 신규 10건 통과 / 회귀 75건 통과(신규 포함, 6개 파일, 124초). 전체 스위트(`tests`)는 돌리지 않음.
- 스모크: provider=groq, model=openai/gpt-oss-120b, 0.7초.
- 커밋 해시: `git log -1` 참조(자기 자신의 해시는 파일에 못 넣는다).

## ② 바꾼 파일
| 파일 | 줄 수 변화(약) | 역할 |
|---|---|---|
| studio/gemini_text.py | +105 | `generate` 폴백 래퍼, `fallback_key`·`fallback_models`·`_openai_chat`, `--check`, 키 패턴 2줄 |
| blog_auto/draft.py | +17 | `LAST_GEN_PROVIDER`, `make_draft` 래퍼로 `gen_provider` 부여 |
| blog_auto/run.py | +3 | `entry["gen_provider"]` 기록·로그 |
| tests/conftest.py | +6 | `SHORTS_NO_LLM_FALLBACK=1` autouse |
| tests/test_gemini_fallback_330.py | +125 (신규) | 폴백 단위 테스트 10건 |
| docs/blog-auto.md | +4 | `## LLM 폴백` 절 |

## ③ 폴백 체인 + 스모크 원문
| 제공자 | URL | 기본 모델(순서) | 타임아웃 | 이번 실측 |
|---|---|---|---|---|
| gemini | generativelanguage.googleapis.com | gemini-2.5-flash, -flash-lite, 3.8-flash | 90s | (일부러 없는 모델로 실패시킴) |
| groq | api.groq.com/openai/v1/chat/completions | openai/gpt-oss-120b, openai/gpt-oss-20b | 45s | groq / openai/gpt-oss-120b / calls 2 / 0.7s / `{"ok": true}` |
| openrouter | openrouter.ai/api/v1/chat/completions | z-ai/glm-5.3:free, google/gemma-4-31b-it:free, meta/muse-ember-1.1:free | 45s | 호출 안 됨(Groq 에서 끝남) |

```
gemini: 있음 AQ.A****kyzg
groq: 있음 gsk_****7UDo
openrouter: 있음 sk-o****07fa
{"provider": "groq", "model": "openai/gpt-oss-120b", "calls": 2, "sec": 0.7, "text": "{\"ok\": true}", "error": ""}
```
스모크 스크립트는 `PYTHONPATH=.` 를 줘야 `studio` 를 찾는다(지시서의 명령 그대로는 ModuleNotFoundError).

## ④ 한도·가용성 사실 (2026-12-15, 지시서 §0 기준·재확인 안 함)
- Groq `openai/gpt-oss-120b`: 10 RPM · 100 RPD · 8K TPM · 200K TPD (https://console.groq.com/docs/rate-limits).
- `llama-3.3-70b-versatile` 은 Enterprise(Contact Sales)라 기본 체인에서 제외 (https://console.groq.com/docs/model/llama-3.3-70b-versatile).
- OpenRouter `:free` 13개, `deepseek-r1-0528:free`·`qwen3-235b-a22b:free` 는 목록에 없음. 무료 20 RPM·50 RPD(누적 <$10) (https://openrouter.ai/docs/api-reference/limits).
- 계산: 하루 슬롯 3~5개 × 초안 3~6회 = 최대 15~30회 → OpenRouter 50 RPD, Groq 100 RPD 안에 들어온다.
- 남은 구멍: Gemini·Groq·OpenRouter 가 모두 실패하면 여전히 `llm_unavailable`.

## ⑤ 로그
- 신규 `pytest tests/test_gemini_fallback_330.py`: 10 passed
- 회귀(신규 + test_generate_issue_script, test_draft_module_llm, test_blog_auto_run, test_blog_auto_report_321, test_brief_gemini, test_blog_auto_repair_295): 75 passed in 124.07s
- `git log`·`git status` 는 커밋 후 터미널 확인. 작업 시작 HEAD 는 `2fe2fe8`(기준 `cebe1f2` 보다 뒤).

## ⑥ 실패 시 다음 한 수
Groq 가 429(TPM 8K)로 자주 실패하면 `GROQ_MODELS=openai/gpt-oss-20b` 로 바꾸거나 `maxOutputTokens` 를 줄인다.
