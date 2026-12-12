# 피클 토큰 절약 방안 — 클로 판정 (2026-12-12)

기준: main e41eb2b · 검토만, 코드·설정 수정 없음 · GPU 0회 · `queue/` 미열람(0항)

## 붙여넣기용 5줄 요약
- Q1: 클로 토큰은 "판정형 지시서 본문 매 턴 재독 + 지시서가 요구하는 탐색 grep"에서 가장 많이 샐 것으로 추정(실측 로그 없음). 버그 수정형은 `git diff` 로 충분, 판정형은 부족.
- Q2: 규칙·캐시가 이미 LLM 호출을 막고 있다(`voice_plan.py`). 빠진 것은 STT 정답 칸, 반올림 규칙 선언, LLM 없는 재검증 전용 경로 정리.
- Q3: 음성 보정은 Gemini 무료 → Ollama qwen3:14b → 규칙 순. TTS 와 로컬 LLM 의 VRAM 순서를 막는 코드는 없고, 유료 승격을 막는 코드도 없다.
- 가장 큰 새는 곳: 판정형 지시서 양식 + 탐색 반복 (지시서 커밋 c3bec81 133줄·82c9ebd 109줄, 워커 로그에 "5-hour limit · out of usage credits" 9회).
- 먼저 할 일 1개: `voice_plan.py:111` 의 `is_ambiguous` 에서 60자·괄호 조건만으로 LLM 을 부르는 경로를 측정 후 줄인다.

## Q1. 클로 토큰 최대 소비 지점 / diff만 보기
- 순위(추정, 토큰 로그 없음): ① 판정형 지시서 본문 매 턴 재독(c3bec81 133줄, 82c9ebd 109줄, 6절 양식 전부 필수) ② 지시서가 요구하는 탐색 grep·셈 반복 ③ 실패 시 워커 로그 꼬리 120줄 첨부(`studio/worker.py:747,884`; 로그 `output/worker/worker.log` 4.6MB·42,567줄) ④ 전체 파일 재독(미확인) ⑤ 코드 변경 뒤 검증 출력(미확인).
- `git diff` 로 되는 것: 버그 수정형(12ce3c9, 7줄·2파일). 안 되는 것: 판정형(223·224 같은 설계 검토 — 호출 경로와 연결 함수가 필요).
- 지금 지시서 양식이 토큰을 늘린다: 6절 양식 + "하지 말 것" 목록 + 전수 셈 요구가 매 턴 입력을 키우고 탐색을 유발한다. 최근 20커밋 변경 항목 37건(+957/−298) 중 18/20 커밋이 queue 상태 갱신이라 클로 토큰과는 무관.
- 대안: 클로 지시서를 `목적 1줄 · git diff 출력 · 파일:줄 목록 · 산출물 1개 · 완료 기준 1줄` 로 줄여 전달.

## Q2. 세 프레임 자동화로 줄어드는 LLM 호출
- 있음: 컷별 세 필드(`display`=자막 원문, `spoken`=음성, `gate`=검수용 읽기) 생성 `studio/tools/voice_plan.py:141`. LLM 은 `is_ambiguous`(`:111`)일 때만. 캐시 적중 시 호출 생략(`:117-118`, 키 `:108` = 자막 원문+규칙버전+화자+지시문 해시).
- 없음: STT 정답을 별도 칸으로 만드는 코드, 반올림 규칙 선언(코드·문서 주요 파일 grep 미발견, 전수 아님), LLM 없는 재검증 전용 게이트(재검증은 이미 코드: `quality_gate.py:627,716`, `voice_plan.py:71` `_heard_numbers`).
- LLM 을 없앨 지점 3개: ① `voice_plan.py:111` 의 길이 60자(`LONG_CUT` `:24`)·괄호·슬래시 조건만으로 LLM 을 부르는 경로 → 규칙 결과에 숫자·영문 가드(`guard_cut`)만 통과시키고 LLM 생략 ② `studio/tools/script_pronounce_guard.py:4-30` EN_ABBR·ECON_ABBR 과 `studio/pipeline/pronunciation_dict.json:3` `replace` 에 반복 등장 약어 등록 → `unknown` 조건 해소 ③ 반올림 규칙을 `number_ko.py:33` 근처 상수로 선언(호출 변화 없음, 판정 기준만 생김).
- 캐시 적중 시 실제로 건너뛴다(`voice_plan.py:117-118`). 단 실패 결과도 캐시되어(`:134`) 규칙이 바뀌기 전까지 재호출하지 않는다.
- 대안: 가장 먼저 코드로 옮길 1개 = ① (`is_ambiguous` 조건 축소). LLM 호출에 직결되고, `_accept` 가드가 이미 안전망이다.

