# #359 크로스 유입 보고서 (2026-12-16)

1. 블로그→영상 임베드: **켜짐**(`blogger.enabled=true`, 첫 h2 뒤 iframe 1개, `body_markdown` 무변경 → CTA 카운트 0).
2. 유튜브 설명란 `블로그 정리글: URL` 슬롯: **붙음**(조건부 — 매칭 있을 때만, 없으면 줄 없음).
3. 질문형 제목 규칙 `SEO-Q01~04`: **warn**(`require=block` 으로 조일 수 있음, Q01 만).

## ① HEAD
시작 `364267d`(#357 결과 `c6b9c29` 포함). 끝: 커밋 전(작업 트리 변경만, 커밋·push 하지 않음).

## ② 파일
| 구분 | 파일 |
|---|---|
| 신규 | `blog_auto/config/cross_links.json`, `tests/test_cross_funnel_359.py`, 이 보고서 |
| 수정 | `studio/tools/blog_seo_gate.py`(load_cfg·pick_video·embed_html·load_videos·fetch_channel_videos·naver_link_line·keyword_pool·SEO-Q01~04) · `studio/tools/blogger_indexing.py`(recent_posts·best_match) · `blog_auto/publish_blogger.py`(video 임베드) · `blog_auto/run.py`(영상 주입·`cross_video`·commit 목록 1줄) · `stats_longform/shorts_issue_json.py`(`_blog_line`) · 프롬프트 3 · `tests/test_issue_short_json.py`(+1) · `docs/blog-auto.md` |
| 런타임 생성 | `blog_auto/state/youtube_recent.json`(G3 에서 생성, 커밋 대상) |

## ③ 게이트
| 게이트 | 결과 |
|---|---|
| G1 | PASS — 신규+회귀 51건 통과(네트워크 0) |
| G2 | PASS — `--url` 재채점 표 아래 |
| G3 | PASS — 15편, 첫 항목 `2532AKxMbp4`(11자) |
| G4 | 1건 매칭(약함, 아래 주의) |
| G5 | PASS — `블로그 정리글:` 1줄, DISCLAIMER 바로 다음, 277자 |
| G6 | PASS — `naver.enabled=false`, `checks.py`·`blog_feedback_rules.json` `git diff --stat` 비어 있음 |
| G7 | `data/` 변경 없음. 스테이징 대상: 위 파일들 + `youtube_recent.json` (`queue/state.json` 은 워커 변경이라 이 작업 몫 아님) |

## ④ 12-15 글(`irp-900-12.html`) 재채점 — `SEO-Q*`
| 코드 | 판정 | 비고 |
|---|---|---|
| Q01 | **warn** | 제목 "IRP연말정산 900만원 세액공제, 12월에 직장인이 몰리는 이유" = 평서형 |
| Q02 | 통과 | 소제목 "왜 지금 터졌나"(왜 포함) |
| Q03 | **warn** | 키워드 풀 20개(로컬 DB)와 안 겹침 |
| Q04 | 통과 | 제목 길이 범위 안 |
참고: `--url` 모드는 라이브 글을 마크다운으로 되돌려 채점해 기존 B01/B02/B04/B05 가 block 으로 나온다(#357 의 기존 동작, 이번 변경과 무관). FAQ 소제목(`Q.`·`자주 묻는 질문`)은 Q02 판정에서 제외했다(FAQ 가 항상 질문형이라 무의미해지므로).

## ⑤ 매칭 실측
- 영상 "일본 금리 31년 만에 최고, 그런데 엔화는 19년 만에 816원 최저…" → `2532AKxMbp4`
- 블로그 매칭(`best_match`, min_overlap=1): `.../2026/12/34-2026-12-10.html`("…연준이 같이 올린 중립금리 3.4%…"), 겹친 토큰 **`금리` 1개뿐**.
- **주의**: 일본 금리 영상과 연준 글은 사실상 다른 주제다. 스펙 기본값(min_overlap=1)대로라 붙지만 관련성은 약하다. `min_overlap` 은 낮추지 않았다. 설명란에 약한 링크가 붙는 게 싫으면 `build_meta` 에서 `min_overlap=2` 로 올리는 것을 권한다(주열님 판단).

## 네이버 링크를 켜지 않은 이유
- 2026-12-14 안전모드(`CHK-SAFE-LINK`: safe 모드에서 링크·CTA 0)와 충돌한다.
- `M-004`(`naver_info` cta_max=0)와 충돌한다.
- 색인 회복 전에 네이버 글에 링크를 넣는 위험을 지지 않는다. 코드(`naver_link_line`)는 있고 safe 모드에서는 스위치와 무관하게 항상 빈 문자열. 아직 네이버 발행 경로에는 연결하지 않았다.
- 켜는 법: `cross_links.json` `naver.enabled=true` **와** `blog_feedback_rules.json` `check_params.naver_info.cta_max=1` 을 같이 바꾼다(+ 발행 경로 연결).

## 다음 후보
질문형 제목을 `block` 으로 조이기 / 네이버도 normal 모드에서 링크 허용 / 설명란 슬롯을 롱폼·리빙픽까지.

RESULT {"ok":true,"tests":51,"video_id":"2532AKxMbp4","blog_match":"https://infra-tech-kr.blogspot.com/2026/12/34-2026-12-10.html","naver_enabled":false,"q_rules":"warn"}
