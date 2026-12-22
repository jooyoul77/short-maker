# 06:30 통합 토픽 레이더 — 수집 범주 확장 설계서 (1장)

작성 2026-12-23 · 코드 변경 없음(설계만) · 요청 주열님 #92026

## 0. 한 줄 요약
매일 06:30 기존 수집기가 **0원 소스 4축**에서 후보를 모아 `gemini-3.5-flash-lite` **1회 호출**로 정리하고, `data/topics/topics_YYYYMMDD.json` **1장**만 남긴다. 경제 쇼츠(07:30)·블로그(08:15/11:00)·주간 롱폼·리빙픽은 이 파일만 읽는다. 신규 데몬·DB 없음.

기존 자산(재사용): `studio/ref_trends.py`(Google Trends RSS·자동완성, 캐시 포함), `scripts/collect_raw_and_brief.py`(Gemini 호출·키 로딩·`gemini-3.5-flash-lite` 기본값), `output/keywords_*.json`(네이버 검색광고 키워드), `studio/longform_radar.py`(유튜브 롱폼).

## 1. 수집 범주 4축 (무료·공식/오픈 소스만)

| 축 | 주제 | 소스 (키 필요 여부) | 막힘 위험 |
|---|---|---|---|
| ① 미국발·글로벌 위기·방산 | 금리·부채·관세·달러·방산 계약 | Google News RSS(`news.google.com/rss/search?q=…&hl=en-US&gl=US`, 키 없음) · BBC Business RSS(`feeds.bbci.co.uk/news/business/rss.xml`) · Defense News RSS · 미 국방부 보도자료 RSS(war.gov/defense.gov) · FRED/BLS 공개 RSS · GDELT DOC 2.0 API(키 없음) · HN Algolia(`hn.algolia.com/api/v1/search?tags=front_page`) | 낮음 |
| ② 해외 시위·아시아 이슈 | 프랑스·인니·일본·대만·인도 파업·시위·환율·정책 | Google News RSS 국가별(`gl=FR/ID/JP/TW/IN`, 현지 언어 `hl`) · NHK World RSS · Focus Taiwan(CNA) RSS · The Hindu RSS · DW RSS · Al Jazeera RSS · GDELT(국가 필터) | 낮음 |
| ③ 국내 생활경제·부동산·정책 | 금리·전월세·세금·보조금·물가 | 정책브리핑 RSS(korea.kr) · 연합뉴스 경제 RSS(`yna.co.kr/rss/economy.xml`) · 한국은행·국토부·기재부 보도자료 RSS · Google Trends KR(`ref_trends.trends("KR")`) · 네이버 데이터랩 검색어트렌드 API(무료 키, 일 1,000회) · 기존 `keywords_*.json`(검색량) | 낮음. 데이터랩은 키 필요(네이버 개발자센터 무료) |
| ④ 해외 떡상 아이템·쿠팡/리빙픽 실수요 | 해외에서 뜨는 생활용품, 한국 검색 수요 | Google Trends RSS US/JP(`trends.google.com/trending/rss?geo=US`) · HN Algolia(Show HN·제품) · 유튜브 공식 RSS(`youtube.com/feeds/videos.xml?channel_id=` 리뷰·언박싱 채널 20개 고정) · YouTube Data API `videos.list chart=mostPopular`(무료 쿼터, 이미 사용 중인 키) · 네이버 데이터랩 쇼핑인사이트 API(분야별 클릭 추이, 같은 무료 키) · 네이버 검색광고 키워드도구(`keywords_*.json`) · Reddit **RSS**(`reddit.com/r/BuyItForLife/top/.rss?t=day`, 하루 1~2회·UA 지정) | 중간(Reddit만) |

원칙: ④의 "수요 근거"는 해외 신호(Trends·HN·유튜브) **+** 국내 검색량(데이터랩·검색광고) 2개가 같이 있을 때만 `demand_score` 를 높게 준다. 해외 신호만 있으면 `living` 적합도를 낮춘다.

## 2. 막히는 소스 — 제외 목록
| 소스 | 이유 | 대체 |
|---|---|---|
| 쿠팡 베스트·랭킹 페이지 | 봇 차단·약관 위반 소지 | 데이터랩 쇼핑인사이트 + 검색광고 키워드 |
| Amazon Best Sellers RSS | 공식 RSS 중단, 페이지는 봇 차단 | Google Trends US + Reddit RSS + HN |
| Reddit `.json` 대량 호출 | 비인증 429/403 잦음 | `.rss` 하루 1~2회만, 실패 시 건너뜀 |
| 유튜브 Trending 웹페이지 | 공식 제공 없음(스크래핑) | `videos.list chart=mostPopular`(공식) 또는 채널 RSS |
| Reuters·WSJ·Bloomberg RSS | 중단·유료 | Google News RSS·BBC·GDELT |
| 네이버 뉴스·카페 크롤링 | 약관·차단 | 정책브리핑·연합뉴스 RSS |
| X(트위터)·인스타 트렌드 | 유료 API/차단 | 사용 안 함 |
| 구글 트렌드 비공식 pytrends | 429 빈번 | 공식 RSS(`ref_trends` 방식)만 |

도입 전 소스별 1회 `curl -I` 로 200 확인 → 실패 소스는 `sources_failed` 에 기록하고 계속 진행(한 소스가 죽어도 파일은 나온다).

