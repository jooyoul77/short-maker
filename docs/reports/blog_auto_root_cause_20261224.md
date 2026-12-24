# blog_auto 전 구간 원인 진단 (2026-12-24, 코드 수정·발행 없음)

## 결론 한 줄
두 글은 **dry-run(미발행)** 이고, 같은 `김장양념추천`이 뽑힌 이유는 **중복 방지가 "발행 장부(ledger.jsonl)"만 보는데 dry-run 은 거기 안 남기 때문**. 데이터는 "뉴스 헤드라인 RSS + 네이버 상위글 목차"뿐이라 비교표·1차 출처가 사실상 없다.

## 1. 주제/키워드 선정
- 파일: `blog_auto/keywords.py` `select()` → `output/blog_auto/facts/2026-12-24_{slot}_keywords.json`.
- 두 슬롯 모두 시드 `[가스요금, 한파, 김장, 지원금]`(`slots.issue_seeds`, `INFO_SLOTS=("naver_1030","blogger_0800")` 공용) → 네이버 검색광고 연관어 8개 후보가 **완전히 동일**(점수 전부 6, 동점) → 첫 번째 `김장양념추천`(월 170) 선택.
- 중복 방지 구멍: `used`(최근 40행)·`recent_topics`(7일 토큰)가 `ledger.read()` 만 본다. ledger.jsonl 은 15행, `김장` 0건(발행 건만 기록, dry-run·review_failed 는 `runs.jsonl` 에만). 그래서 12-23 에 `김장양념추천`으로 4번 돌았어도(review_failed/seo_gate_failed) 12-24 에 또 뽑힘.
- 채널 필터 누락: `blogger_0800` 은 kind=`econ`(글로벌 경제·시장)인데 네이버 정보글 슬롯과 같은 이슈 시드를 씀 → 경제 블로그에 김장.
- 선정 근거는 후보 점수(월검색수·경쟁도·이슈 토큰 가산)뿐. "왜 이 주제인지" 설명이 리포트에 안 남는다.

## 2. 데이터 수집(facts)
- 두 `facts.json` 의 `source: "rss"`: Google News RSS 헤드라인 8줄(새우젓 가격 브런치글, 홍윤화 김장, 지자체 김장나눔 행사 등)이 `summary`. `sources` 는 news.google.com 리디렉트 URL.
- 네이버 슬롯만 `ref`(네이버 상위 블로그 제목·소제목)가 있고 `crowded:false`. 블로거 슬롯은 ref 없음(2.9KB).
- 공식 통계·가격표·실측 비교 없음. `fact_used` 의 `basis:"official"` 은 **블로그/뉴스 제목 조각**(예 "새우젓 2kg", "배추 10kg 김장")에 붙은 라벨이라 실제로는 공식 자료가 아님. naver 의 "8kg vs 7~7.5kg 양념"은 상위 블로그(여수 이노집) 소제목에서 온 것 → **경쟁 블로그 내용 재가공**.
- 헤드라인이 행사·봉사 뉴스라서 본문이 "자료 수집" 소제목 아래 뉴스 나열로 흘렀다(blogger 초안 도입 소제목이 "## 키워드·주제 선정", "## 자료 수집" — 작업 메모가 본문에 새어 나옴).
- 본문은 `exaone`(로컬) 이 생성. 외부 검색 없이 위 RSS/ref 텍스트만 입력으로 씀.

## 3. 초안 파일 (`output/blog_auto/drafts/`, `blog_drafts/` 가 아님)
- `20261224_blogger_0800/`: blogger.html 7.5K, draft.json 10.3K, facts.json 2.9K, cover.jpg 46.9K, scene_1 32.3K, scene_2 61.0K, table_compare.png 22.2K, body.gif 400K. manuscript.md 없음(HTML).
- `20261224_naver_1030/`: manuscript.md 4.0K, draft.json 5.7K, facts.json 5.4K, cover.jpg 56.2K, scene_1~4(57.6/52.8/78.7/37.0K), table_compare.png 17.9K, body.gif 472K.
- 보고서: `rendered/blog_auto/20261224_{slot}_report.json`, 로그 `output/blog_auto/logs/`.
- `blog_drafts/20261224_*` 는 없음(그 폴더는 12-17 이후 안 쓰임). `warnings: real_photos_missing, cover_typo_fallback` → 실사진 없음, 표지 글자 폴백.

## 4. 게이트 상태
- 정상: `mode=dry`, `circuit=safe` → **실제 발행 0건**(url 비어 있음). 숫자 검증 `unverified_numbers=[]`, 링크 0.
- 구멍 A: blogger 로컬 검수 verdict=`revise`(F-002 제목, F-005 비교표, F-006 태그 5개, F-041 분량, M-003 첫문단 주제) 인데 state=`dry_run`, error_code 빈 값 → **revise 가 통과로 처리**. 12-23 에는 같은 건이 review_failed 였음.
- 구멍 B: naver 는 키워드 반복 0회(CHK-KWREP 경고뿐, 제목에만 키워드)인데 검수 `pass`; SEO 75점이지만 `seo_gate=pass`(소제목 0개·긴 문단 5개 위반이 있어도 통과).
- 구멍 C: 두 슬롯이 같은 키워드를 쓰는 것을 막는 슬롯 간 중복 검사 없음.
- 원천 필터: 금지어·월검색수·경쟁도만 거름. 출처 신뢰도 필터(블로그/뉴스 제목을 official 로 인정)는 없음.
- 푸시 차단(.git 1.6G)은 이 파이프라인과 무관한 원격 확인 문제.

## 5. 1줄 수정 제안 (승인 후)
1. `keywords.select()` 의 `rows = ledger.read()` → `ledger.read() + runs.jsonl` 의 dry_run/review_failed 행까지 합쳐 `used`·`recent_topics` 에 반영.
2. `keywords.select()` 에 같은 날 다른 슬롯의 `*_keywords.json` 선정 키워드를 `used` 에 추가.
3. `slots.py` 의 `blogger_0800`(econ)에 INFO 시드 대신 경제 시드 사용(INFO_SLOTS 에서 분리).
4. `run.py` 에서 로컬 검수 verdict `revise` 이면 state 를 `review_failed` 로 종료.
5. `facts.py` 에서 RSS/ref 출처의 `basis` 를 `official` 대신 `news`/`blog` 로 표기하고 official 이 0이면 `facts_thin`(BLOG_PARITY 기본 ON).
6. `draft.py` 프롬프트에 "작업 소제목(키워드·주제 선정/자료 수집) 본문 금지" 한 줄 추가 + SEO N05(소제목 0개)를 pass 불가 조건으로.
