# #372 K-EXAONE 폴백 + 클라우드 우선 — 보고서

1. LG K-EXAONE(`k-exaone`)을 폴백 체인에 추가: groq → openrouter → nvidia → **exaone** → ollama. 키가 없으면 조용히 건너뜀.
2. `SHORTS_CLOUD_FIRST=1` / `--cloud-first` 로 로컬보다 클라우드를 먼저 탄다. 기본값 불변, Ollama 는 체인 끝에 그대로.
3. `sk-` 하이픈 키 마스킹 추가. 테스트 102개 통과, 실호출 1회 성공(2.9초).

시작 HEAD `3972bbb` → 커밋은 push 후 `git log` 참고.

## 바꾼 것
| 파일 | 내용 | 줄 | 작성 |
|---|---|---|---|
| studio/gemini_text.py | 상수·MIN_TOKENS 4096·FALLBACKS·SECRET_PATTERNS·타임아웃 120·`--check/--live`·prov·reasoning_effort·reasoning_tokens 폴백·400 재시도·`cloud_first()` | +~40 | 코더(openrouter/muse-ember) |
| studio/fallback_coder.py | `available()`·`--cloud-first`·`--check` 줄 | +~10 | 코더 |
| tests/test_exaone_fallback_372.py | 신규 16개 | 신규 | 클로드(테스트 계약) |
| tests/test_gemini_fallback_332.py, test_muse_ember_338.py | 상수 스냅샷 각 1줄(체인·MIN_TOKENS 표 갱신, 완화 아님) | 1+1 | 클로드 |
| docs/specs/372_…design.md | 설계서 | 신규 | 클로드 |

## 실측 팩트 (키 원문 없음)
엔드포인트 `api.exaone.ai/v1/chat/completions`, thinking 강제(끌 수 없음) → `reasoning_effort` 기본 low. 2048 예산은 추론이 다 먹어 content 빈 값 → 하한 4096, 타임아웃 120초.

## 체인 순서
before: groq → openrouter → nvidia → ollama / after: groq → openrouter → nvidia → exaone → ollama

## `--check` (마스킹)
`exaone: 있음 sk-S****9He8` · `cloud_first: off` (`SHORTS_CLOUD_FIRST=1` 이면 `on`) · `--self-test` OK

## 테스트
372: 16 passed · 330: 10 (무수정) · 332: 15 · 338: 8 · 361: 32 · 334: 21 · 일괄 102 passed. 실호출 `--live` 1회: `exaone: ok · k-exaone · 2.9s`.
테스트 #10 은 본문을 200자로 줄였다: 기존 코드가 본문 300자 + `HTTP 401: ` 접두로 310자가 되기 때문(기존 동작, 누출과 무관). 키 누출 검증은 그대로.

## 증상별 동작
키 없음=skip · 429/HTTP 오류=다음 제공자(마스킹·300자 컷) · 잘림 2회=reasoning_content 반환+"잘림" 경고 · 400 response_format=1회 빼고 재시도.

## 약관 미확인
무료 범위의 비상업 여부는 확인하지 못했다. 코딩·검수 보조용으로만 두고 수익 산출물 경로에 강제하지 않는다.

## 롤백
`git revert <sha>` · `.env` 의 `EXAONE_API_KEY` 줄을 지우면 즉시 비활성.

RESULT: {"ok":true,"chain":["gemini","groq","openrouter","nvidia","exaone","ollama"],"cloud_first":"SHORTS_CLOUD_FIRST|--cloud-first","tests":{"372":"16 passed","330":"10 passed","332":"15 passed","338":"8 passed","361":"32 passed","334":"21 passed"},"coder":{"a":"partial/openrouter/20턴(2회)","b":"openrouter/12","c":"openrouter/12"},"claude_patch_lines":0,"key_leak":0,"live":"ok"}
