# spec_368 — 뉴스 화면 구성 블록 4종 (설계)

공통: 컴포넌트는 `studio/fusion/remotion/src/components/*.tsx`. `util.ts` 의 `el/mo/prog/lin/abs/FONT/hasEl` 사용. 색은 `sk`(= `skin(props)` 토큰) 우선. 흔들기·주기 깜빡임·`Math.sin`·`% 2`·sweep/scanline/flash/flare/grain/shake 금지, 보간은 단조 증가만. 새 요소의 움직임은 458f 전에 끝낸다(G13).
실데이터는 2점뿐(12·07=816.28, 12·11=822.26, 출처 이데일리). 축·눈금·축 숫자 없음.

## RealChartPanel — `{cut, frame, sk}` · `el(cut,"graph_card")`
- rect [1040,180,820,470]. series min/max 를 위 80px·아래 110px 여백으로 정규화, x 는 좌우 120px 여백 균등.
- `graph_draw` 진행률 p 로 polyline `strokeDasharray=L`, `strokeDashoffset=L*(1-p)`; 아래 polygon 면 `rgba(243,234,214,0.13)` 도 p 로 채움.
- 핀: `pin_pop.frames[k]`~+ramp 에서 scale 0.82→1, opacity 0→1. 원 r=12, `dy` 만큼 띄움, 텍스트 44px #fff 외곽 6px. low=`sk.panel_accent`, high=#f6cf55.
- 출처 배지: 카드 우하단, 24~26px `sk.panel_sub`, 왼쪽 4px #e0261c 세로선, `note_rise` 로 페이드.
- 카드 배경 `rgba(${sk.panel_rgb},0.5)`, 테두리 `sk.panel_stroke`, radius `sk.panel_radius`.

## ArticleHighlight — `{cut, frame, sk}` · `el(cut,"article")`
- 컨테이너 rect, overflow hidden, radius `sk.panel_radius`, border 3px `el.rule`, 배경 `el.paper`, `article_in` 으로 opacity 0→1·translateX -26→0.
- 내부 페이지 892×668: 상단 밴드 h104(`el.band`, 아래 6px `el.rule`; masthead 44px bold 흰색 좌32·y26, meta 26px #c9d6e6 우32), 헤드라인 2줄 y128/192 54px bold lh62 좌우40, 본문 paras 30px lh46 문단 간격12(`paras[0]` 은 3조각을 한 줄로, 포커스 조각만 형광펜), 하단 y612 6px #d9cdb4 선·y626 `출처: 이데일리 · 원·엔 재정환율` 22px `el.muted`.
- 줌 `z = zoom[0]+(zoom[1]-zoom[0])*prog(article_zoom)`, ox=446, oy=322, `transform: scale(z) translate((446-ox)/z px,(334-oy)/z px)`, transformOrigin `ox oy`.
- 형광펜: 포커스 span relative + 절대 div(`el.hl`, opacity .62, height .6em, top .3em, left/right -4px, scaleX(prog(hl_swipe)), origin left, zIndex -1).

## SplitCompare — `{cut, frame, sk, pal}` · table/row1/row2/vs_divider/delta_pill/underline/rise_line
- 카드 2장: row1.rect/row2.rect, 크림 #f3ead6, radius 14, border 3px (좌 #e0261c / 우 #f6cf55). 태그 180×56 32px bold(좌 빨강/흰, 우 골드/검정). chip 34px #3b4452, value 96px bold #0f1723, note 30px #3b4452.
- 등장: 좌 `row_highlight` translateX -60→0, 우 `split_in` +60→0 (opacity 동반, 단조).
- `vs_divider` 4px #e0261c, opacity 는 row_highlight. delta_pill·underline·rise_line·bar_grow 는 CompareTable 코드 그대로.

## TimelinePanel — `{cut, frame, sk, pal, fs}` · chain/defense_line/chart_note
- 축 y=466, x0→x1, 6px `rgba(243,234,214,0.35)`, 구간은 `node_light` 순차 채움. 노드 r=52, 점등 전 `rgba(243,234,214,0.16)`, 후 #f3ead6 + `sk.panel_accent` 6px, 번호 60px #0f1723. 라벨 40px bold(점등 전 opacity .35), 위 칩 200폭 30px `sk.rail_past_bg`. 마지막 `?` 노드는 `qmark_pop` 스케일(0.88→1.06→1.0). defense_line·chart_note 는 Diagram.tsx 코드 그대로. 점등은 458f 에 끝, 펄스 금지.

## 배선 — FusionVideo.tsx
hasEl 가드 + kind 분기(`real_chart`/`split_compare`/`timeline`)로 조건부 교체, 구 컴포넌트 유지.
