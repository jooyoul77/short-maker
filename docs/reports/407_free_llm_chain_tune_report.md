# #407 무료 LLM 체인 4종 성능 튜닝 — 실행 보고

2026-12-17 14:5x~ (백그라운드 작업), 근거: 같은 날 `#398`·`#399`·`#401`·`#402` 실측.

한 줄: OpenRouter 죽은 슬러그(`muse-ember`)를 살아 있는 무료 슬러그로 바꾸고 **404·429 를 기억**하게 했고,
K-EXAONE 예산을 **8000/12000·180/240초**로 맞췄고, 한국어 출력의 **외국어 문자를 자동 재시도·정리**하며,
로컬 **`qwen3` 호출에 `/no_think`** 를 붙였다. 테스트 162+130개 통과, `origin/main` push.

## 바꾼 것
| 파일 | 내용 | 비고 |
|---|---|---|
| `studio/gemini_text.py` | OpenRouter 슬러그 교체, 슬러그 건강 기억(`model_block`·`mark_model_failure`·`live_models`), EXAONE 예산·타임아웃 상수와 per-attempt 타임아웃, JSON 모드에서 reasoning-only 응답 거부, qwen3 `/no_think`, `--models`·`--check` 건강 표시 | 중심 |
| `studio/lang_guard.py` | **신규** — 키릴·한자·가나·아랍 등 감지·정리·재요청 문구 | 신규 |
| `studio/shotkit_sian/pipeline.py` | 시안 JSON 생성에서 외국어 문자 감지 → 1회 재요청 → 마지막엔 지우고 진행(렌더 안 막음) | |
| `blog_auto/checks.py` | 본문·제목에 외국어 문자 섞이면 `CHK-LANG` 경고(warn, 차단 아님) | |
| `blog_auto/local_review.py` | 로컬 검수 `chat()` 이 qwen3 이면 `/no_think` 접두 | |
| `ai_gateway/adapters/ollama_text.py` | 대본·JSON 생성 어댑터도 qwen3 이면 `/no_think` 접두 | |
| `scripts/free_llm_advisory.py` | 제공자별 자문에서도 죽은·한도 슬러그 건너뛰고 기록 | |
| `tests/test_llm_tune_407.py` | **신규 26개** | |
| `tests/test_exaone_fallback_372.py`·`test_muse_ember_338.py` | 상수 스냅샷 4줄(슬러그·`MIN_TOKENS`·재시도 12000) — 완화 아님 | |
| `tests/conftest.py` | 슬러그 건강 파일은 테스트마다 tmp(`LLM_HEALTH_STATE`) | |
| `docs/blog-auto.md` | 건강 기억·`/no_think`·`--models` 한 줄 | |
| `studio/ref_trends.py` | **부수 복구** — main 에 들어 있던 `\n` 문자열 중복 블록 때문에 import 자체가 안 되던 파일 | 아래 참고 |

## 1) OpenRouter 죽은 무료 슬러그 정리
- 근거(2026-12-17, 공개 `GET https://openrouter.ai/api/v1/models`, 키 없음): 472개 중 `:free` **13종**.
  `meta/muse-ember-1.1:free` **없음 → 404 확정**. `google/gemma-4-31b-it:free` 는 살아 있으나 오늘 429(한도).
- 변경: `OPENROUTER_MODELS = ("google/gemma-4-26b-a4b-it:free", "nvidia/nemotron-3.5-lightning:free")`
  — 앞은 gemma 계열 경량(3.8B 활성 MoE), 뒤는 NVIDIA 호스팅(쿼터가 달라 한쪽 429 면 다른 쪽이 받는다). `fallback_models()` 가 2개까지만 쓰므로 **31b 는 기본 목록에서 빠졌다**(필요하면 `.env` 에 `OPENROUTER_MODELS=google/gemma-4-31b-it:free,nvidia/nemotron-3.5-lightning:free` 한 줄).
