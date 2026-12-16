# #387 컷별 연출 의도 자동 분석 (설계서)

대상 파일: `scripts/rv_sian_html.py` 1개(구현은 무료 코더 체인). 테스트 계약: `tests/test_rv_intent_387.py`.
원본 계약은 주문서 `queue/processing/claude_task_387_rv_intent_analysis.txt` §2-B~§2-F. 아래는 그대로 옮긴 것이다.

## 1. 모델 호출 계약 (#380 교훈)
`/api/chat`, `think: false`, `stream: false`, `num_predict 320`(빈 응답 시 1회 400), `num_ctx 8192`, `keep_alive "10m"`, `temperature 0.2`.
모델은 `qwen3-vl:8b` 고정. 다른 모델·thinking 켜기 금지.

## 2. 상수
INTENT_SCHEMA="rv_intent_v1" · INTENT_PROMPT_VERSION="p1" · INTENT_MODEL="qwen3-vl:8b" · INTENT_HOST="http://127.0.0.1:11434"
INTENT_NUM_PREDICT=320 · INTENT_RETRY_PREDICT=400 · INTENT_NUM_CTX=8192 · INTENT_KEEP_ALIVE="10m" · INTENT_TIMEOUT=120
INTENT_MAX_CHARS=140 · INTENT_FRAME_MAXW=512 · INTENT_LABEL="연출 의도"

## 3. 함수
- `intent_path(workdir)` = workdir/"intent_analysis.json"
- `load_intents(path)`: 없음·깨짐·dict 아님 -> {}
- `cache_key(video_id, shot, speech)`: sha1(f"{video_id}|{n}|{start:.2f}|{end:.2f}|{INTENT_PROMPT_VERSION}|{speech}")[:16]
- `clean_intent(s)`: 줄바꿈·공백 1칸, 앞머리 표지(`연출 의도`·`연출의도`·`의도`·`해석` + `:`/`-`/`—`/공백, 목록표지 `1.`·`-`·`*`·`•`, `**`) 반복 제거, 양끝 따옴표 제거, 한글 없으면 "", 140자 초과면 s[:139].rstrip()+"…"
- `parse_intent_response(resp)` -> (content, error): content 있으면 (strip, ""), 없고 thinking 있으면 ("", "think_only"), 아니면 ("", "empty_content")
- `build_intent_prompt(ctx)`: 한국어. 영상 제목·id·샷수·총길이 / 컷 번호·구간·길이·인물%·카메라 / 대사 두 줄(`대사(이 컷 구간): "…"`, `이 컷에서 시작한 대사: "…"` 는 speech 있을 때만) / 화면 글자 / 효과음 / 앞 컷·다음 컷(없으면 "첫 컷"/"마지막 컷") / overview 있으면 맨 앞 `영상 전체 대사 흐름: …` / 질문 "왜 이 대사에서 이 화면·행동을 썼는가? 시청자 심리와 전개 역할(훅/공감/증거/반전/CTA)로 1~2문장." / 규칙 "한국어만. 머리말·따옴표 없이 결론만. 100자 이내. 화면에 보이는 것과 대사가 어떻게 맞물리는지."
- `intent_payload(model, prompt, image_b64, num_predict=320)`: 주문서 §2-C 의 dict 그대로
- `ollama_chat(host, payload, timeout)`: urllib POST, 실패는 RuntimeError("unreachable: …") / ("http <code>: …")
- `model_available(host, model, timeout=10)` -> bool|None
- `shot_frame_b64(video, t, maxw=512, quality=70)` -> base64|None (cv2, 예외 없음)
- `shot_speech_list(segs, shots)`: build_html 과 같은 규칙(seen 공유, starts_only)
- `intent_context(m, shots, segs, i, speeches)`: n,start,end,dur,total,video_id,title,speech,overlap(starts_only=False, 120자),overview(300자),prev/next,texts,sfx,face,camera
- `_ask_one(prompt, image_b64, model, host, chat)`: 빈 응답이면 num_predict 400 으로 1회 재시도, 예외는 올림
- `analyze_intents(m, workdir, model, host, force, limit, chat_fn, frame_fn)`: 캐시 재사용, 호스트 오류 시 남은 샷 skipped_unreachable, 예외 없음, intent_analysis.json 저장
- `build_html(..., intents=None)`: 카드 끝 `<div class="intent"><span class="lbl">연출 의도</span>…</div>` (intent 있을 때만), chips 맨 뒤 `("연출 의도","채움/샷수")`, intents 없으면 기존 HTML 과 동일. `class="card"` 새로 만들지 않고 `http://` 쓰지 않는다.
- `main`: `--analyze-intent --intent PATH --no-intent --intent-model --intent-host --intent-force --intent-limit`. Ollama 가 죽어도 rc 0.

## 4. 청크
T0 상수·경로·캐시키 / T1 clean·parse·model_available / T2 prompt·payload / T3 chat·frame / T4 speech_list·context / T5 _ask_one / T6 analyze_intents / T7 build_html 6지점 / T8 main.

## 9. 검토 (턴 9 에 채움)

## 9. #387b 재시도 사다리 (prompt_version p2)
- `think:false` 만으로는 qwen3-vl 이 thinking 을 먼저 써서 num_predict 안에 답을 못 내는 경우가 있다(#380·#387 의 #4).
- `_ask_one` 사다리: 320 -> 600(`INTENT_RETRY_LONG_PREDICT`) -> `/no_think\n` 접두 320(`INTENT_NO_THINK_PREFIX`) -> thinking 에서 한글 문장(따옴표 안 한글 우선, 한글 비율 50% 이상) 마지막 2개 추출.
- 각 단계 content 는 `clean_intent` 후 15자 이상(`INTENT_MIN_CHARS`)이어야 통과. 실패 error: `too_short` > `think_only` > `empty_content`.
- 반환·저장 키에 `source`("content"|"thinking")·`attempts` 추가, meta 에 `sources`.
- `clean_intent` 는 `CAT` 를 `CTA` 로 정규화한다. 캐시 키는 p2 로 전부 갱신된다.
- 알려진 한계: content 가 문장 중간에서 잘려도(num_predict 소진) 15자 이상이면 통과한다.

## 10. #387c 완결 게이트

사다리: `/no_think`+480, `/no_think`+700, 원문+400, thinking 추출. 각 단계에서 `looks_complete` 실패 시 `trim_to_last_sentence`, 15자 미만이면 다음 단계. 프롬프트 p3, 결과 `trimmed` 키.
