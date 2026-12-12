# 쇼츠 스토리 'AI 티' 빼기 5원칙 (Phase 42)

`econ_cartoon`·`product_short` 대본 공통. 사용자가 확정한 규칙이며 `BRAND_DESIGN_SYSTEM.md` §16 에서 연결된다.
코드: `ai_gateway/anti_ai_check.py` (검수기 + 대본 생성 시스템 지시문 `build_system`).

| # | 원칙 | 하지 말 것 | 이렇게 |
|---|------|-----------|--------|
| ① | **첫 3초 훅** | "요즘 ~하시죠?", "안녕하세요", "여러분", "오늘은 ~알아보겠습니다" | 구체적 숫자나 생활 장면으로 바로 시작. 3초 안에 컷 전환 권장 |
| ② | **7~12자 입말** | "~할 수 있습니다", "결론적으로", "다양한", "~을 통해", "~측면에서", "놀라운", "혁신적인" | 한 호흡에 읽히는 짧은 구어체 단문 |
| ③ | **생활 비유 1개만** | "거대한 파도", "톱니바퀴", 롤러코스터·나비효과 같은 추상 비유 | 집·지갑·은행·고무줄·주방 등 눈에 그려지는 비유 1개를 끝까지 유지 |
| ④ | **단점·예외 1개** | "첫째, 둘째, 셋째" 나열 | 실제 써 보면 아쉬운 점 1개, 또는 헷갈리기 쉬운 가짜 신호 1개를 솔직하게 |
| ⑤ | **시그니처 한 줄 마무리** | "구독과 좋아요 부탁드립니다", "현명한 소비 하세요", "지금 바로 확인" | 채널별 담백한 시그니처 한 줄 |

채널 시그니처 기본값 (`anti_ai_check.SIGNATURES`, 요청마다 `signature` 로 바꿀 수 있음)
- `econ_cartoon`: "숫자는 거짓말 안 해요. 읽는 법만 알면 돼요"
- `product_short`: "써 보고 괜찮은 것만 가져와요"

## 예시

- AI 티: "요즘 물가가 많이 오르셨죠? 금리는 경제라는 거대한 톱니바퀴입니다. 첫째, … 결론적으로 … 구독과 좋아요 부탁드립니다."
- 사람 말투: "대출 3억에 금리 1%p. 한 달 25만 원이 더 나가요. 금리는 고무줄이에요. 당기면 내 지갑이 조여요. 근데 금리 내렸다고 바로 풀리진 않아요. 숫자는 거짓말 안 해요."

## 자동 적용

1. **생성**: `ai_gateway.router.route_and_run("script_hook", {"prompt": ..., "script_kind": "econ_cartoon"|"product_short"})`
   → `routing_config.json` 의 `"humanizer": true` 때문에 5원칙 + 시그니처가 시스템 지시문에 자동으로 붙는다
   (gemma4:12b → qwen3.5:9b). 결과에 `anti_ai` 검수 결과가 같이 붙는다.
2. **검수**: `python -m ai_gateway.anti_ai_check "대본"` / 서버 `POST /v1/script/check {"text": "..."}`
   - `error`(금지 표현·인사형 훅·단점 없음) 1개라도 있으면 `verdict: "ai_tone"`.
   - `warn`: 평균 문장 16자 초과, 한 문장 22자 초과(공백 제외), 첫 문장에 숫자·생활 장면 없음, 비유 3개 이상.
   - 4문장 이상이면 전체 대본으로 보고 ④ 단점·예외 유무까지 검사 (`full_script` 로 강제 가능).
3. **판별 시험**: `python -m ai_gateway.anti_ai_check --selftest --publish` → `output/anti_ai/anti_ai_check_report.json`
   (+ 드라이브 `shorts-queue/rendered/`).

## 보존 3원칙 + 대구 (im-not-ai v2.5.4 정합)

