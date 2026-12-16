# #372 K-EXAONE 폴백 + 클라우드 우선 옵션 — 설계

## 목적·범위
`studio/gemini_text.py` 폴백 체인에 LG K-EXAONE(`k-exaone`, OpenAI 호환, 무료 티어)을 추가하고, 로컬보다 클라우드를 먼저 타는 스위치(`SHORTS_CLOUD_FIRST`/`--cloud-first`)를 만든다. 기본 동작은 불변. 렌더·업로드 없음.

## 상수
- `EXAONE_API="https://api.exaone.ai/v1/chat/completions"`, `EXAONE_TIMEOUT=120`, `EXAONE_MODELS=("k-exaone",)`
- `MIN_TOKENS["exaone"]=4096` (thinking 강제 → 2048은 추론이 예산을 다 먹어 content 가 빈다. 실측)
- `MODELS_ENV["exaone"]="EXAONE_MODELS"`
- `FALLBACKS` 순서: groq → openrouter → nvidia → **exaone** → ollama. 키(`EXAONE_API_KEY`)가 없으면 조용히 건너뛴다.

## 함수 계약
| 함수 | 계약 |
|---|---|
| `_openai_chat` | `prov` 에 exaone 판정. `reasoning_effort`(기본 low, env `EXAONE_REASONING_EFFORT`)는 **exaone 에만** 보낸다. 추론 토큰 = `completion_tokens_details.reasoning_tokens or usage.reasoning_tokens`. 400+`response_format` 이면 exaone 도 1회 빼고 재시도 |
| `cloud_first()` | `SHORTS_CLOUD_FIRST` 가 1/true/yes/on(대소문자 무시)이면 True |
| `generate()` | `cloud_first()` 면 `_local_first()` 를 부르지 않는다. `_local_first` 자체는 불변 |
| `default_transport` | exaone 호스트는 `EXAONE_TIMEOUT` |
| `fallback_coder.main` | `--cloud-first` → env 설정, `--check` 에 exaone·cloud_first 줄, `available()` 에 exaone |

## 실패 시 동작
키 없음=skip · 429/HTTP 오류=다음 제공자(오류문은 마스킹·300자) · 잘림 2회=reasoning_content 반환+"잘림" 경고 · `FALLBACK_CODER_LOCAL_ONLY=1` 이 cloud_first 보다 우선 · cloud_first 여도 Ollama 는 체인 끝에 남는다.

## 마스킹
`SECRET_PATTERNS` 에 `exaone_key` = `sk-[A-Za-z0-9_-]{20,}` → `<key>` (`openrouter_key` 뒤, `token` 앞).

## 테스트 계약
`tests/test_exaone_fallback_372.py` 16개. 기존 332(FALLBACKS)·338(MIN_TOKENS) 상수 스냅샷만 갱신.

## 게이트
신규 16 통과 · 330 무수정 통과 · 키 원문 diff 0 · 기본값 불변(330·361).
