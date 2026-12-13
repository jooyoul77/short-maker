# 이슈 키워드 허브 × 통계청 후보 매핑 (#291)

1등 블로거 새 글·Google Trends·떡상 레이더·블로그 발행기 키워드를 0원으로 모아 하나의 이슈 키워드 목록을 만들고,
`#288` 통계청 후보(`data/brief/kostat_candidates.json`)와 매핑해 "지금 이슈 × 공식 수치" 주제 후보를 만든다.
**렌더·TTS·업로드·큐 투입은 없다.** 후보 생성은 #288, 허브는 그 후보에 이슈 키워드를 붙이는 역할만 한다.

## 소스 4개

| 소스 | 무엇을 | 얼마나 | 0원 |
|---|---|---|---|
| naver_blog | `rss.blog.naver.com/<id>.xml` (ranto28·ganet0306·hejdoo) 의 `tag`(없으면 제목 규칙)·category | 최근 `--days`(3)일, 블로그당 `--per-blog`(10)건. tag 2.0 · 제목 일치 +1.0 · category 0.5 | O |
| google_trends | `trends.google.com/trending/rss?geo=KR/US` | 각 10건 내외. 트래픽 `500+`=0.5 … `1만+`=3.0, KR×1.0 · US×0.5. 스포츠·연예·외국어·경제 어휘 없는 검색어는 offtopic | O |
| radar_db | `viral_radar.db` 최근 14일 `searches`·`top_videos` (읽기 전용, `log_search` 호출 없음) | 검색 반복 횟수·viral_score 가중. 소스당 합산 상한 3.0 | O |
| blog_keywords | `output/blog_auto/facts/*_keywords.json` 최신 6개 (선정 1.5·후보 1.0+월간검색수) | `--longtail` 이면 네이버 광고 API → `blog_auto.keywords.rank()` 재사용(키 없으면 건너뜀, `select()` 는 호출 안 함) | O(API 키 있을 때만 선택) |

병합: 키워드 정규화(NFKC·소문자·특수문자 제거, 조사 제거 안 함) → 소스별 합산(상한 적용) → 3소스 이상이면 +1.0. 상위 `--limit`(20)개만 매핑 입력.
매핑 점수: 문자열 포함 ×1.5 · 토큰 전부 포함 ×1.0 · 발표 7일 이내 +1.0 · crisis +0.5 / calm −0.5 · 복수 매칭 +0.5×(n−1). 매칭 0이면 `unmatched_candidates`.
LLM(`kostat_topics.LLMClient`, `--no-llm` 으로 끔)은 상위 5건의 키워드 선별·`why_now` 1줄만 맡는다. 입력에 없는 키워드, 후보 숫자·출처 제목에 없는 숫자가 들어간 응답은 버리고(`llm_number_not_in_source`) `why_crisis` 원문을 쓴다.

## DB (`data/viral_radar.db`, 기존 `videos`·`channels`·`searches` 불변)

| 객체 | 내용 |
|---|---|
| `hub_keywords` | day·source·source_key·keyword·weight … `UNIQUE(source,source_key,keyword,day)` → 같은 날 재실행해도 중복 0 |
| `hub_topics` | day·kostat_id·점수·why_now·numbers … `UNIQUE(day,kostat_id)` |
| `v_hub_keywords_7d` | 최근 7일 키워드별 weight 합·소스 수 |

`python -m studio.radar_db hub-stats` 로 확인. `stats()` 반환 키는 그대로.

## 산출물 (`data/` 는 .gitignore — 커밋 안 됨)

- `data/brief/mapped_topics.json` (`issue_kostat_map_v1`) · `data/brief/mapped_topics.md`
- `data/issue_hub_state.json`(블로그별 마지막 글, 새 글 수 계산) · `output/issue_hub/run_YYYY-MM-DD.log`

## CLI

| 명령 | 설명 |
|---|---|
| `python -m scripts.issue_kostat_mapper` | 수집→매핑→파일+DB |
| `--dry-run` | 파일·DB·state 안 쓰고 요약 JSON 만 |
| `--offline DIR` | `DIR` 의 `naver_<id>.xml`·`trends_KR/US.xml`·`kostat_candidates.json`·`radar_sample.db` 만 사용. 네트워크·LLM·실DB 0 (DB 기록은 `RADAR_DB` 를 지정했을 때만) |
| `--limit N --days N --per-blog N --date YYYY-MM-DD` | 키워드 수·최근 글 일수·블로그당 글 수·기준일 |
| `--no-llm --no-trends --no-db --longtail` | 각 단계 끄기/켜기 |
| `--probe` / `--selftest` | 연결 확인 / 자기검사 |

종료 코드: 0 정상 · 2 인자 오류 · 3 입력 없음(후보 파일 없음·4소스 전부 실패) · 4 파일 저장 실패 · 5 DB 오류.
`run_kostat_topics.bat` 는 인자 없이 돌 때만 끝에서 `run_issue_kostat_mapper.bat` 를 따라 부른다.

## 픽스처 갱신

`tests/fixtures/issue_hub/` — RSS 는 `curl` 로 받은 실응답(블로그는 앞 4건만 남김), `kostat_candidates.json` 은 실제 후보 복사,
`radar_sample.db` 는 `RADAR_DB` 를 임시 경로로 지정해 `studio.radar_db` 로 만든 소형 DB(`.db` 라 `git add -f`). 테스트 `--date 2026-12-14` 고정.

## 알려진 한계

블로거 키워드(종목·브랜드명)와 통계청 후보 제목(거시 지표)은 어휘가 잘 안 겹쳐서 기본 설정에선 매칭이 적다(실측 2026-12-14: 상위 20개 0건, `--limit 100 --days 7` 1건). 조사 제거·동의어 사전은 오탐 위험 때문에 넣지 않았다.

스케줄은 아직 없음 — 필요하면 나중에 `install_kostat_topics_task.ps1` 처럼 별도 승인 후 등록.
