# 제작 기준선 v1 (STANDARDS.md)

> Phase 70 (작업 지시서 #63). 렌더링(이미지·영상 생성) **전에** 이 기준선을 자동 검사한다.
> 어긋나면 `ai_gateway/quality_gate.py` 가 `FAIL` 로 막아 GPU 시간을 아낀다.
> 색·자막·훅·배지 같은 디자인 규칙은 `BRAND_DESIGN_SYSTEM.md` 가 기준이고, 이 문서는 "만들기 전에 거르는 선" 이다.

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
- 음성 `tts_text` = 숫자를 **한글로 읽는 대로**: `15만`→`십오만`, `3.5%`→`삼점오 퍼센트`, `2026년`→`이천이십육년`.
- 화면 자막 `subtitle_text` = **아라비아 숫자 그대로**(`15만`, `3.5%`, `2026년`).
- 코드: `ai_gateway/tts_numbers.py` `to_spoken()`·`split_tts_subtitle()` (stats_longform `tts_text`, econ_cartoon `say` 가 사용). 고유어 수사(개·명·시)는 주문서에서 직접 한글로 쓴다.

## 9. 롱폼 첫 장 30초 미리보기 (10분 이상)
- 한 번에 전체 렌더 금지. `python -m stats_longform.longform_render --preview` 로 **1장 앞 30초만** 만들어 검수 →
  `--approve-preview` 로 승인 → 그 뒤 전체(챕터별 분할 렌더 후 concat). 승인 전 10분+ 전체 렌더는 종료 코드 3 으로 막힌다(`--skip-preview` 로 우회 가능, 비권장).

## 10. 오늘의 리빙픽(@livingpick26) 상품 번호·리틀리 안내 (작업 지시서 #85)
- 유튜브 쇼츠 설명란·댓글의 쿠팡 직링크는 클릭이 막힘 → 채널 프로필 `https://litt.ly/livingpick26` 의 번호 목록으로 안내. 현재 마지막 번호 `07`(미니 실링기), 다음은 `08`.
- 주문서에 `"product_number": "08"` (선택 `"coupang_link"`). 있으면 마지막 3초(`cta_sec`)에 CTA 자막 `프로필 링크 → [08번]` 자동 표시 (`focus_short.cta_overlay`).
- 메타 `*_meta.txt` 에 `[상품번호]`(`08`)·`[쿠팡링크]` 섹션 → `youtube_uploader.py` 가 설명란·고정댓글 맨 위에 기본 문구를 넣는다 (채널명 `오늘의 리빙픽`):
  `👉 구매 링크는 채널 프로필(litt.ly/livingpick26) → [08번]에서 바로 보실 수 있어요!` + 쿠팡 파트너스 수수료 문구.
- 쿠팡 단축링크는 설명란에 넣지 않고 업로드 리포트 JSON `coupang_link` 필드에만 기록(리틀리 등록용). 포커스 렌더 리포트에도 `product_number`·`cta_text`·`coupang_link` 기록.

## 11. 경제 채널(`숫자로 읽는 세상`) 앵커 PIP · 말속도 (작업 지시서 #91)

- `econ_cartoon`·`stats_longform` 은 둥근 앵커 PIP(입 뻐끔·눈 깜빡임·호흡, `vtuber_overlay.apply_overlay(pip=True)`)가 **기본 ON**. 끄기: `--no-vtuber`(econ 주문서 `"vtuber": false`).
- TTS 말속도 `ECON_TTS_SPEED = 1.17`(`stats_longform/common.py`, 1.15~1.2배, 1.2 초과 금지). 문장 wav 에 `atempo` 를 적용한 뒤 실측 길이로 자막·컷·입 모양을 맞춘다.
- 검증 영상: `rendered/vtuber_1min_test_v3.mp4` (`python tools/vtuber_pip_test.py`).

## 12. 롱폼 오류 방지 3종 게이트 (작업 지시서 #111)
- **음성 = 컷 최저점**: 평균 점수가 높아도 컷(문장) 1개가 미달이면 불합격. 숫자 일치율은 컷마다 100%. 리포트 `failed_cuts`(컷 번호·타임스탬프·유사도), 실패 컷만 최대 2회 부분 재합성.
- **영상 = 전수 컷 스캔**: 가로 롱폼(컷 목록 `{영상}_cuts.json` 이 있거나 3분 이상)은 모든 컷·챕터 전환마다 1프레임(검은 화면·단색·로딩 실패) + 전 구간 4초 초과 정지 검사. 정지 판정은 자막·PIP·뉴스 바를 뺀 본화면 기준.
- **UI 겹침**: 앵커 PIP(원형)가 뉴스 하단 바·자막·차트 핵심 수치에 닿으면 렌더 전에 중단.
- **숫자 잠금**: 대본·자막·차트의 통계·금액·%는 `stats_longform|econ_cartoon/facts/<에피소드>/research_facts.json`(`text`·`source`·`as_of` 필수)에 있어야 렌더. 새 에피소드는 대본보다 근거 파일을 먼저, 원자료를 보고 쓴다(대본에서 베끼지 않는다). 점검 `python -m ai_gateway.fact_check script.json research_facts.json`.

## 자동 필터 사용법
- 코드: `from ai_gateway.quality_gate import check_shorts_order` → `{"passes", "reasons", "metrics"}`.
- 명령줄: `python -m ai_gateway.quality_gate 주문서.json` (통과 0 / 차단 1).
- 무인 워커(`studio/worker.py`): 주문서를 받으면 렌더링 전에 먼저 검사하고, 차단되면 렌더링 없이
  `rendered/gate_rejected_<output_name>.json` 에 사유를 남기고 주문서를 `failed/` 로 옮긴다.
- 시험 리포트: `tools\quality_gate_report.py [--publish] [주문서.json …]` → `quality_gate_report.json`.