| # | 원칙 | 판정 |
|---|---|---|
| ⑥ | 숫자·날짜·단위 불변 | 주입 = error, 소실 = warn (`--strict`·경제 대본은 error) |
| ⑦ | 직접 인용 불변 | 발화 표지(말했·밝혔·따르면)가 붙은 것만. 필자의 자문 따옴표는 윤문 대상 |
| ⑧ | 서법 유지 | 당위·추측의 강도를 바꾸지 않음. 문장쌍 비교, 소실 2건부터 warn, 주입은 warn |
| ⑨ | 대구는 1회까지 | 5회 → 0회 전멸 = error, 한 편 3회 이상 = warn, 1~2회는 정상 |

**Do-NOT(탐지·윤문 제외)**: 고유명사·제품명·모델명·기관명, 수치·날짜·단위, 발화자가 있는 직접 인용, 법률 조문, 수학·화학·통계 표기, 영어 약어(API·GPU·IRP·TTS).

명령:
- `python -m ai_gateway.humanize_preserve --before draft.txt --after final.txt [--strict] [--kind econ_cartoon] [--json]`
- `python -m ai_gateway.anti_ai_check --file script.txt` (원문 비교는 `--reference draft.txt`)
- 서버 `POST /v1/script/check {"text", "reference"}`

왜 문자율이 아니라 구조 검사인가: upstream 실측에서 문자 변경률 2.77% 뒤에 문장 터치율 29.7%·대구 -75% 가 숨어 있었다.

새 패턴(`anti_ai_check.BANNED`):

| 패턴 | 원칙 | 고치는 법 |
|---|---|---|
| `~로 읽힌다` | 2 | 그 뜻을 바로 말하기 |
| `본질적으로` | 2 | 빼고 명제로 |
| `방어 가능하다` | 2 | '지킬 수 있어요' 같은 입말 |
| `짚고 넘어가` | 2 | 예고 없이 본론 |
| `핵심은 ~이다` | 2 | 주어-서술 직결 |
| `~할 때입니다` | 5 | 구체 동사로 단언 |
| `다음 걸음` | 2 | '다음에 할 일' 식 입말 |
| `~이기 이전에` | 3 | 평서문으로 (C-8 대구 변종) |
| `결국` 2회+ (warn) | 2 | 한 번만 |
| `가/이 아니라` 3회+ (warn) | 3 | 1회만 남기고 평서문(전멸 금지) |

출처: epoko77-ai/im-not-ai v2.5.4 (MIT) — https://github.com/epoko77-ai/im-not-ai · 설치·사용: [HUMANIZE_KR.md](HUMANIZE_KR.md)

## 자동 게이트·채널 예외 (#238)
- **쇼츠 대본 게이트**: `studio/direct_run.py run_direct()` 가 `ai_gateway.anti_ai_check.gate_script()` 를 1회 호출한다. 경고 로그(`output/anti_ai/script_gate_YYYYMMDD.jsonl`)만 남기고 통과 — 렌더·발행은 절대 막지 않으며 payload 도 바꾸지 않는다(결과에 `anti_ai_gate` 만 붙음). 오탐률 = `verdict=ai_tone` 줄 수 ÷ 전체 줄 수.
- **윤문본 안전 사용**: `humanize_preserve.safe_rewrite()` — 숫자 주입·직접 인용 소실·대구 전멸 등 error 가 하나라도 있으면 원본을 쓴다. 자동 재윤문은 1주일 오탐률을 본 뒤 판단.
- **채널 예외**: `check(text, channel=…)` / `CHANNEL_PROFILES` — `shorts_hook`(첫 문장 길이 제외·허용치 20/26), `product_review`(메모체 20→24/32, `full_script=False`), `econ_short`(수치 소실도 error), `blog`(28/40), 기본 `default` 는 기존과 동일. 금지표현·인사형 훅은 모든 채널 공통.
- **로컬 LLM**: `build_system()` 에 `PROMPT_SUMMARY`(AI 말투 8종·대구·번역투 요약) 추가.
- **블로그**: `naver_blog_poster.run_one()` 이 발행 직전(`publish` 모드만) `channel="blog"` 검사 → `output/anti_ai/blog_warn_YYYYMMDD.jsonl`, 리포트 `anti_ai`. 경고만. 구글 블로거는 저장소에 발행기가 없어 미연결.