- 더 중요한 변경: **건강 기억** `studio/state/llm_model_health.json` (git 제외).
  - `HTTP 404/410` → `dead` **7일**, `HTTP 429` → `cooldown` **30분**. 그동안 그 슬러그는 아예 부르지 않는다(호출·대기 0).
  - 성공하면 기록 삭제(한도가 돌아오면 바로 재사용). 실패 기록은 **실서비스 경로(transport 미주입)에서만** — 테스트 결정성 보존.
  - 확인: `python -m studio.gemini_text --check` → `health: openrouter:...=cooldown(28분 남음)` / `--models` → 살아 있는 `:free` 13종 출력.
- 한계: 이 상자에는 키가 없어 **실호출 검증은 못 했다**(아래 '실측' 참고). 슬러그 존재 여부는 공개 목록으로 확인했다.

## 2) K-EXAONE 토큰·타임아웃 균형
- 오늘 실측: 4096 예산 → 91.5초에 **430자 잘림(MAX_TOKENS)**, 16000 → **120초 타임아웃**(#401·#403).
- 변경: `MIN_TOKENS["exaone"] 4096 → 8000`, `EXAONE_TIMEOUT 120 → 180`, `EXAONE_RETRY_TIMEOUT 240`(잘림 재시도), `MAX_TOKENS_CAP["exaone"] = 12000`(16000 요청이 와도 12000 까지만 — 12000 은 관측 속도 45 tok/s 기준 240초 안).
  모두 `EXAONE_TIMEOUT` 환경변수로 덮을 수 있다.
- **reasoning 만 남고 본문 0자일 때**: 이전엔 그 생각 글을 답으로 썼다. 이제 `LLM_FALLBACK_JSON=1`(시안·JSON 작업)에서 그 글이 `{` 를 포함하지 않으면 **답이 아닌 것으로 보고 다음 제공자로 넘긴다**. JSON 이 들어 있으면 그대로 쓴다. 일반 텍스트 작업은 이전처럼 `reasoning_content` 를 쓰고 `error` 에 `content 비었음(reasoning_content 사용)` 을 남긴다.

## 3) 한글 출력 다국어 토큰 섞임 자동 차단
- 오늘 `gpt-oss-120b` 가 시안에 `пред判`·`行动` 을 흘렸다 → 문자 체계만 보는 `studio/lang_guard.py`.
  감지: 키릴·한자·가나(반각 포함)·아랍·태국·데바나가리·히브리·그리스. 통과: 한글·영문·숫자·문장부호·기호(`%`, `#`, `→`).
- 시안 파이프라인: 모델 JSON 의 **문자열 값만** 검사(키 이름 제외) → 걸리면 `[교정 요청]`으로 **같은 스키마 1회 재요청** → 마지막 시도에서도 걸리면 그 글자만 지우고(`strip`) 경고를 `warnings` 에 남기고 **렌더는 계속**한다(발행을 막지 않는다).
- 블로그: `CHK-LANG` **warn**(차단 아님) — 해외 상품명 등 정당한 한자가 있을 수 있어 경고만.
- 확인 예: `"커튼 пред判 설치 便 끝" → "커튼 설치 끝"`, 정상 문장(`100% OK, 3.5cm, #태그`)은 오탐 0.

## 4) 로컬 `qwen3:14b` `/no_think` 확장
- 근거: `#387b/#387c` 실측 — `think:false` 로도 qwen3 는 생각 토큰을 먼저 쓰고 `content` 가 0자가 되는 때가 있었고, **프롬프트 앞 `/no_think`** 가 답을 냈다.
- 적용 지점: `studio.gemini_text.ollama_chat()`(로컬 1차·체인 끝), `_openai_chat()` 의 Ollama 경로(OpenAI 호환), `blog_auto/local_review.chat()`(블로그 교차 검수), `ai_gateway` Ollama 어댑터(대본·시안 생성).
- 규칙: 모델 이름이 `qwen3*` 이고 **생각을 끈 호출**일 때만 접두. `think=True` 호출과 gemma4 등은 그대로. 이미 `/no_think` 가 있으면 중복하지 않는다.
- 끄기: `OLLAMA_NO_THINK=0`(스튜디오·어댑터), `BLOG_NO_THINK=0`(블로그 검수). 결과 dict 에 `no_think` 적용 여부를 남긴다.

## 테스트
- 신규 `tests/test_llm_tune_407.py` **26개**: 슬러그 목록·404 dead·429 cooldown·성공 시 해제·체인에서 두 번째부터 안 부름 / EXAONE 예산·상한·타임아웃·env 덮기·reasoning 폴백(JSON/비JSON) / lang_guard 감지·정리·오탐·파이프라인 재요청·마지막 시도 정리·블로그 경고 / `/no_think` 4지점·끄기·중복 방지.
- 영향 범위 일괄: `test_llm_tune_407` `exaone_fallback_372` `muse_ember_338` `gemini_fallback_330/332` `361_speed_opt` `shotkit_sian_392` `free_llm_advisory_401` `blog_auto_checks/core/run/repair/retry/selftest/report/muse_rules/feedback` `ai_gateway` `analyze_real_short` `free_llm_sian_html_390` `direct_lane_386` `fallback_coder_334` `publish_bundle` → **292 passed, 0 failed**.
- 전체 `tests/` 4분할 실행(191파일): **2285 passed**, 실패 8건은 **HEAD(내 변경 없는 worktree)에서 그대로 재현**되는 기존 실패 — `test_anchor_loop`(seam ≤ 3× 기준), `test_focus_short` 2건(이 상자에 `malgun.ttf` 없음), `test_phonetic_units_301/302`, `test_issue_video_precheck`, `test_natural_script_judge`, `test_rhythm_tts80`. 수집 불가 8건도 기존: `control_tower_mvp`(streamlit 없음), `test_anchor_tuner_*` 6건(scipy 없음), `test_ref_batch_384`(`studio.ref_batch.load_categories` 없음 — 아래).

## 재시작 필요 여부
**`24_restart_worker.bat` 1회 필요.** 워커는 `python -m studio.worker --bridge` 로 떠 있는 상주 프로세스라 `studio/gemini_text.py` 같은 모듈은 재시작 전까지 옛 코드로 돈다. 새로 뜨는 직행 스크립트(`scripts/*.py`)·`blog_auto` 실행은 즉시 반영되지만, `studio/direct_lane.ALLOWED_SCRIPTS` 에 이미 들어 있는 `scripts/sian_to_video.py` 등록도 워커 메모리 기준이라 **한 번에 반영하려면 재시작이 맞다**.

## 알아둘 것
- **실호출 0회**: 이 작업 상자에는 `.env`·키·Ollama 가 없다. 슬러그는 공개 목록으로 확정했지만, ① 새 슬러그의 **한국어 품질**과 ② 26b-a4b 가 정말 429 에 덜 걸리는지는 다음 실행에서 첫 실측이 필요하다. 확인 명령: `python -m studio.gemini_text --check` → `--live`.
- **부수 복구**: `studio/ref_trends.py` 가 main 에서 import 조차 안 되는 상태였다(`\n` 문자열로 이스케이프된 중복 블록 — 커밋 `411880c`). `_gather_suggest` 와 `collect` 헤더가 문자열 안에 묻혀 있어, 그 안의 코드를 그대로 복원했다(새로 만든 코드 아님). 이 파일이 깨진 채면 `tests/` 수집 자체가 멈춘다.
- **발견한 기존 고장(내 작업 아님, 손대지 않음)**: `tests/test_ref_batch_384.py` 가 `studio.ref_batch.load_categories()` 를 부르는데 그 함수가 없다(같은 `411880c` 이후). 오늘 큐 `#384` 관련 레인이면 복구 대상.
- 롤백: `git revert <sha>` — 건강 기억은 `studio/state/llm_model_health.json` 한 파일이라 지우면 초기화된다.
