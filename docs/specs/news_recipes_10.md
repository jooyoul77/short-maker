# 뉴스 쇼츠 레시피 10종 (기→승→전→결 고정 템플릿)

> 기반: `docs/reports/news_tech_inventory_20261226.md` 의 "바로 사용 가능" 기술만 사용. 렌더로 재검증한 목록은 아님(파일·문서 근거).
> 미구현·미검증은 `[미구현 대기]`·`[미검증]` 로 표시하고 기본 경로에서 뺐다.

## 0. 공통 규칙 (10종 전부)
- **분량**: 8~10컷, 58~60초. 컷 전환 `transition_frames`=10(경제 CNN 표준). 컷 임의 분할 금지.
- **리듬**: 연속 2컷 동일 레이아웃 금지. 차트 컷은 1컷 1포인트(`StoryGenNewsChart`, 축 숫자 없음·값 라벨·출처).
- **음성**: `VoxCPM2 + clean_ref` 아나운서 연결체 1명. 가격·수치는 `number_ko.normalize_tts_text` 한글 읽기. `voice_guard` 로 성우 고정.
- **팩트**: `research_facts.json`(`ai_gateway/fact_check.py`, `studio/fusion/facts.py`) 통과 숫자만 대본·차트에 쓴다. 통과 못 한 수치는 쓰지 않는다. `verified_facts.json` 은 코드 미확인이라 쓰지 않는다.
- **면책**: 투자 권유 문구는 영상 안에 넣지 않고 **고정댓글 전용**. CTA 는 "설명란·고정댓글".
- **자막**: `ai_gateway/kinetic_subs.py`(말하는 어절 강조) + `studio/pipeline/highlight.py`(숫자 색). 한 줄 16자 이내.
- **게이트(전 레시피 필수)**: `tools/layout_safe_gate.py` · `tools/locked_assets_gate.py` · `tools/broll_clean_gate.py` 를 모두 PASS 한 뒤 `ai_gateway/quality_gate.py`. 대본은 `anti_ai_check`.
- **기본 뼈대 부품**(경로는 `studio/fusion/remotion/src/components/`, 이하 `C/`): `StoryGenNewsCnn.tsx`(스킨)·`NewsTicker`·`NewsChiron`·`Headline`·`Anchor`.
- **약칭**: 게이트=`G3`(위 3종). `T2/T3` 는 지시서 용어이나 저장소 문서에서 정의를 찾지 못해 **[정의 미확인]**, 아래 레시피에서는 `NewsPanel`·`CompareTable` 등 실제 파일명으로 대체했다.
- **볼린저**: 차트 코드 없음 → `[미구현 대기]`. R03 은 `NewsDataViz` area 로 대체.

## 1. 한눈에 표

| 코드 | 주제 유형 | 0~3초 훅 공식 | 시각 리듬(기→승→전→결) | 핵심 기술 |
|---|---|---|---|---|
| R01 | 금리·물가 역설 | "금리는 내렸는데 [물가/이자]는 왜 올랐을까" | 앵커→gauge→area→weekly→3D→bar→패널→앵커 | NewsDataViz, OSM 3D, kinetic_subs |
| R02 | 종목 엇갈림 | "[A] 오르는 날, [B] 는 왜 내렸나" | 헤드라인→분할비교→A선→B선→표→앵커 | SplitCompare, GraphLine, CompareTable |
| R03 | 전주·전월 대비 반전 | "지난주와 정반대, 방향이 꺾였다" | 숫자→area→변곡 핀→weekly→타임라인→앵커 | NewsDataViz area/weekly, TimelinePanel |
| R04 | 글로벌→내 계좌 | "[미국/일본] 발 충격, 내 [대출/계좌]에 닿는 날" | 속보→지도 사진→gauge→전후 PIP→계산→앵커 | before_after, NewsStatRow |
| R05 | 정책·예산 큰 숫자 | "[숫자] 가 [배수]로 늘었다" | 빅넘버→기사 하이라이트→막대→비교→앵커 | ArticleHighlight, echartsSsr bar |
| R06 | 환율·여행·체감 물가 | "[N]만원 환전하면 지난달보다 [얼마]" | 계산 숫자→curve/area→카드→실사 사진→앵커 | NewsDataViz curve, real_photo |
| R07 | 부동산·전월세·청약 | "[지역A]이 [지역B]를 추월했다" | 지도 3D→주간 막대→추월 선→표→앵커 | OSM 3D, echartsSsr, CompareTable |
| R08 | AI·빅테크·반도체 | "[기업] 실적 한 줄, 한국 [종목]이 흔들린다" | 실사→스탯 행→다이어그램→밸류체인→앵커 | NewsStatRow, Diagram |
| R09 | 주간 결산·월요일 프리뷰 | "이번 주 끝, 월요일 전에 3가지만" | 요약→체크 1→체크 2→체크 3→앵커 | Rail, TimelinePanel, MarkerSwipe |
| R10 | 오해 vs 팩트 | "[소문] 사실일까? 숫자로 확인" | 소문 카드→기사 하이라이트→출처 차트→판정 | ArticleHighlight, MarkerSwipe, fact_check |