## Q3. Gemini 무료 → 로컬 Ollama 폴백 순서·조건
- 순서: 음성 보정 `voice_plan.py:74-96` Gemini(`gemini_text.generate`, `max_calls=2`) → 텍스트 없으면 Ollama qwen3:14b(`:83-95`, 60초) → 없으면 규칙 결과. 대본 초안 `scripts/draft_module_llm.py:293-294` 기본 auto 는 Gemini 먼저 → Ollama. 대본 훅 라우터 `ai_gateway/routing_config.json:16-37` 은 유료 DashScope(`qwen4_api_plus`, `upgrade.enabled: true`) → Ollama gemma4:12b → qwen3.5:9b.
- 폴백 조건(코드 그대로): 키 없음 즉시 실패(`gemini_text.py:144-145`) · 404 또는 400 모델 오류 → 다음 모델(`:173-174`) · 429 이고 retryDelay ≤30초·PerDay 아님 → 1회 대기 후 재시도(`:175-180`), 그 외 429 → 다음 모델(`:181`) · HTTP 기타·연결·파싱 실패 → 실패 반환(`:182-186`) · 빈 응답·차단 → None(`:119-128`) · 호출 한도 도달 → 실패(`:153-154`).
- RTX 4070 12GB: `ai_gateway/vram_guard.py:85-86` 의 `free_gpu` 는 TTS·ComfyUI 시작 전에 Ollama 를 내리는 쪽만 있다(`ai_gateway/adapters/tts.py:52,65`, `comfyui_video.py:246`). TTS 실행 중 로컬 LLM 호출을 막는 코드는 없다(`ollama_text.py:54` VramMonitor 는 측정만). → 없음.
- 유료 승격 금지: `gemini_text.py:56-68` 모델 목록에 유료 여부 검사 없음 → 없음. 반면 `routing_config.json:31-36` 은 DashScope 키가 있으면 유료 API 를 먼저 쓴다.
- 제안 순서: ① TTS 실행 락 확인 → 잡혀 있으면 로컬 LLM 건너뛰기 ② Gemini(무료 모델 화이트리스트, `max_calls=2`) ③ 실패하고 락이 없을 때만 Ollama ④ 둘 다 실패 → 규칙 결과 + `fallback` 표기, 캐시 안 함(`voice_plan.py:139-140`) 후 알림.
- 대안: `TTS 락 확인 → Gemini(무료 전용) → Ollama(락 없을 때) → 규칙만·보류` 한 줄 표.

## 이미 있는 것 / 없는 것 (5줄 제한 밖)
- 있음: `studio/tools/voice_plan.py:25,28` — 캐시 경로, 음성 보정 LLM 모델명
- 있음: `studio/tools/voice_plan.py:55-62` — `is_ambiguous`(LLM 진입 조건)
- 있음: `studio/gemini_text.py:25,140-190` — Gemini 무료 모델 목록·호출·429 처리
- 있음: `ai_gateway/router.py:73-75` — 업그레이드 먼저, 그다음 chain
- 있음: `ai_gateway/vram_guard.py:85-86` — Ollama 언로드, 실패해도 raise 없음
- 있음: `studio/pipeline/pronunciation_dict.json:3` — `replace` 사전(`pronunciation_registry.json` 이라는 파일은 없음)
- 있음: `studio/pipeline/number_ko.py:33,59,81` — 천·만·억 띄어쓰기, 사전 적용, 정규화
- 있음: `STANDARDS.md:80-92` §13 "반복은 0토큰" — 규칙 우선·캐시 구조면 이 지시서와 충돌하지 않음
- 없음: 한 번의 생성으로 자막 원문·음성·STT 정답 세 칸을 모두 쓰는 코드(LLM 은 음성 칸만 쓴다)
- 없음: 반올림 규칙 선언(코드·문서)
- 없음: 유료 승격 차단, TTS↔로컬 LLM 순서 락
- 없음: 캐시 적중 카운터

## 측정 (5줄 제한 밖)
- 지금 토큰·호출·비용 기록이 남는 곳: 클로 토큰 기록 없음(`worker.log` 에 input_tokens·cost 0건). 음성 보정 호출 수는 `voice_plan.py:143` `llm_calls` 로 반환되나 저장 여부 미확인. Gemini 호출 수는 반환값 `calls` 뿐(`gemini_text.py:189`), 저장 안 됨. 한도 신호만 `worker.log` "5-hour limit · out of usage credits" 9회.
- 캐시 적중률을 셀 수 있는지: 안 됨. 적중과 신규가 같은 `source` 값을 가진다. hit 카운터 1줄 추가가 필요하다(제안).

## 근거 (5줄 제한 밖)
- `studio/worker.py:1101,1103,1212-1230` — 클로 기본 모델 sonnet, 턴 상한 50, 프롬프트를 argv 로 전달
- `studio/worker.py:747,884` — 실패 시 워커 로그 꼬리 120줄 첨부
- `output/worker/worker.log` 4,656,029 B·42,567줄(최대), `comfyui.log` 1.78MB, `queue_watchdog.log` 103KB
- 커밋 c3bec81(지시서 133줄), 82c9ebd(지시서 109줄), 12ce3c9(7줄·2파일 수정, diff 로 충분한 예)
- 최근 20커밋: 변경 항목 37건 +957/−298, 18/20 커밋이 queue 갱신
- `studio/tools/voice_plan.py:134,139-140` — 실패 결과 캐시 여부, 호출 실패는 캐시 안 함
- 미확인: 클로 작업별 실제 토큰 수, `queue/done/*.result.json` 크기(0항에 따라 열지 않음)
