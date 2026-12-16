# #366 G5 밀도 보강 보고

- C2 5.6초 3칸을 크림 면(수치 카드·하이라이트 밴드·차트 면)으로 채워 G5 최소칸 9.3% → **19.2%**(기준 18%) 통과.
- 게이트 12/13 PASS, G3 만 FAIL(TTS 문장 사이 쉼 — 영상 결함 아님). G12·G13 회귀 없음.
- `render.py` 기본 `--concurrency` 를 `50%` 로 수리, 옵션 없이 렌더 성공(6x).

시작 HEAD 926a71f → 작업 후 HEAD 는 커밋 시 git log 참조.

## 바꾼 것
| 파일 | 내용 |
|---|---|
| docs/specs/storyboard_364_fusion_news.json | C2 ctx_note 크림 bg·남색 글자, stat_row 추가, copy_all 3개 |
| components/NewsStatRow.tsx | 신규, 크림 수치 카드 3장 |
| FusionVideo.tsx | 노트 밴드 배경, stat_row 렌더 |
| components/GraphLine.tsx | 선 아래 면 채움(polygon, 알파 0.13) |
| studio/fusion/render.py | concurrency 기본 50% |
| tests/test_fusion_news_layout.py | test_15~18 추가(18 passed) |

## G1~G13
G1·G2·G4·G5·G6~G13 PASS / G3 FAIL(TTS 쉼). G4 움직임 1.0·최장 정지 0s. G12 d30_31 1.58·d30_32 1.92, G13 크롭 0.023/0.048.

### G5 12칸 (%)
| 시각 | r1 | r2 | r3 | 최소 |
|---|---|---|---|---|
| 2.0s | 74.1/70.9/73.5/99.8 | 50.4/62.5/61.1/57.1 | 74.2/67.9/71.9/49.3 | 49.3 |
| 5.6s | 89.5/36.8/79.4/64.9 | 99.1/44.8/37.3/55.3 | 75.2/42.8/19.2/24.6 | 19.2 |
| 10.9s | 60.7/59.6/64.1/61.2 | 39.5/20.9/23.6/74.3 | 100/93.2/92.6/93.0 | 20.9 |
| 16.8s | 63.0/59.2/58.3/61.9 | 41.5/31.9/34.0/48.4 | 28.1/28.9/23.1/33.9 | 23.1 |

## 4-zero
white_sweep 0 · number_rolling 0 · still_over_2s 0 · sync_offset 0.0

## 남은 일
- G3(TTS 쉼) 는 음성 쪽 이슈. step_light 는 범위 밖.

RESULT: {"ok":true,"frames":569,"gates":"12/13","fail":["G3"],"density":{"min_cell_pct":19.2},"jitter":{"g12":true,"g13":true},"motion":{"moved_pairs_pct":100,"longest_still_s":0},"drive":"director_compare_366","fill_impl":"claude","cost_usd":0,"turns":0}
