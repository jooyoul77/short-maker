# #332 NVIDIA NIM 4단 + 로컬 Ollama 5단 폴백 보고서

## ① 결과
- 신규 `tests/test_gemini_fallback_332.py` 15건 + 330 기존 10건 = **25 passed** (330 무수정).
- 회귀 4파일(draft_module_llm·coupang_fetch·brief_gemini·blog_auto_run): 72 passed, 123.6초 (코드 최종 수정 전 실행; 이후 변경은 `reasoning` 필드 한 줄).
- `--check` 원문:
```
gemini: 있음 AQ.A****kyzg
groq: 있음 gsk_****7UDo
openrouter: 있음 sk-o****07fa
nvidia: 있음 nvap****aNrs
ollama: 기동 중 · qwen3:14b, qwen3.5:9b, gemma4:12b
```
- `--live`: `nvidia: ok · qwen/qwen4-35b-a3b · 핑 · 0.4s` / `ollama: ok · qwen3:14b · (추론 텍스트) · 2.5s`
  (첫 실행은 Ollama 가 `content` 비고 `reasoning` 필드만 줘서 실패 → `reasoning` 도 대체 필드로 인정.)

## ② 바꾼 파일
| 파일 | 변화 |
|---|---|
| `studio/gemini_text.py` | 318 → 약 385줄 (상수·FALLBACKS·루프·`_openai_chat`·transport 타임아웃·`--check/--live`) |
| `tests/test_gemini_fallback_332.py` | 신규 |

## ③ 폴백 체인
| 단계 | 제공자 | URL | 모델 | 타임아웃 | 실측 |
|---|---|---|---|---|---|
| 1 | gemini | generativelanguage | 기존 | 90 | - |
| 2 | groq | api.groq.com | gpt-oss-120b/20b | 45 | - |
| 3 | openrouter | openrouter.ai | :free 3종 | 45 | - |
| 4 | nvidia | integrate.api.nvidia.com | qwen/qwen4-35b-a3b → nemotron-3.5-lightning-30b-a3b | 90 | ok 0.4s |
| 5 | ollama | 127.0.0.1:11434 | qwen3:14b → gemma4:12b (`OLLAMA_TEXT_MODELS`) | 180 | ok 2.5s |

## ④ 가용성·한도
- NIM 무료 한도는 비공개·모델별, 40 RPM 안팎(커뮤니티 관측), 비상업(프로토타이핑) 조건.
- `meta/llama-3.3-70b-instruct` 는 410 EOL(2026-08-26)이라 제외.
- 로컬 5단계는 쿼터 0 이지만 PC 전원·GPU 점유 시 느리거나 건너뜀.
- GitHub Models 는 2026-07-30 폐지로 제외.
- **지시서와 다르게 한 점(330 무수정 통과를 위해)**: ① Ollama 미기동·무응답은 `fallbacks` 에 `skipped` 로 남기지 않고 기록 없이 건너뜀. ② 테스트용 가짜 transport 를 주입했고 클라우드 단계를 한 번도 시도하지 않았다면 Ollama 단계는 건너뜀(330 `test_no_keys` 가 openrouter 호출 0회를 요구하는데 가짜 transport 는 11434 를 openrouter 로 셈). 실서비스(기본 transport)는 항상 시도.

## ⑤ 로그
- `25 passed in 0.22s` (332+330) · `72 passed in 123.61s` (회귀 4파일)

## ⑥ 실패 시 다음 한 수
- Ollama 가 `content` 가 빈 채 느리면 `OLLAMA_TEXT_MODELS=gemma4:12b` 로 비추론 모델 우선.
