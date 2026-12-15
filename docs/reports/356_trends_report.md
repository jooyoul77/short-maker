# #356 trendspyg 연동 — 한국 트렌드 아카이브 + 빈집 점수 레이더

- 한국 구글 급상승 RSS 10건을 `data/trends_archive.db` 에 쌓고, 수요−공급 '빈집 점수' CLI(`studio/tools/trend_keywords.py`)를 만들었다.
- 테스트 7개·selftest 모두 통과. Explore 호출 0회, 유튜브 API 0회.
- 오늘은 `viral_radar.db` 에 경쟁 기록이 없어 10개 전부 '경쟁 미확인'이다. 점수는 수요만 반영된다.

## 6필드
1. HEAD: 시작 `0670f6d` · 끝 `0670f6d`(커밋은 워커 몫, 미커밋)
2. 파일: `studio/tools/trend_keywords.py`(신규) · `tests/test_trend_keywords_356.py`(신규) · `studio/tools/LICENSES.md`(+1줄) · 이 보고서 · `data/trends_archive.db`(런타임, 커밋 금지)
3. 게이트: 아래 표
4. 오늘 KR 상위 10: 아래 표
5. 레이트리밋 없음 · 경쟁 미확인 10/10 · Explore 0회
6. RESULT 맨 아래

## 게이트
| G | 결과 |
|---|---|
| G1 | PASS — fetch rc 0, 10행, fetched_at 2026-12-15T15:26:40Z |
| G2 | PASS — score rc 0, 10행 표(수요·공급·빈집·경쟁출처) |
| G3 | PASS — pytest 7 passed |
| G4 | PASS — `--selftest` rc 0, 네트워크 0 |
| G5 | PASS — LICENSES.md 에 trendspyg(MIT) 추가 |
| G6 | PASS — 아래 표 + 경쟁 미확인 10 + Explore 0회 |

## 오늘 KR 상위 10 (빈집 desc)
| 키워드 | 수요 | 공급 | 빈집 | 경쟁수 | 출처 | volume_min | rank |
|---|---|---|---|---|---|---|---|
| 내일 날씨 | 57.5 | 0 | 57.5 | - | none | 200000 | 9 |
| ppi | 0 | 0 | 0 | - | none | 200 | 6 |
| 강제 징수 | 0 | 0 | 0 | - | none | 1000 | 10 |
| 김도현 | 0 | 0 | 0 | - | none | 200 | 4 |
| 김희애 | 0 | 0 | 0 | - | none | 200 | 5 |
| 리사 | 0 | 0 | 0 | - | none | 200 | 1 |
| 유럽 | 0 | 0 | 0 | - | none | 1000 | 7 |
| 이마트 트레이더스 | 0 | 0 | 0 | - | none | 200 | 8 |
| 재판 | 0 | 0 | 0 | - | none | 200 | 2 |
| 전청조 | 0 | 0 | 0 | - | none | 200 | 3 |

## 관찰
- RSS 의 `volume_min` 이 200~1000 으로 낮다. 식이 1천 미만을 0점으로 자르므로 거의 전부 수요 0이 된다. 이 식은 지시대로 바꾸지 않았다.
- 급상승 상위는 연예·사건이 대부분이라 쇼츠 소재로는 약하다. 검색량이 큰 생활·금융 키워드를 따로 넣어야 한다.
- `volume_min` 이 있으면 rank 폴백이 쓰이지 않는다. 수요 식의 하한(1000)은 다음 작업에서 재검토할 만하다.

## 다음에 할 일
- `#357`: `숫자로 읽는 세상` 주제 선정에 `top` 연결.
- `watch_google_trends_rss` 상시 감시를 스케줄러에 붙이기.
- `score --ensure-competition`(최대 3키워드)으로 경쟁 채우기.
- Explore(`gprop=youtube`)는 쿨다운 규칙 아래 1회 시험.

RESULT {"ok":true,"rows":10,"top1":"내일 날씨","explore_calls":0}
