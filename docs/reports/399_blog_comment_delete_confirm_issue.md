# #399 실행 보고 — 본문 주석·마크다운 노출 제거 · 네이버 글 삭제 자동화 · 컨펌 후 발행 · 이슈 키워드/심화

작성: 2026-12-17 13:xx KST (클로드/금떵이) · 리포 `jooyoul77/short-maker` · 기준 `4a09c42`(#398)
설계서: `docs/specs/spec_399_blog_comment_cleanup_delete_and_issue_pipeline.md`

## 1. 무엇이 바뀌었나 (파일 → 효과)

| 파일 | 변경 | 효과 |
|---|---|---|
| `blog_auto/publish_naver.py` | `write_manuscript()` 가 `<!-- rules_hash:… -->` 를 본문이 아니라 front matter(`rules_hash: …`)에 쓴다 | 본문 첫 줄에 주석이 찍히지 않는다 |
| `naver_blog_poster.py` | `clean_text()`·`COMMENT_RE` 추가, `build_blocks()` 가 HTML 주석·`##`·`**`·`` ` ``·수평선·인용 기호를 걷어낸다 | 원고에 마크다운이 있어도 스마트에디터에는 깨끗한 글만 들어간다 |
| `naver_blog_poster.py` | `--delete <logNo\|URL[,logNo]>` (+`--expect-title`·`--blog-id`·`--dry-run`), `post_alive()` 로 삭제 확인, 리포트 `naver_blog_delete_report.json` | 글 정리를 손이 아니라 스크립트로. 오삭제는 제목 확인으로 막고, 삭제 후 404로 실증 |
| `blog_auto/run.py` | `--approve`(초안 그대로 1회 발행) · `autopublish=false` 게이트 · safe 강등 글자수 `INFO_CHARS` | 자동 발행 OFF, 컨펌 후 발행 |
| `run_blog_auto.bat` | `--due --publish` → `--due` | 12-18 08:00 부터 초안만 만든다 |
| `blog_auto/config/blog_auto_schedule.json` | `"autopublish": false` | bat 이 남아 있어도 코드가 한 번 더 막는다 |
| `blog_auto/config/blog_feedback_rules.json`(+`.md`) | `F-011`·`check_params.naver_info.chars` → **1,000~1,500자** | safe 모드가 글을 400자로 쪼그라뜨리지 않는다 |
| `blog_auto/slots.py` | `INFO_CHARS`·`ISSUE_SEEDS`·`issue_seeds()`·`seeds_for()`·`INFO_SLOTS`, `SEEDS["naver_1030"]=[]` | 정보 슬롯은 뉴스·생활 이슈 씨앗만, 날짜별 회전 |
| `blog_auto/keywords.py` | `rules()`·`banned()`·`topic_tokens()`·`recent_topics()`, `rank()` 하드필터, `select()` 이슈 씨앗 | `마스크`·업소용 제외 · 최근 7일 주제 중복 제외 · 이슈 가점 |
| `blog_auto/config/keyword_rules.json`(신규) | 금지어·일반어·최근 7일 규칙 | 코드 수정 없이 조정 |
| `blog_auto/facts.py` | `blog_search`/`parse_blog_search`·`post_lines`/`parse_post_lines`·`post_chars`·`crowded`·`ref_brief`, `collect(ref_getter=)` | 네이버 상위 정보성 글 2~3개의 **제목·소제목 구조**와 상위 글자수 참고(문장 복사 금지) |
| `blog_auto/draft.py` | `facts_text()` 에 `ref`(구조만) · `DETERMINISTIC_CHECKS`·`quote_in_draft`·`local_violations(draft=)` | 상위 글 구조 참고 + qwen3 되뇌기 차단 해제(#398b) |
| `blog_auto/prompts/slot_info.md`·`base_tone.md` | 1,000~1,500자 6~7단 골격 · 상품/링크 금지 · [ref] 구조 참고 규칙 · 키워드 3~10회 | 프롬프트와 검사기가 같은 기준 |
| `blog_auto/checks.py` | `title_duplicate`→`CHK-TDUP`, `keyword_repeat`→`CHK-KWREP` | 제목 중복·키워드 도배 검수 |

## 2. 검증 (실측)

- `python -m pytest tests/test_blog_auto_399_clean_delete_confirm_issue.py` → **27 passed**
- 회귀: `test_blog_auto_checks`·`_run`·`_muse_rules_270`·`_395_fail_reason`·`_398_length_rule_and_publish_verify`·`_feedback`·`_retry`·`_repair_295`·`_keywords_295`·`_guard`·`_circuit_289`·`_389_detail_spec` → 전부 통과(정보글 글자수 기준이 1,000~1,500으로 오른 것에 맞춰 오래된 픽스처 4곳의 본문 길이만 늘림).
- 키워드/상위 글 수집 실측(2026-12-17 12:35~12:50): `search.naver.com` 블로그 탭 200(42만 자) → `blog.naver.com/{id}/{logNo}` 10건 파싱, `m.blog.naver.com` 200(12만 자) → 소제목 후보 8줄 추출, 상위 글 본문 대략 2,100~2,800자.
- 네이버 삭제 판정 실측: 살아 있는 글 `m.blog.naver.com/ohjooyoul/224516883419` 200, 없는 글 404 → `post_alive()` 로 삭제 여부를 확정할 수 있다.

## 3. 남은 실행 (이 커밋 이후)

1. **남은 마스크·피클 글 2편 삭제 — 완료(2026-12-17 13:02)** — `naver_blog_poster.py --delete` 로 지웠고 리포트가 `status=deleted`, 외부 확인 `m.blog.naver.com` **404** 다. RSS 최상단도 「발마사지기」로 바뀌어 두 글이 사라졌다. 시행착오: 399(행 제목을 '수정' 버튼 글자로 읽어 title_mismatch로 정지) → 399b(제목 정상, 목록 팝업 때문에 클릭 Timeout) → 399c(팝업 닫기 + 클릭 3단: 일반→force→dispatch) 성공. 관련 수정: `row_title()`·`close_overlays()`·`click_any()`.
   - 대상 확정(2026-12-17 12:35 RSS 최상단): `224516883419` = 12/15 「위생마스크 vs 보건용 마스크 차이와 올바른 착용법」, `224514742702` = 12/13 「AI 비서 피클 사용 후기」.
   - 12/17 식당마스크(`224520057724`)·12/16 투명마스크(`224518560383`)는 주열님이 브라우저에서 이미 지웠고 RSS 에서도 사라진 것을 확인했다.
2. **오늘 대체 `naver_1030` 초안** — 주열님 지시로 주제를 **근로장려금 조기 지급(12/17)** 으로 바꿔 작성: `blog_drafts/20261217_naver_1030/`(workspace, README.md 참조). 1,489자·링크 0·상품 0·이미지 4장·SEO 85점 pass, **발행 금지·컨펌 대기**.
3. 12-18 08:00 `blogger_0800` 은 `autopublish=false` 로 **초안만** 생성된다.

## 4. 되돌리는 법
- 자동 발행을 다시 켜려면: `blog_auto/config/blog_auto_schedule.json` 의 `"autopublish": true` + `run_blog_auto.bat` 에 `--publish` 복구.
- 글자수 기준을 되돌리려면: `F-011`·`check_params.naver_info.chars`·`slots.INFO_CHARS` 세 곳.
- 로컬 검수 차단을 예전처럼 되돌리려면: `draft.local_violations()` 의 `DETERMINISTIC_CHECKS`·`quote_in_draft` 조건 제거.
