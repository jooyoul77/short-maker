# 경제 쇼츠 변형 차트 5종 표준 (주열님 승인 #94280)

다음 경제 쇼츠부터 기본 적용. 기존 완성본(`econ_us3shock_20261223_cnn.mp4`)은 무변경.
컷의 핵심 숫자/키워드 1개에 맞는 차트를 고른다 (`박스+막대3개` 반복 금지). 전부 0원 · 순수 SVG.

## 컴포넌트: `studio/charts/variant_charts.py`
모든 함수는 `viewBox 0 0 800 600` SVG 문자열을 반환한다. 레지스트리 `CHARTS`, 공용 `render_svg(kind, **kw)`.

| kind | 용도 | 인자 | 예 |
|---|---|---|---|
| `cliff_line` | 급락 지수·가격 | `values[≥3], label, end_text, drop_from?` | SOX -4.57% |
| `pressure_ring` | 만장일치·한계치 비율 | `ratio 0~1, center_text, caption?` | 331:0, 100% |
| `waterfall_drop` | 기준 대비 낙차 | `start, end, unit` (낙차 자동계산) | 102.4→92.2 = -10.2p |
| `impact_treemap` | 비중 비교 | `items[(라벨,값)] 2~4개` | 삼성·SK vs 기름값·이자 |
| `timeline_pin` | 사건→마감 카운트다운 | `events[1~3], deadline_label` | 관세→보복→D+150 |

## 규칙
- 한 쇼츠 안 동일 차트 **2회 연속 금지** — `check_no_repeat(kinds)` 가 위반 컷 인덱스를 돌려준다(빈 리스트=통과).
- 한 컷 = 핵심 숫자 1개(STANDARDS 1포인트 차트). 큰 글자는 숫자만.
- 팔레트(`PALETTE`): CNN 딥레드 `#D4162B`(핵심·하락·압박) + 보조 4색 blue/teal/amber/violet, 배경 `#0B1220`. 레드는 컷당 1곳 강조에만.
- 상승·완화 컷은 teal(`waterfall_drop`은 자동), 압박 링은 80% 미만이면 amber.
- 렌더: SVG를 Remotion/HTML에 그대로 삽입하거나 PNG로 캡처(playwright, `tools/variant_charts_sheet.py`).

## 산출물·검증
- 샘플 PNG: `assets/variant_charts_samples/<kind>.png`, 비교 시트 `D:\shorts_preview\econ_variant_charts_sheet.png`
- 테스트: `studio\.venv\Scripts\python.exe -m pytest tests\test_variant_charts.py -q` (XML 유효·팔레트 준수·핵심 텍스트·연속 금지)
- 알려진 한계: 애니메이션(그리기·채우기 모션)은 이번 범위 밖 — Remotion 쪽에서 `stroke-dasharray` 로 구동.

## v2 (주열님 판정 #94495·#94500: v1 SVG 시안 폐기)
- 엔진: **Apache ECharts 5(MIT)** — `tools/vendor/echarts.min.js`, 모듈 `studio/charts/echarts_v2.py`, 시트 `python tools/variant_charts_sheet_v2.py` → `D:\shorts_preview\econ_variant_charts_v2_sheet.png`(9:16 실전 컷 위).
- 근거 없는 숫자 금지: 트리맵은 면적=위계 표시("실측 비중 아님·예시, 실측 대체"). 30일 시계열이 없어 급락 꺾은선 대신 일간 등락률 막대(`dayret`).
- 필수: 실제 X/Y축+눈금선(opacity .08)+단위, 섹션 태그→헤드라인→부제→좌하단 `출처:`, 절제 팔레트(차콜 #0B0F14·슬레이트 #141A22·레드 #E5484D·앰버 #F5A623·쿨그레이 #8B949E, 차트당 강조색 1개), 도트 그리드+래디얼 글로우 배경, 타임라인은 실제 날짜·사건+오늘 수직선.
- 테스트 `tests/test_echarts_v2.py`. v1(`variant_charts.py`)은 폐기 대상(참고용 보존).