## 3. `topics_YYYYMMDD.json` 최소 스키마
저장 위치 `data/topics/topics_YYYYMMDD.json`, UTF-8(BOM 없음).

```json
{
  "date": "2026-12-23",
  "generated_at": "06:34",
  "model": "gemini-3.5-flash-lite",
  "sources_failed": ["reddit_rss"],
  "topics": [
    {
      "id": "t001",
      "title": "프랑스 연금 파업 3주째, 유럽 물류 마비",
      "category": "overseas_protest",
      "axis": 2,
      "sources": [{"name": "google_news_fr", "url": "https://…"}],
      "demand": {"signal": "Google Trends FR 상위 + 뉴스 14건", "score": 0.78},
      "fit": {"shorts": 3, "blog": 2, "longform": 3, "living": 0},
      "keywords_kr": ["프랑스 파업", "유럽 물류"],
      "freshness_h": 12
    }
  ]
}
```
- `category`: `us_crisis` | `defense` | `overseas_protest` | `asia_issue` | `kr_lifeecon` | `kr_realestate` | `kr_policy` | `trend_item` | `coupang_demand`
- `fit`: 0~3 점수(0=부적합). 소비처 매핑 — 경제 쇼츠=`shorts`, 블로그=`blog`, 주간 롱폼=`longform`, 리빙픽=`living`.
- 소비처는 자기 점수 상위 N개만 읽는다(예: 경제 쇼츠 `fit.shorts>=2` 상위 3개). 파일 하나, 필드 7개 이내.

## 4. 최소 구현 순서 (3단계)
1. **수집 어댑터 1개 파일** — `studio/topic_sources.py`(신규, 표준 라이브러리 `urllib`+`xml`). 소스 표(§1)를 `SOURCES = [{axis, name, url, parser}]` 리스트로만 선언. `ref_trends.http_get`·`trends()` 재사용. 소스당 timeout 10초·실패 시 `sources_failed` 에 추가 후 계속. 제목·링크·발행시각만 뽑아 축당 최대 30건. 먼저 4축 수집만 `--dry-run` 으로 확인.
2. **Gemini 1회 호출로 정리** — `collect_raw_and_brief.py` 의 `gemini_key`·모델 폴백(`gemini-3.5-flash-lite`)을 그대로 쓴다. 입력은 후보 약 120건(제목·출처만), 프롬프트는 "중복 병합 → 위 스키마 JSON 15~25개, `fit` 0~3 채점, 수요 근거는 입력에 있는 사실만" 한 번. 키 없음·실패 시 LLM 없이 축별 상위 5건씩 규칙 점수로 대체해 파일은 항상 생성. 네이버 데이터랩·`keywords_*.json` 수치는 호출 전 후보에 `search_total` 로 붙인다(LLM이 수치를 지어내지 않게).
3. **06:30 스케줄 + 소비처 연결** — 작업 스케줄러에 `topic-radar-0630`(`python -m studio.topic_radar`) 등록, 결과를 `topics_YYYYMMDD.json` 로 저장하고 CLAUDE 규칙대로 `D:` 에만 기록. 소비처는 각 호출부에서 "오늘 파일 있으면 읽고, 없으면 기존 경로 유지" 한 줄만 추가(07:30 경제 쇼츠 → 08:15 블로그 → 주간 롱폼 → 리빙픽 순). 테스트는 `tests/test_topic_radar.py`(파서 3종·스키마 검증·소스 실패 시 파일 생성), 구현 코드는 `python -m studio.fallback_coder` 로 생성.

## 5. 비용·한계
- 추가 비용 0원: RSS/공개 API + Gemini 무료 티어 1회/일(입력 약 8~10K 토큰).
- 발행은 별개: 이 파일은 **후보**일 뿐이고 외부 공개 발행은 기존대로 1탭 컨펌.
- 시위·위기 소재는 출처 2건 이상 교차될 때만 `score>=0.6` 부여(오보 방지).

## 6. ref_pipeline 노이즈 필터 + 검색어 세분화 (2026-12-23 실수집 근거)
- 새벽 04:39 수집분에서 잡힌 노이즈: 광고(`日経電子版 … 編15秒`, `作業用bgm 広告なし`), 동일 제목 복붙(`Cool gadgets! … P-1026` 3건 이상), 비한국·비영어·비일본 스크립트 스팸.
- 필터 `studio/ref_noise.py`(순수 함수): `noise_reason`(광고 단어·`N초 편/CM`·키릴/아랍/태국 등 글자 30%↑), `norm_title`(기호·이모지·끝 일련번호 제거 후 8자↑ 동일 제목은 첫 건만).
- 적용: `ref_trends.collect`(급상승 키워드), `ref_batch.pick`(레퍼런스 영상 선별). 06:30 토픽 레이더(`studio/topic_sources.py`)도 제목 후보에 `ref_noise.noise_reason` 을 그대로 호출한다.
- 한계: 라틴 문자 스팸(스페인어 등)은 글자 체계로 못 거른다 → 후속으로 언어 감지 필요.
- 검색어 세분화(`config/ref_categories.json` 의 `refine_keywords`, 자동완성 시드로만 사용·radar_targets 쿼터 불변): econ `전월세 대출 금리`·`환율 전망 달러`·`연말정산 꿀팁`·`us tariff economy`, living `주방 정리템`·`욕실 청소 꿀팁`·`다이소 신상`·`home organization hacks`.
