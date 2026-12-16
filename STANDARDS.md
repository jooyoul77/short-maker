# 제작 기준선 v1 (STANDARDS.md)

> Phase 70 (작업 지시서 #63). 렌더링(이미지·영상 생성) **전에** 이 기준선을 자동 검사한다.
> 어긋나면 `ai_gateway/quality_gate.py` 가 `FAIL` 로 막아 GPU 시간을 아낀다.
> 색·자막·훅·배지 같은 디자인 규칙은 `BRAND_DESIGN_SYSTEM.md` 가 기준이고, 이 문서는 "만들기 전에 거르는 선" 이다.

## 0. 개발 역할 분담 절대 원칙 (2026-12-16 고정)
- 모든 신규 기능·모듈 개발에서 **클로드(`claude -p`)는 설계 문서(`docs/specs/*.md`)와 테스트 계약(`tests/test_*.py`)만** 최소 턴(≤10턴)으로 작성하고, **실제 구현 코드는 `python -m studio.fallback_coder`(무료 5단 LLM 체인: gemini→groq→openrouter→nvidia→ollama)가 생성·수정**한다. 클로드가 구현 코드 전체를 직접 타이핑하지 않는다(예외: 기존 장애 긴급 패치, 무료 체인 2회 실패 시 최소 패치만). §13·§15 보다 이 항목이 우선한다.

## 1. 쇼츠 컷 리듬
- 첫 컷 **0.6~1.2초**, 평균 컷 **0.9~1.7초**.
- 자동 차단: 예상 평균 컷 **> 1.8초** 또는 첫 컷 **> 1.5초**.
- 예상 컷 길이 계산 순서
  1. 주문서 `cut_durations`(초 목록) 또는 `cuts[].dur` 가 있으면 그대로 쓴다.
  2. `real_photo_mode: true` 면 쿠팡 리듬 템플릿(`ai_gateway/presets/coupang_rhythm.json`, 훅 1.5초·본문 1.3초)으로 계산.
  3. 없으면 내레이션 길이(공백 뺀 글자 ÷ 초당 7자) ÷ 컷 수(`cut_count` → `cuts` → 씬별 `cuts` → `scenes` 수 → 대본 줄 수). 첫 컷은 `first_cut_sec` → `hook_clip_max_sec` → 평균.

## 2. 1편 = 1개념
- 한 편에는 **비유 1개 + 상황 1개 + 예외 1개** 만 담는다.
- 자동 차단: 제목·훅·대본·내레이션에서 **지표/주제가 2개 이상** 잡히면 FAIL
  (볼린저밴드·RSI·MACD·거래량·이동평균선·스토캐스틱·일목균형표·OBV·CCI·ATR·VWAP·피보나치·PER·PBR,
  또는 주문서 `indicators`·`concepts`·`topics`·`products` 목록 2개 이상).

## 3. 손 클로즈업 AI 생성 절대 금지
- AI 이미지·영상 프롬프트에 `hand`·`hands`·`finger(s)`·`palm`·`thumb`·`wrist`·`손가락`·`손바닥`·`손 클로즈업`·`손으로`·`손에 쥐/들`·`한 손`·`두 손` 이 들어가면 FAIL.
- 검사 대상은 프롬프트 키(`*prompt*`·`*_en`·`visual`·`motion`·`shot` …)뿐이다. 대본·`negative*` 키·`no hands` 같은 부정문은 제외.
- **예외**: `real_photo_mode: true`(실제 상품 사진) 는 손이 찍혀 있어도 통과. 손 동작이 필요하면 실사진 모드나 `before → after` 컷으로 바꾼다.

## 4. 첫 3초 훅
- 첫 3초 안에 **질문·숫자·장면** 중 하나가 있어야 한다.
- 도입부 훅은 `hook_style` 로 `question|pain|warning|contrast` 를 돌려 쓴다(`auto` 는 가장 오래 안 쓴 스타일, #193 `studio/pipeline/product_hooks.py`).
- 화면 훅은 2줄 × 9자(공백 제외) 안에 들어가야 한다(넘으면 잘린다).
- 어떤 스타일이든 첫 3초 규칙(질문·숫자·장면)을 지킨다.
- 화면 훅 `hook_text` 는 0초부터 보이므로 전체를, 내레이션은 첫 문장의 앞 3초 분량(약 21자)만 본다.
- 장면 훅은 `hook_scene`, 첫 씬 `mode: "before_after"`, 또는 첫 문장에 걸린 `before_after` 로 인정.

## 5. 차트
- Python 으로 그린 **1포인트 단순 차트만** 허용(동그라미·강조 1곳).
- **지표 2개 이상 겹치기 금지** (예: 볼린저밴드 위에 RSI 겹치기 X). → 2번 규칙으로 함께 걸러진다.

## 6. 블로그·블로거 원고
- **200자 이내, 1인칭 메모체** ("써보니 ~더라고요" 처럼 내 경험 메모).
- (현재 자동 차단 대상은 쇼츠 주문서뿐. 블로그 원고 검사는 다음 단계.)

## 7. 지루함 방지 리듬 (롱폼·쇼츠 공통, 작업 지시서 #80)
- 한 화면 정지 **최대 4.0초**. 넘으면 줌/팬/강조 또는 컷 전환으로 쪼갠다. `quality_gate` 가 컷·장면 길이 > 4.0초면 **FAIL**.
- **같은 장면 스타일 3회 연속 금지**, **1분당 시각 요소 3종 이상**(차트·카드·실사/일러스트·텍스트 강조) 혼합 — 위반은 `warnings`(경고).
- 롱폼 렌더러(`stats_longform`)는 4초 넘는 장면을 자동으로 ≤4초 조각으로 쪼개고(줌 방향 번갈아, 차트는 첫 조각만 차트·나머지 배경 컷어웨이) 게이트로 재검사한다.

## 8. TTS 숫자 오독 방지 (음성 ≠ 자막)
- 음성 `tts_text` = 숫자를 **한글로 읽는 대로**: `15만`→`십오만`, `3.5%`→`삼쩜오 퍼센트`(소수점은 구어 발음 쩜 — #318), `2026년`→`이천이십육년`.
- 화면 자막 `subtitle_text` = **아라비아 숫자 그대로**(`15만`, `3.5%`, `2026년`).
- 코드: `ai_gateway/tts_numbers.py` `to_spoken()`·`split_tts_subtitle()` (stats_longform `tts_text`, econ_cartoon `say` 가 사용). 고유어 수사(개·명·시)는 주문서에서 직접 한글로 쓴다.
- 숫자 읽기와 단위는 **띄어 쓴다**: `백 엔`, `팔백십육 원`, `사 점 이 오 퍼센트`. 규칙은 `studio/pipeline/number_ko.space_units()` **한 곳**에만 두고 `phonetic_normalizer` 가 TTS 입력에 적용한다(자막·숫자 불변). 실측 근거(#301): `100엔이`→`백엔이`(붙여 읽기)가 Qwen 복제에서 `백애니` 로 들려 숫자 100 이 사라졌다.
- **발음만 고치는 튜닝(대본·숫자·자막 불변)은 작업을 멈추지 않는다**: 발음 모듈·사전에 반영하고, 영향받은 컷 wav 만 지워 재합성한 뒤 게이트를 그대로 다시 통과시킨다. **숫자가 사라지는 불합격은 계속 멈추고 보고한다.**

## 9. 롱폼 첫 장 30초 미리보기 (10분 이상)
- 한 번에 전체 렌더 금지. `python -m stats_longform.longform_render --preview` 로 **1장 앞 30초만** 만들어 검수 →
  `--approve-preview` 로 승인 → 그 뒤 전체(챕터별 분할 렌더 후 concat). 승인 전 10분+ 전체 렌더는 종료 코드 3 으로 막힌다(`--skip-preview` 로 우회 가능, 비권장).

## 10. 오늘의 리빙픽(@livingpick26) 상품 번호·리틀리 안내 (작업 지시서 #85)
- 유튜브 쇼츠 설명란·댓글의 쿠팡 직링크는 클릭이 막힘 → 채널 프로필 `https://litt.ly/livingpick26` 의 번호 목록으로 안내. 현재 마지막 번호 `07`(미니 실링기), 다음은 `08`.
- 주문서에 `"product_number": "08"` (없으면 `"littly_no"`). 마지막 `cta_sec`(기본 **4.0**)초 동안 CTA 배지 **`프로필 → litt.ly [08번]`**(번호가 없으면 `프로필 → litt.ly`)를 **72px·가운데·y=1360** 에 띄운다 (`focus_short.cta_overlay`). **88px 이상 금지** — 폭 908px+ 로 오른쪽 UI 버튼과 겹친다.
- 제품 쇼츠 대본 끝 멘트는 **"프로필에서 [번호]번 보세요"** 로 쓴다(TTS 는 `프로필에서 십이 번 보세요` 처럼 한글 수사, 주문서에 `"cta_sec": 4.0`). 같은 안내를 화면 배지와 소리로 한 번씩 준다.
- 메타 `*_meta.txt` 에 `[상품번호]`(`08`)·`[쿠팡링크]` 섹션 → `youtube_uploader.py` 가 설명란·고정댓글 맨 위에 기본 문구를 넣는다 (채널명 `오늘의 리빙픽`):
  `👉 구매 링크는 채널 프로필(litt.ly/livingpick26) → [08번]에서 바로 보실 수 있어요!` + 쿠팡 파트너스 수수료 문구.
- 쿠팡 단축링크는 설명란에 넣지 않고 업로드 리포트 JSON `coupang_link` 필드에만 기록(리틀리 등록용). 포커스 렌더 리포트에도 `product_number`·`cta_text`·`coupang_link` 기록.
- 설명란·고정댓글은 `littly_no`·`product_name`·`price`·`benefits` 로 자동 생성하며(#193 `product_meta.py`) `[번호]·제품명·가격·핵심 장점·대가성 문구`를 반드시 포함한다(추상적 "프로필 링크 확인" 금지).
- 새 주문서는 `hook_fields`·`littly_no`·`price`·`benefits`·`caution` 을 적는다.
- 리틀리 블록은 `python scripts/littly_sync.py --number NN --title "[NN] …" --url <쿠팡링크> --price <판매가>` 로 넣고 `--list` 로 확인하며, 실제 쓰기 전에 `--dry-run` 으로 위치를 본다.

## 11. 경제 채널(`숫자로 읽는 세상`) 앵커 PIP · 말속도 (작업 지시서 #91)

- `econ_cartoon`·`stats_longform` 은 둥근 앵커 PIP(입 뻐끔·눈 깜빡임·호흡, `vtuber_overlay.apply_overlay(pip=True)`)가 **기본 ON**. 끄기: `--no-vtuber`(econ 주문서 `"vtuber": false`).
- 말속도: Edge SunHi(기본)는 **1.0배속** — 속도는 `+15%` 로 이미 들어 있다. anchor_v2 복제도 1.0. 소희 폴백만 `ECON_TTS_SPEED=1.17`(1.2 초과 금지, `stats_longform/common.py`). 문장 wav 길이를 실측해 자막·컷·입 모양을 맞춘다.
- 검증 영상: `rendered/vtuber_1min_test_v3.mp4` (`python tools/vtuber_pip_test.py`).
- anchor_v2 참조 복제로 만든 쇼츠(`stats_longform/shorts_02.py`)는 **1.0배속(무음 트림만)** — `ANCHOR_V2_TTS_SPEED`(`stats_longform/common.py`). `ECON_TTS_SPEED` 환경변수를 명시했을 때만 오버라이드(1.0~1.2 클램프). 롤백 `ANCHOR_V2_TTS=0`(OS 환경변수 또는 `studio/.env`).

## 12. 롱폼 오류 방지 3종 게이트 (작업 지시서 #111)
- **음성 = 컷 최저점**: 평균 점수가 높아도 컷(문장) 1개가 미달이면 불합격. 숫자 일치율은 컷마다 100%. 리포트 `failed_cuts`(컷 번호·타임스탬프·유사도), 실패 컷만 최대 2회 부분 재합성.
- **영상 = 전수 컷 스캔**: 가로 롱폼(컷 목록 `{영상}_cuts.json` 이 있거나 3분 이상)은 모든 컷·챕터 전환마다 1프레임(검은 화면·단색·로딩 실패) + 전 구간 4초 초과 정지 검사. 정지 판정은 자막·PIP·뉴스 바를 뺀 본화면 기준.
- **UI 겹침**: 앵커 PIP(원형)가 뉴스 하단 바·자막·차트 핵심 수치에 닿으면 렌더 전에 중단.
- **숫자 잠금**: 대본·자막·차트의 통계·금액·%는 `stats_longform|econ_cartoon/facts/<에피소드>/research_facts.json`(`text`·`source`·`as_of` 필수)에 있어야 렌더. 새 에피소드는 대본보다 근거 파일을 먼저, 원자료를 보고 쓴다(대본에서 베끼지 않는다). 점검 `python -m ai_gateway.fact_check script.json research_facts.json`.

## 13. 역할 분담 — 반복은 0토큰, 판단은 사람, 개발은 클로드 (2026-12-08 합의)

1. **반복 실행 = Python / `.bat` (0토큰)**
   - 키워드 수집(`scripts/sa_keywords.py`), 렌더(`ffmpeg`·ComfyUI), 업로드, 실행·성공·실패·조회수 원본 로그 적재(`scripts/collect_raw_and_brief.py` → `data/raw/`)는 클로드 없이 Python/배치로만 돌린다.
   - 원본은 해석 없이 숫자·사실 그대로 JSON 으로 쌓는다. 가공·추정은 이 단계에서 하지 않는다.
2. **규칙·판단 = 주열님 + 금떵이**
   - 쌓인 Raw Data 를 함께 보고 개선점·제작 우선순위·썸네일·대본·제목 기준을 정한다.
   - 확정된 기준은 이 파일(`STANDARDS.md`) 한 곳에만 적는다. 다른 문서·지시서와 어긋나면 이 파일이 우선한다.
3. **개선·신규 개발 = 집 PC 클로드 (새 세션 + `RTK`)**
   - 클로드는 기존 파이프라인 개선이나 새 기능·템플릿 개발에만 쓴다. 탐색부터 시키지 않는다.
   - 투입 전 금떵이가 대상 파일·줄·검증 기준을 적은 지시서(`shorts-queue/claude_task_*.txt`)를 올리고, 작업 1건마다 세션을 새로 열며 터미널 출력은 `RTK`(`rtk gain`)로 줄인다.
   - 클로드가 새 기준을 제안해도 이 파일에 반영되기 전에는 기준이 아니다.
4. **하루 흐름**: ① 0토큰 적재(`data/raw/YYYY-MM-DD_local.json`) → ② 로컬 `qwen3:14b` 1차 요약(`data/brief/YYYY-MM-DD.md`) → ③ 주열님+금떵이 판독 → ④ 확정 기준을 이 파일에 반영 → ⑤ 코드 변경만 클로드 지시서로.
- `collect_raw_and_brief.py` 는 로컬 Ollama 1차 요약에 더해 `GEMINI_API_KEY` 가 있으면 Gemini 텍스트 모델 교차 분석을 `data/brief/YYYY-MM-DD.md` 에 병기한다. 키가 없거나 실패하면 그 줄만 남기고 로컬 요약은 그대로 저장한다(exit 0). Gemini 로 보내는 것은 수치·키워드·영상 제목·조회수뿐이고, 절대경로·컴퓨터이름·이메일·연락처·키는 필터에서 지운다.

## 14. 확정 기술 기준 (커밋으로 고정 — 되돌리지 않는다)

### 14-1 업로더 (`51cc414`, `youtube_uploader.py`)
- 게시 전에 전송 진행 라벨이 **100% + 완료 문구로 연속 2회** 확인될 때까지 기다린다. 크기와 무관하게 항상 기다린다(`BIG_FILE_BYTES` 는 로그 표시용). 게시 뒤에도 '업로드 중'이면 최대 30분 더 기다리고, 그래도 안 되면 URL 리포트는 남긴다.
- 가로/세로는 `ffprobe` 해상도로 **자동 판별**한다(`probe_size` → `w >= h` 면 landscape). 판별값이 `--qc-landscape` 지정보다 우선하며, 판별에 실패했을 때만 지정값을 쓴다. 리포트에 `aspect` 를 남긴다.
- 고정댓글 확인은 배지(`#pinned-comment-badge`, `ytw-pinned-comment-badge-renderer`)로 판정한다. 태그명 하나(`ytd-`)에 의존하지 않는다. 확인이 안 되면 `published_pin_unverified` 로 남기고 새 댓글을 다시 달지 않는다. 점검은 `--pin-check`(읽기 전용).

### 14-2 Ken Burns·코지 루프 (`72249ba`)
- `zoompan` 은 원본을 **3배**(`scale=w*3:h*3`, lanczos)로 키운 뒤 float 좌표로 돌린다(정수 반올림 떨림 방지). 2배로 되돌리지 않는다 — `studio/pipeline/ffmpeg.py` `segment_args` 의 motion·still 두 곳.
- 코지 10시간 본편은 8초 확정본을 **7초 순방향 + 1초 크로스페이드**로 이어 붙인 심리스 루프를 `-stream_loop -1` 로 늘린다. **역재생(reverse) 루프 금지**. 경량 모드(`light`)는 순방향 루프만, 하늘 합성 없음(`cozy_lofi/ai_motion_attic.py`).

### 14-3 STT·대본·썸네일 (`7b2e52d`)
- 고유명사·영어 브랜드는 `studio/pipeline/pronunciation_dict.json` 의 `replace`(대본 표기→TTS 읽기)·`stt_equiv`(Whisper 표기→대본)에 **짝으로** 넣는다. 후보는 `output/qc/pronunciation_candidates.json` 에서 확인된 것만 옮긴다.
- 렌더가 끝난 mp4 옆에 **실제 발화 대본**을 남긴다: `<이름>.script.txt` + `<이름>_script.json` (`studio/pipeline/script_sidecar.py`). 업로드 직전 게이트(`quality_gate.run_upload_gate`)는 작업 폴더 `script.json` 대신 이 대본을 먼저 읽는다.
- 롱폼 썸네일 3원칙(`stats_longform/thumb_template.py`): ① 핵심 숫자·문구는 **상단 1/2**(`SAFE_TOP=360px`) 안쪽에만 ② 배경은 흐리게·주인공만 선명, 색 강조는 핵심 숫자 **한 곳만** ③ 제목을 반복하지 말고 '왜?'를 부르는 훅 2~3개를 A/B 후보로 함께 낸다.

- 게이트 싱크는 [v0,s0) 무음이면 v0=s0 보정, timing-only 컷은 재합성 안 함 — #134

## 15. LLM 분업 — 초안은 0원 모델, 검수·병합은 클로드 (2026-12-09 합의)
- 다른 파일과 안 얽힌 새 독립 모듈 1파일 + pytest 는 로컬 `qwen3:14b` 또는 무료 Gemini 로 초안을 낸다: `python scripts/draft_module_llm.py --spec specs/<모듈>.md`. 스펙에 함수 시그니처·허용 import·금지 규칙을 못 박고, 초안은 `work/llm_modules/` 에만 쓴다.
- 초안은 계약 검사 + 미니테스트 1세트를 통과해야 쓰며, 통과 결과(`rendered/llm_module_*.json`)를 보고 클로드가 검수·수정해 실경로로 옮긴다(자동 병합 금지).
- `quality_gate`·`worker`·업로더처럼 여러 파일이 얽힌 핵심 로직은 계속 클로드가 직접 쓴다. 로컬 모델이 낸 코드는 검수 전에는 기준이 아니다.

## 16. 대본 말맛 — 어미 다양화·4단 기승전결 (작업 지시서 #298)
- **어미 상한**: 한 대본에서 `~습니다·~합니다·~입니다·~됩니다·~ㅂ니다`(=`~니다` 계열) 종결은 ① **두 문장 연속 금지**(연속 2회면 위반) ② **전체 문장의 50% 이하**(7문장이면 최대 3개, 14문장이면 최대 7개).
- 실측 근거(2026-12-14): 문제가 된 대본은 비율·연속이 모두 기준을 넘었다.

| 대본 | 비트 | `~니다` 종결 | 비율 | 최대 연속 | 질문 |
|---|---|---|---|---|---|
| `YkypqyrvMf4`(`issue_20261213_yen_boj_part2_v4`) | 14 | 13 | 93% | 12 | 0 |
| `issue_20261214_japan_rates_trailer`(#297 발행본) | 7 | 5 | 71% | 4 | 0 |

  - `YkypqyrvMf4` 의 문제: 문장이 모두 "~했습니다·~합니다·~입니다" 로 이어져 보고서 낭독처럼 들리고, 질문·반전이 없어 기승전결이 죽는다(전문은 옮기지 않는다).
- **섞을 것 3종**: 질문형(`~일까요?`, `왜 그럴까요?`) 최소 1개, 구어체 설명(`~거든요`·`~셈이죠`·`~더라고요`·`~잖아요`) 최소 1개, 반전 표지(`근데`·`그런데`·`진짜 문제는`·`반대로`·`오히려`) 최소 1개.
- **4단 기승전결**(이슈 쇼츠·트레일러 공통): ① 충격 훅(1~2번, 숫자·질문·장면 중 하나) → ② 원인(3~4번, 한 가지) → ③ 반전(5~6번, `그런데`로 시작하는 문장 1개) → ④ 내 지갑 연결·유도(마지막 비트). 반전 없는 대본은 "정보 나열"로 본다.
- **문장 길이 리듬**: 모든 문장이 14~18자로 비슷하면(표준편차 3자 미만) 로봇 리듬 → 한 문장은 10자 이하로 끊고 한 문장은 25자 이상으로 늘린다.
- **하지 말 것**: `~다`체(한다·이다·된다) 금지(`script_builder.BANNED` 와 같은 선), 같은 첫 단어로 시작하는 문장 3연속 금지, `~습니다`를 `~요`로 기계적 치환 금지(문장을 다시 쓴다).

| 집행 지점 | 동작 |
|---|---|
| 생성(`scripts/generate_issue_script.py`) | 위반(fail)을 오류로 돌려 기존 2회 재생성 루프에서 고친다. 끄기 `--no-natural` |
| 렌더(`shorts_issue_json`·`focus_short`·`longform_render`) | 경고 + `work/<name>/naturalness.json` 기록(렌더는 막지 않음). 끄기 `SHORTS_NATURAL=0` |
| 음성(`studio/audio_judge_gemini.py`) | 제미나이 무료 티어 1콜 청취 감수, 실패는 skip. 끄기 `SHORTS_AUDIO_JUDGE=0` |
| 발행 | 변경 없음 |

## 17. 블로그 제품 리뷰 상세 규격·장단점·배치 예시 (2026-12-17, 작업 지시서 #389)

주열님 요청(2026-12-17): "블로그도 제품설명이 상세하게 갔으면 해. 각 제품 사이즈는 얼마, 활용도는 뭐가 좋고 단점은 뭔지 디테일하게. 주방에 놓기에는 얼마이고, 이미지로 만들어서 실측한 것처럼 주방에 장착한 것들도 보여주고."

적용 범위: **`normal` 모드의 수익형 제품 리뷰 글**(`naver_1930`, `kind=revenue`).
`safe` 모드·`mode_policy`·정보글은 **바꾸지 않는다** — 링크 0건·정보글 400~600자·하루 1편(naver_1030) 복구 조건 유지.

1. **본문 길이**: 수익형 리뷰 본문 **500~800자**(표·이미지 제외). `slots.SLOTS["naver_1930"]["chars"]`·`check_params.naver_revenue.chars`·F-021 세 곳이 같은 값이어야 한다. 근거: 200자로는 규격·장단점을 담을 수 없다.
2. **필수 3요소**
   - **실측 규격·배치 공간 가이드**: 제품별 가로×세로×높이(`cm`)·용량(`L`)과 주방(상판 깊이·벽면 여유)·욕실(선반 폭·문 간격) 설치 조건. 값은 `facts`(수익형 2차 그라운딩 `spec_text`)에 있는 것만 쓰고, 없으면 **"규격 미확인"** 이라고 적는다. 창작 숫자 금지 게이트(M-001)는 그대로 둔다(약화 금지).
   - **활용도 + 솔직한 단점**: 제품별로 잘 맞는 상황 1줄 + 아쉬운 점 1줄(크기·세척·소음·호환·무게 중 실제로 걸리는 것). 장점만 나열하지 않는다.
   - **배치 예시 이미지 + 캡션**: 배치 예시 이미지 1장을 넣고 바로 아래 문단에 캡션을 붙인다. 캡션 문구는 **코드가 결정론으로** 넣는다(LLM 에 맡기지 않는다).
     - 규격 확인: `실제 규격을 반영한 배치 예시 이미지(AI 생성)`
     - 규격 미확인: `배치 예시 이미지(규격 미확인)`
3. **배치 이미지 생성 제약**: 프롬프트에 손·사람 금지(§3), 실제 촬영 사진으로 오인시키는 표기·상표·워터마크 금지, 외부 사진 다운로드 금지(저작권). 생성 실패 시 규격 카드(PIL)로 대체하고 `place_image_missing` 경고를 남긴다.
4. **검사(수익형·비safe 한정)**: `CHK-SPEC`(규격·배치 문단 없음 → block), `CHK-SPEC2`(표에 규격·용량 열 없음 → warn). `safe`·정보글·매거진에는 걸지 않는다.

## 자동 필터 사용법
- 코드: `from ai_gateway.quality_gate import check_shorts_order` → `{"passes", "reasons", "metrics"}`.
- 명령줄: `python -m ai_gateway.quality_gate 주문서.json` (통과 0 / 차단 1).
- 무인 워커(`studio/worker.py`): 주문서를 받으면 렌더링 전에 먼저 검사하고, 차단되면 렌더링 없이
  `rendered/gate_rejected_<output_name>.json` 에 사유를 남기고 주문서를 `failed/` 로 옮긴다.
- 시험 리포트: `tools\quality_gate_report.py [--publish] [주문서.json …]` → `quality_gate_report.json`.