---

## 2. 레시피 상세

각 표의 컷 열: `기`=상황 제시, `승`=전개·근거, `전`=반전·핵심 포인트, `결`=정리·행동(고정댓글 유도).

### R01 금리·물가 역설형 (CNN 8컷)
- **적합한 주제**: 기준금리·국채금리와 물가·대출이자가 반대로 가는 뉴스.
- **훅**: 0~3초 `기사 헤드라인 + 역설 숫자 1개`(예: "금리 인하, 그런데 체감 물가 상승"). kinetic_subs 로 숫자 팝업.
- **컷 배치**

| # | 단계 | 레이아웃 | 기술(파일) |
|---|---|---|---|
| 1 | 기 | 앵커 + 헤드라인 | `Anchor.tsx`, `Headline.tsx`, `NewsChiron.tsx` |
| 2 | 기 | gauge 상승 델타 | `NewsDataViz.tsx`(gauge) |
| 3 | 승 | area 일별 선 + 핀 | `NewsDataViz.tsx`(area) |
| 4 | 승 | 주간 막대 | `NewsDataViz.tsx`(weekly) |
| 5 | 전 | OSM 3D 디오라마(국회·거래소 지역) | `scripts/three3d_osm_city_block_install.py`, `3D_BUILDING_SPEC.md` (여의도만 지원) |
| 6 | 전 | 컷당 1포인트 bar | `echartsSsr.tsx`, `StoryGenNewsChart.tsx` |
| 7 | 결 | 비교 패널(체감 영향) | `NewsPanel.tsx`, `CompareTable.tsx` |
| 8 | 결 | 앵커 요약 + 티커 | `Anchor.tsx`, `NewsTicker.tsx` |
- **게이트**: `G3`. 5번 3D 컷은 locked_assets 로 잠금.

