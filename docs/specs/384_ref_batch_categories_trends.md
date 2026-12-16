# #384 ref_batch 3채널·해외 카테고리 선별 + 오늘 뜨는 키워드

작성: 클로드(설계·테스트 계약만). 구현은 `studio.fallback_coder` 무료 체인. 원본 계약은 지시서 #384 §2-C·§3·§4·부록 A/B.

## 1 목적·범위
기존 동작(전역 후보 선별·3축 분석·요약 md) 유지 + 5개 변경: 카테고리 정본 / 레이더 15키워드 / 카테고리 선별 / 급상승 키워드 / 요약 카테고리 포맷.

## 2 함수 계약 (변경 전/후)
| 대상 | 변경 |
|---|---|
| `candidates` `pick` `run_batch` `_facts` `_timeline_rows` | **불변** (374 테스트가 반환 키 집합을 정확 비교) |
| `select_targets` | `category=None, cats=None` 추가. None/`all` 이면 기존 경로 |
| `render_summary` | `trends=None, cats=None, cat_map=None` 추가. 모두 None 이면 종전과 동일 |
| `main` | `--category` `--per-category` `--no-trends` `--categories-file` 추가. 대상 선택은 계속 `select_targets` 호출 |
| 신규 `ref_batch` | `load_categories` `_norm_kw` `category_candidates` `load_category_map` `save_category_map` `trends_section` |
| 신규 `ref_trends` | `http_get` `parse_suggest` `parse_trends` `suggest` `trends` `classify` `collect` `main` |

## 3 상수·경로
`CATEGORIES_PATH=config/ref_categories.json` · `CATEGORY_MAP_PATH=data/ref_batch/ref_category_map.json` · `DEFAULT_PER_CATEGORY=1` · `TRENDS_TOP_N=5` · `ref_trends.CACHE_PATH=data/ref_batch/ref_trends_cache.json` · `CACHE_HOURS=6` · `TIMEOUT=5.0`.

## 4 카테고리 정본
`config/ref_categories.json` (부록 A). 3채널(econ·living·lofi) × 키워드 15개(KR/US/JP) + seeds + lexicon.

## 5 레이더 연동
`config/radar_targets.json` 15키워드 승격(부록 B). 쿼터 15×100=1,500 units, `max_keywords=15`, `max_units_per_run=1800`. `radar_batch` 는 config options 를 우선하므로 무수정. 키워드 표기는 정본과 글자 그대로 일치(`raw_json LIKE` 필터).

## 6 카테고리 선별
키워드별 `top(keyword=…)` → 병합 → `video_id` 중복 제거 → `(viral_score, views)` 내림차순 → 기존 `pick`(조회·길이·기분석 필터). `all` = 3채널 각 1건, `--limit` 이 총 상한.

## 7 급상승 키워드
유튜브 자동완성(`suggestqueries.google.com`) + 구글 트렌드 RSS(KR/US/JP). 타임아웃 5초, 6시간 캐시, lexicon 매칭. 모든 실패는 `[]`/빈 payload — 예외 전파 금지. dry-run·`--no-trends` 는 호출 0회.

## 8 요약 md
헤더 3줄 → `## 오늘 뜨는 키워드`(3열 표) → 카테고리 섹션 `## {title} ({n}건)` + `### i.` 레코드(5열 표 그대로). `cat_map` 에 없는 레코드는 `## 기타`.

## 9 검토 결과
(턴 9에 채움)

## 10 위험
①`candidates()` 키 불변 ②main 은 `select_targets` 유지 ③코더 `edit` old 불일치 → read 후 정확 복사 ④트렌드 실패가 배치를 죽이지 않게 ⑤`raw_json` 키워드 표기 불일치 시 0건 → dry-run 으로 확인.
