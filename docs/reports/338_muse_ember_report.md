# #338 OpenRouter muse-ember-1.1:free 1순위 + max_tokens 하한 (2026-12-15)

## ① 결과
- 신규 8 + 회귀(330·332) 25 = **33 passed** (330·332 파일 무수정).
- `--live`: openrouter ok · meta/muse-ember-1.1:free · 핑 · 1.6s / nvidia ok · qwen/qwen4-35b-a3b · 핑 · 0.4s / ollama ok · qwen3:14b · 4.6s

## ② 바꾼 파일
| 파일 | 내용 |
|---|---|
| studio/gemini_text.py | 모델 순서, `MIN_TOKENS`, 소진 재시도, `--live` openrouter 핑 (약 +19/-7줄) |
| tests/test_muse_ember_338.py | 신규 8개 테스트 |

## ③ 흐름
| 상황 | 동작 |
|---|---|
| muse 정상 | 1회 호출, content 반환 |
| 예산 소진(length+null+reasoning>0) | max_tokens ×2(상한 8192)로 1회 재시도 → 성공 시 반환 |
| 재시도도 실패 | text 없음 → fallbacks 기록 → NVIDIA NIM |
| 키 없음 | openrouter 건너뜀 |

## ④ 사실
- 모델 `meta/muse-ember-1.1:free`, ctx 1,048,576, pricing 0/0. 실측: max_tokens 1024에서 reasoning 155/171 토큰, 60에서 content null.
- 하한 openrouter 1024 · nvidia 2048, 재시도 상한 8192. `:free` 20 RPM/50 RPD(지시서 기준).

## ⑤ 로그
`33 passed in 0.34s`

## ⑥ 다음 한 수 / 미검증
- 404/410 시 `/api/v1/models` 로 상수 교체.
- 미검증: 실서버에서 소진 재시도 경로(단위 테스트만), `fallback_models` `[:2]` 유지라 3순위 glm 은 여전히 미사용.
