# #367/#367b 도입 수치 박스 확대 + theme 스킨 분리 + news_studio 렌더 — 보고

1. C1 `816.28원` 금색 카드·`최저` 배지 확대 + `theme: info|news_studio` 스킨 분리 완료(기본 `info`).
2. `news_studio` G5 18% 통과: 1차(0.30/160px, scrim 0.06)는 17.1% FAIL → 사다리(그라데이션 제거, scrim 0.04)로 **18.0%** PASS → 렌더 1회, QA **12/13**(G3만 FAIL=재사용 TTS 쉼, 영상 결함 아님).
3. mp4 5.3MB·18.97초·569f·2.34Mbps, 드라이브 `G:\내 드라이브\shorts-queue\director_compare_367` 업로드, 푸시 완료.

시작 HEAD `17cf2ce`(`5b98123` 포함) · 끝 HEAD: 푸시 커밋 참고 · pytest 24 PASS · `tsc` 0줄 · 렌더 1회(재시도 0)

## 바꾼 토큰(`style.skins.news_studio`, 이 두 값만)
| 토큰 | 이전 | 1차(지시값) | 최종(사다리) |
|---|---|---|---|
| top_gradient | 0.80/300px | 0.30/160px | `""`(없음) |
| scrim_extra | 0.10 | 0.06 | 0.04 |
`info` 스킨·좌표·facts/format/audio·테스트 변경 0. G5 기준(18)은 그대로.

## G5 12칸(스틸 사전검사, 최소칸 %)
| 시각 | info | news_studio(1차) | news_studio(최종) |
|---|---|---|---|
| f30 | 36.4 | 45.7 | 44.3 |
| f60 | 41.4 | 50.4 | 50.4 |
| f168 | 19.2(r3c3) | **17.1**(r3c3) | 18.0(r3c3) |
| f327 | 20.2 | 20.2 | 20.2 |
| f340 | 20.8 | 20.8 | 20.8 |
| f500 | 21.6 | 22.1 | 23.6 |
| f504 | 21.6 | 22.2 | 23.7 |
최악: info 19.2 PASS · news(최종) 18.0 PASS(여유 작음, 병목 칸은 하단 r3c3 — 상단 그라데이션과 무관).
렌더본 QA(2.0/5.6/10.9/16.8s): 칸 최소 50.6 / 23.2 / 20.9 / 26.8 → `min_cell_pct` **20.9**.

## G1~G13 (`qa_367_news.json`, 12/13)
G1·2·4·5·6·7·8·10·11·12·13 PASS, G9 PASS(스틸 3쌍 일치). **G3 FAIL**: silence 1(재사용 TTS 문장 사이 쉼, 영상 결함 아님). G12 d30_31 1.51·d500_501 1.53, G13 crop 0.023/0.047.
참고: 사다리 적용 뒤 f31·f32·f501·f502·`_b` 스틸을 재생성하기 전 QA 는 G9·G12 FAIL(낡은 스틸 때문)이었고 재생성 후 PASS.

## 4-zero
white_sweep 0 · number_rolling 0 · still_over_2s 0 · sync_offset 0.0. 새 숫자·팩트 0. Whisper: 816·822·19 확인.

## 드라이브
`G:\내 드라이브\shorts-queue\director_compare_367\`(mp4·비교이미지·QA·스토리보드·props·ack·스틸). 비교이미지 2.27MB.

RESULT: {"ok":true,"theme_default":"info","themes":["info","news_studio"],"frames":569,"gates":"12/13","fail":["G3"],"density":{"info_min_cell_pct":19.2,"news_min_cell_pct":20.9},"skin_tweak":{"top_gradient":"\"\" (ladder; 0.30/160px gave 17.1%)","scrim_extra":0.04},"render_count":1,"drive":"director_compare_367","head":"<push sha>"}
