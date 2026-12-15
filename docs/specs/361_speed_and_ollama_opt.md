# #361 속도 최적화 설계서 (클로드=설계/테스트, 구현=fallback_coder)

## 1. 목적·범위 밖
- 코딩·JSON 호출은 로컬 Ollama(my-coder > qwen2.5-coder:14b > qwen3:14b) 먼저. 글쓰기(task_type=None) 순서는 불변.
- 지능 보강 3종(2패스 자기검토 / think 스위치 / few-shot+pytest 재투입), my-coder, Remotion gl=angle+NVENC, TTS 병렬 3.
- 범위 밖: tts.py, remotion.config.ts, 82_mini_assistant.bat, 유료 API, ollama pull, 실제 my-coder 생성(DryRun만).

## 2. 함수 계약 (테스트 tests/test_361_speed_opt.py 와 동일)
| 함수 | 입력 -> 출력 | 실패 |
|---|---|---|
| gemini_text.ollama_models(transport) | /api/tags -> 이름 목록 | 예외 흡수, [] |
| pick_ollama_model(installed=None, prefer_coding=False, transport) | 설치 목록(None이면 조회) -> my-coder > qwen2.5-coder:14b > OLLAMA_TEXT_MODELS > OLLAMA_MODELS > 이름에 coder > 아무거나 | 없으면 None |
| ollama_chat(prompt, model, think, temperature, num_ctx, json_mode, keep_alive, timeout, transport) | 네이티브 /api/chat -> {text,error,model,think_applied,tokens_per_sec,seconds} | 예외 흡수(text None). HTTP 400 + "think" 문자열이면 think 키 뺀 body 로 1회 재시도, think_applied False |
| free_vram(model, transport) | /api/ps 의 각 모델에 /api/generate keep_alive 0 -> {ok,unloaded,error} | ps 실패 {ok:False} |
| two_pass(prompt, review_prompt, model, generate, think_draft, think_review, task_type) | 초안 -> 검토 -> {text,draft,passes,review_error} | 2패스 실패 시 초안 유지, passes 1 |
| _local_first(...) | 1회 시도 dict(provider ollama) 또는 None | 모든 예외 -> None/실패 dict |
| generate(..., task_type, prefer_local, think, local_model) | 기존 반환 + local_first, local_first_attempted, think_applied(미사용 None) | 로컬 실패 시 기존 체인 이어서, fallbacks 에 ollama 실패 1건 |
| fallback_coder.critique / _trim_pytest / run(self_critique, critique_generate, think) | 비평은 edit(같은 path, old 정확히 1곳)만 적용, write 는 기록만 | 무시, ok 유지 |
| fusion.gpu 5함수 | nvenc_available / pick_gl / gl_retry_order / auto_concurrency / video_args | 감지 실패 False |
| render.run_remotion / mux_audio / render_with_fallback | (rc, 로그) / (rc, 로그) / {rc,codec_used,gl_used,attempts,stage} | gl 단계 폴백, nvenc -> libx264(fallback) |
| gemini_tts.parallel_limit / synth_many | 기본 3, 1..4 / 입력 순서 보존 결과 | per_day 429 -> aborted, 예외 없음 |
| mini_assistant.engine_labels/engine_values/installed_models | my-coder 있으면 맨 앞 | 조회 실패 기존 2개 |

계약 보정(테스트 기준): pick_ollama_model 첫 인자는 installed. gl_retry_order 는 env 값을 먼저, 나머지 기본 단계를 뒤에 붙인다("off" 는 [[]] 만). video_args(nvenc, bitrate) 는 -c:v 부터 -movflags +faststart 까지 전부(입력/맵/출력 제외). render_with_fallback(raw, props, voice, out, bitrate, concurrency, nvenc, *, runner, env, log).

## 3. 폴백 표
로컬 실패 -> 기존 5단 체인 / angle 실패 -> swangle -> gl 없음 / NVENC 먹스 실패 -> libx264 1회 / TTS per_day 429 -> 부분 결과 / my-coder 없음 -> qwen3:14b.

## 4. 환경변수
SHORTS_LOCAL_FIRST(1, 0=끔) · OLLAMA_TEXT_MODELS · OLLAMA_THINK · OLLAMA_NUM_CTX(8192) · GEMINI_TTS_PARALLEL(3) · REMOTION_GL(angle|swangle|off|값) · REMOTION_CONCURRENCY · SHORTS_NVENC(0/1) · FALLBACK_CODER_LOCAL_ONLY(--local-only 가 설정).

## 5. 속도 측정 설계
G4 같은 작은 코딩 task 를 SHORTS_LOCAL_FIRST=0 / 1 로 각 1회(초·제공자·턴). G10 3초(0~89프레임) 렌더 NVENC vs libx264 + PSNR. G11 pytest 0.3초x3 순차 vs 병렬.

## 6. 청크 표·마커
T1~T12 는 docs/specs/361_coder_tasks/. 마커 `# ==== 361 APPEND ====` 를 파일마다 청크1에서 심고 이어 붙인다(2048토큰 절단 방지).

## 7. 게이트·위험
G0~G13 은 지시서 §7. 위험 3: (1) 2048토큰 절단 -> 청크 ≤60줄 (2) edit old 불일치 -> 클로드가 old 를 그대로 제공 (3) TTS 일일 쿼터 -> 실호출 ≤6회, pytest 실측 우선.