### R02 종목 엇갈림 비교형
- **적합한 주제**: 같은 업종 2종목이 반대로 움직인 날(삼성전자↑ vs SK하이닉스↓ 등).
- **훅**: "[A] 는 오르고 [B] 는 내렸다. 이유는 하나" — 두 숫자를 분할 화면으로 0~3초에 동시 노출.
- **컷 배치(9컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 분할 비교 | `SplitCompare.tsx` |
| 2 | 기 | 헤드라인 + 실사 | `Headline.tsx`, `real_photo.py` |
| 3 | 승 | A 선 드로잉 | `GraphLine.tsx` |
| 4 | 승 | B 선 드로잉 | `GraphLine.tsx` |
| 5 | 승 | 숫자 스탯 행 | `NewsStatRow.tsx` |
| 6 | 전 | 원인 기사 하이라이트 | `ArticleHighlight.tsx` |
| 7 | 전 | 컷당 1포인트 bar(수급·실적) | `StoryGenNewsChart.tsx` |
| 8 | 결 | 비교표 | `CompareTable.tsx` |
| 9 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`. 두 종목 색은 BRAND 상승/하락 색 고정.

### R03 전주·전월 대비 반전 차트형
- **적합한 주제**: 지수·환율·금리가 직전 구간과 방향이 바뀐 뉴스.
- **훅**: "지난주 [+x] → 이번 주 [-y]" 숫자 두 개를 0~3초에 대비.
- **볼린저 밴드**: `[미구현 대기]`. 변곡점은 area 의 핀 + weekly 막대 대비로 표현.
- **컷 배치(8컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 대비 숫자 + 헤드라인 | `Headline.tsx`, `kinetic_subs.py` |
| 2 | 기 | area(전 구간) | `NewsDataViz.tsx` |
| 3 | 승 | weekly 막대 | `NewsDataViz.tsx` |
| 4 | 승 | 타임라인 `[미검증]` 대신 NewsStatRow 사용 가능 | `NewsStatRow.tsx` |
| 5 | 전 | area 변곡 핀(급등/급락 시점) | `NewsDataViz.tsx` |
| 6 | 전 | 형광펜 기사 인용 | `ArticleHighlight.tsx` |
| 7 | 결 | gauge 현재 위치 | `NewsDataViz.tsx` |
| 8 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`.

### R04 글로벌 → 내 계좌/대출 직결형
- **적합한 주제**: 미국·일본 발 금리·정책 충격이 한국 대출·환율·예금에 닿는 뉴스.
- **훅**: "[나라] 한 줄이 내 [대출이자/계좌] 를 바꾼다" + 해외 사진 컷.
- **컷 배치(9컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 속보 띠 + 해외 실사(재무부·NYSE 등) | `NewsChiron.tsx`, `public/news_*` |
| 2 | 기 | 헤드라인 | `Headline.tsx` |
| 3 | 승 | gauge 해외 금리 | `NewsDataViz.tsx` |
| 4 | 승 | 해외→한국 흐름도 | `Diagram.tsx` |
| 5 | 전 | 전후 PIP 빠른 컷(변화 전/후) | `studio/pipeline/before_after.py` |
| 6 | 전 | 내 대출 계산 숫자 | `NewsStatRow.tsx`, `number_ko.py` |
| 7 | 결 | 주간 막대(한국 반응) | `NewsDataViz.tsx` |
| 8 | 결 | 체크 패널 | `NewsPanel.tsx` |
| 9 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`. 해외 사진은 기사별 라이선스 확인(인벤토리 주의사항).

### R05 정책·법안·예산 큰 숫자형
- **적합한 주제**: 국방비·예산·세액처럼 스케일 자체가 뉴스인 건(예: 일본 국방비 54% 증가).
- **훅**: 숫자 1개 풀스크린 + 카운트업. "[숫자]. 이게 한 해 예산입니다".
- **컷 배치(8컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 빅넘버 | `NewsStatRow.tsx`, `kinetic_subs.py` |
| 2 | 기 | 기사 하이라이트 | `ArticleHighlight.tsx` |
| 3 | 승 | 연도별 bar | `echartsSsr.tsx` |
| 4 | 승 | 마커 붓칠 강조 | `MarkerSwipe.tsx` |
| 5 | 전 | 분할 비교(비교 대상국/한국) | `SplitCompare.tsx` |
| 6 | 전 | 실사 컷(장소·시설) | `real_photo.py` |
| 7 | 결 | 비교표 | `CompareTable.tsx` |
| 8 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`. 정치적 단정 표현 금지, 수치 출처 라벨 필수.

### R06 환율·여행·체감 물가형
- **적합한 주제**: 엔화·달러 변동, 여행·장보기 환산.
- **훅**: "[100만 원] 환전하면 지난달보다 [N만 원] 차이" — 계산값부터.
- **컷 배치(8컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 계산 숫자 | `NewsStatRow.tsx`, `number_ko.py` |
| 2 | 기 | 헤드라인 | `Headline.tsx` |
| 3 | 승 | 환율 area | `NewsDataViz.tsx` |
| 4 | 승 | 수익률 curve(보조 지표) | `NewsDataViz.tsx`(curve) |
| 5 | 전 | 현지 실사 + 가격 카드 | `real_photo.py`, `StoryGenNewsChart.tsx` |
| 6 | 전 | 전후 비교 | `before_after.py` |
| 7 | 결 | 팁 패널 | `NewsPanel.tsx` |
| 8 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`. 환율 숫자는 research_facts 통과 값만.

### R07 부동산·전월세·청약 데이터형
- **적합한 주제**: 지역·기간 비교, 추월·역전 포인트가 있는 부동산 통계.
- **훅**: "[지역A] 가 [지역B] 를 처음 앞질렀다".
- **컷 배치(9컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 헤드라인 | `Headline.tsx` |
| 2 | 기 | 지역 3D 디오라마 | OSM 3D 스크립트(여의도만 가능, 타 지역은 `real_photo.py` 사진으로 대체) |
| 3 | 승 | A 지역 선 | `GraphLine.tsx` |
| 4 | 승 | B 지역 선 | `GraphLine.tsx` |
| 5 | 전 | 추월 지점 bar 1포인트 | `StoryGenNewsChart.tsx` |
| 6 | 전 | 주간/월간 막대 | `echartsSsr.tsx` |
| 7 | 결 | 비교표 | `CompareTable.tsx` |
| 8 | 결 | 체크 패널 | `NewsPanel.tsx` |
| 9 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`.

### R08 AI·빅테크·반도체 서사형
- **적합한 주제**: 해외 빅테크 실적·규제가 국내 반도체·부품주에 이어지는 뉴스.
- **훅**: "[기업] 숫자 하나가 한국 [업종] 의 방향을 정한다".
- **컷 배치(9컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 헤드라인 + 실사 | `Headline.tsx`, `public/news_*` |
| 2 | 기 | 실적 숫자 행 | `NewsStatRow.tsx` |
| 3 | 승 | 기사 인용 | `ArticleHighlight.tsx` |
| 4 | 승 | 규제·실적 타임라인 | `TimelinePanel.tsx` `[미검증]` — 대체: `Diagram.tsx` |
| 5 | 전 | 밸류체인 구조도 | `Diagram.tsx` |
| 6 | 전 | 국내 종목 분할 비교 | `SplitCompare.tsx` |
| 7 | 전 | 1포인트 bar | `StoryGenNewsChart.tsx` |
| 8 | 결 | 정리 패널 | `NewsPanel.tsx` |
| 9 | 결 | 앵커 | `Anchor.tsx` |
- **게이트**: `G3`. 종목 추천 표현 금지(면책은 고정댓글).

### R09 주간 결산·월요일 프리뷰형
- **적합한 주제**: 주말 업로드. 지난주 요약 + 다음 주 체크포인트 3개.
- **훅**: "이번 주 끝. 월요일 전에 이 3가지만".
- **컷 배치(10컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 앵커 + 헤드라인 | `Anchor.tsx`, `Headline.tsx` |
| 2 | 기 | 주간 막대 요약 | `NewsDataViz.tsx`(weekly) |
| 3 | 승 | 이번 주 숫자 행 | `NewsStatRow.tsx` |
| 4 | 승 | 이번 주 가장 큰 변동 area | `NewsDataViz.tsx` |
| 5 | 전 | 체크포인트 1 | `Rail.tsx`, `MarkerSwipe.tsx` |
| 6 | 전 | 체크포인트 2 | `NewsPanel.tsx` |
| 7 | 전 | 체크포인트 3 | `ArticleHighlight.tsx` |
| 8 | 전 | 일정 한눈에 | `TimelinePanel.tsx` `[미검증]` — 대체: `CompareTable.tsx` |
| 9 | 결 | 한 줄 정리 | `Headline.tsx` |
| 10 | 결 | 앵커 + 고정댓글 안내 | `Anchor.tsx`, `NewsTicker.tsx` |
- **게이트**: `G3`. 체크포인트는 컷 1개당 1개 고정.

### R10 오해 vs 팩트 반박형
- **적합한 주제**: 퍼진 소문·과장 헤드라인을 공식 수치로 검증.
- **훅**: "[소문], 사실일까? 숫자로 확인했습니다".
- **컷 배치(8컷)**

| # | 단계 | 레이아웃 | 기술 |
|---|---|---|---|
| 1 | 기 | 소문 문장 카드 | `Headline.tsx`, `kinetic_subs.py` |
| 2 | 기 | 기사 인용 하이라이트 | `ArticleHighlight.tsx` |
| 3 | 승 | 출처 원자료 숫자 | `NewsStatRow.tsx` |
| 4 | 승 | 1포인트 bar(공식 통계) | `StoryGenNewsChart.tsx` |
| 5 | 전 | 소문 vs 팩트 분할 | `SplitCompare.tsx` |
| 6 | 전 | 오해 부분 마커 붓칠 | `MarkerSwipe.tsx` |
| 7 | 결 | 판정 패널(맞음/아님/일부) | `NewsPanel.tsx` |
| 8 | 결 | 출처 표기 + 앵커 | `Anchor.tsx`, `NewsTicker.tsx` |
- **게이트**: `G3` + `ai_gateway/claim_check.py` 반증 게이트(실패해도 막지 않음, 결과는 기록). 출처 없는 판정 금지.

---

## 3. 사용·확장 메모
- 레시피는 `docs/specs/364_news_layout.md`·`storyboard_364_fusion_news.json` 형식으로 옮겨 쓰는 템플릿이다. 스토리보드 JSON 변환은 이 문서 범위 밖(후속).
- 미구현 대기: `LayerRevealChart`(구현 시 R01·R03 4~6컷에 편입), 볼린저 차트.
- 전부 파일·문서 근거이며 레시피별 실제 렌더 시험은 하지 않았다.
