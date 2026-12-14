# #319 「진짜 뉴스형」 1단계 보고

## 1. 기준
- 작업 시작 head `f8a1185`(지시서의 `6e6445e` 이후 worker 커밋이 쌓인 상태). 중간 커밋 `5b64b59`(코드 일부), push SHA: 코드 `2a75fba`, 문서 `143c224`.
- 시작 시 `git status --short`: `?? kits/` 만(깨끗). PIL 13.0.0. 배경 PNG: `work/stats_06_jp_rates/bg/airport.png` 사용.
- 드라이브 실패 없음.

## 2. 구현
| 파일 | 줄 | 책임 |
|---|---|---|
| `stats_longform/layouts.py` | 115 | 좌표 원본·`route`·`boxes_for`·`overlap`·`check_boxes` |
| `studio/pipeline/cards.py` | 175 | PIL 카드·빅넘버·KPI·스파크 막대·`fit_text` |
| `studio/pipeline/news_frame.py` | 104 | 2단 로어서드 96px·이슈 뱃지·`compose_frame`·`density` |
| `tools/visual_sample_319.py` | 144 | 시안 2장·메타·드라이브 복사 |
| `tests/test_layouts_319.py` | 90 | 테스트 11개 |
| `docs/story-script-rules.md` | 57 | 스토리텔링 4단계 가이드(지시서의 80~120줄보다 짧다. 표로 압축, 내용 누락 없음) |
| 이 보고서 | — | — |

`longform_render.py` 수정(전/후):
1. 페이드: `fade = ",".join(x for x in (None if no_in else "fade=t=in...` → `fade = fade_filter(no_in, no_out, dur, si, len(plan))` (+ 모듈 함수 `fade_filter`, OFF 문자열 동일, 테스트로 고정)
2. `ui_boxes`: `[0, H - 78, W, H]` → `[0, H - lower_h, W, H]` (`LAYOUTS_ON` 일 때만 `LOWER_H`=96, 함수 안 import)
3. 에피소드 04~07: `SUB_MV...=100,54,True` 아래 `if LAYOUTS_ON: SUB_MV = 118`, PIP `margin_b` `98` → `116 if LAYOUTS_ON else 98`; `LAYOUTS_ON` 상수·`--layouts` 인자·`global` 추가.

다른 수정: `fact_check.script_texts` 카드 필드 잠금(지시서 키 + `label`·`value`·`card.chips` 추가 — L5 빅넘버 `816원` 이 잠금에서 빠지지 않게), `script_builder` `STORY_RULES`·`story_stage`·`SYSTEM` 연결.
- 콘솔 확인: `script_texts` 가 `['분석', '엔화 19년 만에 최저\n일본은행은 금리 인상', '17~18일 1.50%로 올리면 31년 만 최고', '이데일리 · 교도통신', '2026-12-14', '현재: 1.25%']` 를 반환.
- 지시서와 다른 점: `layouts.TEXT`(색)와 글자 크기 dict 가 이름이 같아 후자를 `TEXT_PT` 로 바꿨다. `route` 의 `split`/`chart` 는 `{}` 도 존재로 본다(테스트 요구).

## 3. 테스트
- `tests/test_layouts_319.py` 11 통과, `tests/test_quality_gate.py` 12 통과(수정 전과 동일, 새 실패 0).

## 4. 시안 2장 (`rendered/visual_319/`, 1920×1080 RGB)
| 파일 | 바이트 | density(근사, 겹침 단순 합) | 주요 bbox | check_boxes | 잘림 |
|---|---|---|---|---|---|
| l1_headline_sample.png | 1,150,963 | 65.1% (목표 52~67) | KPI (1200,120,1860,288)/(…304…472)/(…488…656) | [] | 없음 |
| l5_bignumber_sample.png | 1,638,654 | 33.5% (목표 32~46) | number (210,290,1710,590) | [] | 없음 |
- 노트: 지시서의 자막 문구가 L1 25자·L5 20자라 16자 규칙을 넘는다. 54px→40px 로 폭만 줄여 한 줄 유지했다(문구는 지시서 그대로).

## 5. 드라이브
- `copied` → `G:\내 드라이브\shorts-queue\visual_319_preview\` : l1_headline_sample.png 1,150,963 B · l5_bignumber_sample.png 1,638,654 B.

## 6. 하지 않은 것
롱폼 렌더·30초 프리뷰·mp4·TTS·업로드·이미지 생성·L1/L5 실제 클립 합성(2단계)·`news_overlay` 교체(2단계)·효과음·자동 라우팅 연결(2단계)·`STANDARDS.md` 개정. 남은 구현은 없음(④~⑥ 완료).

## 눈으로 본 소감
1. 글자 잘림 없음. 헤드라인 형광펜 밑줄이 글자 뒤로 잘 깔린다.
2. KPI 3개는 겹침 없이 세로로 정렬, 3번째 타일 아래(656)와 PIP 위(664) 사이 간격이 8px 뿐이라 빠듯하다.
3. 로어서드 2단: A단 칩이 36px 높이라 위아래 여백이 거의 없다(글자는 읽힘). B단 34px 글자는 또렷하다.
4. L1 카드 가운데(부제 ~ 출처 사이)가 비어 보인다 — 좌표가 지시서 그대로라서 그렇고, 2단계에서 본문 보강 여지가 있다. PIP 와는 원 중심 기준 겹치지 않는다.
