# #399 설계서 — 본문 주석·마크다운 노출 제거 · 네이버 글 삭제 자동화 · 컨펌 후 발행 · 이슈 키워드/심화 작성

작성: 클로드(금떵이) 2026-12-17 · 리포 `jooyoul77/short-maker` (main) · 기준 커밋 `4a09c42`(#398 완료 반영)
성격: 설계 + 테스트 계약(`tests/test_blog_auto_399_*.py`). §0 원칙상 구현은 무료 체인 몫이지만, 이번 건은 **살아 있는 발행 경로의 장애 패치**(본문에 `<!-- rules_hash:... -->`·`##` 노출)라 §0 예외(기존 장애 긴급 패치)로 클로드가 직접 최소 구현했다. 근거는 `docs/reports/399_*.md` 참조.

---

## 0. 왜 (실측 근거)

1. **본문 오염**: 2026-12-17 12:17 주열님 화면에서 발행 글 본문 첫 줄에 `<!-- rules_hash:400779430310 -->`가 그대로 보였고, 소제목 줄이 `## 오늘의 결론` 처럼 샵 기호가 붙은 채 찍혔다.
   - 원인 ①: `blog_auto/publish_naver.py::write_manuscript()` 가 front matter 뒤 본문 머리에 `<!-- rules_hash:{hash} -->` 를 **본문 문자열로** 붙인다.
   - 원인 ②: `naver_blog_poster.py::build_blocks()` 가 본문 줄을 그대로 `type_text()` 로 타이핑한다. 스마트에디터는 HTML 주석·마크다운 기호를 해석하지 않으므로 글자로 들어간다.
2. **삭제가 수동**: 12/17 식당마스크·12/16 투명마스크는 주열님이 브라우저에서 손으로 지웠다. "정리하는 것도 자동화하자"·"너가 하지 말고" 지시에 따라 `naver_blog_poster.py` 에 삭제 모드를 넣는다. 남은 2편은 **12/15 위생마스크**(`224516883419`), **12/13 AI 비서 피클 사용 후기**(`224514742702`)다(2026-12-17 12:35 RSS 최상단 두 건).
3. **발행이 무조건 자동**: `run_blog_auto.bat` 이 `--due --publish` 로 돌아 초안 검수 없이 글이 올라갔다. "키워드 시스템에서 만들고 → 컨펌하고 → 발행하자" 지시에 따라 기본을 **초안 생성**으로 바꾸고 승인 실행을 따로 둔다.
4. **정보글이 빈약**: `safe` 모드가 본문을 400~600자로 묶어 두어 "너무 허접하다"는 지적을 받았다. 링크 0 원칙은 유지하되 1,000~1,500자 심화로 올린다.
5. **키워드 소스 혼재**: `keywords.py` 가 `생활용품 추천`·`주방용품 추천` 같은 **상품 씨앗**으로 정보 슬롯 키워드를 뽑아 `위생마스크`→`투명마스크`→`식당마스크` 3연속 사고가 났다. 주열님 확정 지시(2026-12-17 12:35): "신문·뉴스에 나온 것을 키워드로 블로그 정보 발행과 상품 글을 각각 분리해 가자." → 정보 슬롯(`naver_1030`·`blogger_0800`)은 **이슈·뉴스 씨앗만**, 상품 슬롯(`naver_1930`)은 지금처럼 상품 씨앗만.

---

## 1. 변경 목록 (파일별 Before → After)

### 1-1. `blog_auto/publish_naver.py::write_manuscript()` — 주석을 메타로만
- Before: `head = [..., "images:"] + [f"  - {nm}" ...] + ["---", f"<!-- rules_hash:{rules_hash} -->"]`
- After : `head = [..., "images:"] + [f"  - {nm}" ...] + [f"rules_hash: {rules_hash}", "---"]`
- 즉 `rules_hash` 는 **front matter 키**로만 남고(포스터 `load_post()` 는 모르는 키를 버리므로 본문에 안 들어간다), 본문은 이미지 줄부터 시작한다.

### 1-2. `naver_blog_poster.py` — 본문 정제(주석·마크다운)
새 심볼 3개:
- `COMMENT_RE = re.compile(r"<!--.*?-->", re.S)`
- `ZW_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")`
- `def clean_text(text: str) -> str` — 줄 단위로
  1. 제로폭·BOM 제거
  2. `^\s{0,3}#{1,6}\s*` (ATX 제목) 접두 제거 → 글자만 남긴다
  3. `^\s{0,3}>\s?` (인용) 접두 제거
  4. 수평선 줄(`---`, `***`, `___` 단독)은 줄 자체를 버린다
  5. `**굵게**`/`__굵게__` → `굵게`, `` `코드` `` → `코드`
  6. 줄 끝 공백 제거, 앞뒤 빈 줄 제거

`build_blocks()`:
- 시작에서 `body = COMMENT_RE.sub("", post["body"])` (여러 줄 주석 포함) — 주석을 먼저 통째로 지운다.
- `flush()` 에서 `txt = clean_text("\n".join(buf)).strip("\n")` 후 비면 블록을 만들지 않는다.
- 이미지/링크 블록 규칙·순서는 그대로.

효과: 지금 원고 형식(`## 소제목` + `<!-- ... -->`)을 그대로 써도 스마트에디터에는 깨끗한 글만 들어간다.

### 1-3. `naver_blog_poster.py` — `--delete <logNo|URL[,logNo...]>`
새 심볼:
- `def parse_log_no(v: str) -> str` — URL/`logNo=123`/숫자 문자열에서 `\d{6,}` 를 뽑는다(없으면 "").
- `def post_alive(log_no, opener=urllib.request.urlopen, blog_id="ohjooyoul", timeout=15) -> bool|None`
  - `https://m.blog.naver.com/{blog}/{log_no}` GET → 200 True, 404 False, 그 외/예외 None.
- `def delete_posts(page, fr, blog_id, log_nos, dry=False, expect_titles=None) -> dict`
  - 목록 페이지 `https://blog.naver.com/PostList.naver?blogId={blog}&categoryNo=0&from=postList` 로 이동.
  - 각 logNo 마다: `page.locator(f'a[href*="{log_no}"]')` 첫 요소 → 가장 가까운 행 컨테이너(`xpath=ancestor::li[1] | ancestor::tr[1] | ancestor::div[contains(@class,"item")][1]`) 안의 삭제 컨트롤(`button:has-text('삭제')`, `a:has-text('삭제')`) 클릭 → 확인 다이얼로그 `accept()`.
  - 삭제 전 `--expect-title` 이 주어지면 그 행의 제목에 그 문자열이 있는지 확인하고, 없으면 **지우지 않고** `title_mismatch` 로 기록(오삭제 방지).
  - 삭제 후 `post_alive()` 로 재확인(최대 3회, 10초 간격). 결과: `deleted` / `still_alive` / `row_not_found` / `title_mismatch` / `verify_unknown`.
  - 한 건이라도 `row_not_found` 면 목록 2페이지까지 넘겨 재시도(`&currentPage=2`).
- `cmd_delete(args)` — 프로필 찾기 → `launch()` → `delete_posts()` → `write_report(..., name="naver_blog_delete_report.json")` → 종료코드(전부 `deleted` 면 0, 아니면 1).
- 파서: `--delete` 는 `--post` 와 **동시 사용 금지**(`ap.error`), `--expect-title` 추가. `--dry-run` 과 함께 쓰면 위치 확인만 한다.

### 1-4. `blog_auto/run.py` — `--approve`(컨펌 후 발행)
- 새 함수 `approve_slot(slot, day, now, deps=None) -> dict`
  1. `config.DRAFTS / f"{day:%Y%m%d}_{slot}" / "manuscript.md"` 가 없으면 `{"state":"approve_failed","error":"원고 없음"}`.
  2. front matter 에서 `title`·`keyword` 를 읽는다(없으면 파일명).
  3. `publish_naver.publish(ms, title, keyword, runner=deps.get("poster"), rss=...)` — **재생성·지터 없음, 1회 발행**.
  4. 결과를 `ledger`·`status.json` 에 기록(`finish()` 재사용, `dry=False`), `entry["approved"]=True`·`entry["preview"]=str(ms)`.
- `main()`: `--approve` 플래그. `--approve` 는 `--slot`(또는 `--due`) 과 함께 쓰고 `--publish` 와 동시 사용 금지.
- 기본(플래그 없음)은 지금처럼 드라이런(초안·이미지·미리보기)이다.

### 1-5. `run_blog_auto.bat` — 자동 발행 끔
- Before: `studio\.venv\Scripts\python.exe -m blog_auto.run --due --publish >> ...`
- After : `studio\.venv\Scripts\python.exe -m blog_auto.run --due >> ...`
- 주석 한 줄 추가: `rem #399: 자동 실행은 초안까지만. 발행은 사람 컨펌 후 --approve.`

### 1-6. 글자수 1,000~1,500 (safe 포함)
- `blog_auto/config/blog_feedback_rules.json`: `check_params.naver_info.chars` `[400,600]` → `[1000,1500]`, `F-011` rule 문구 `정보글 본문 400~600자` → `정보글 본문 1,000~1,500자`, `updated_at` → `2026-12-17`. `.md` 는 `python -m blog_auto.feedback --render-md` 로 재생성.
- `blog_auto/slots.py`: 새 상수 `INFO_CHARS = (1000, 1500)`; `SLOTS["naver_1030"]["chars"]`·`SLOTS["naver_1500"]["chars"]` → `INFO_CHARS`.
- `blog_auto/run.py`: safe 강등 `asg.update(revenue=False, kind="info", chars=(400,600))` → `chars=slots.INFO_CHARS`(두 곳: safe 모드, 수익형 강등).
- `blog_auto/config/blog_auto_schedule.json`: `naver_1030`·`naver_1500` `chars` `[1000,1500]`.
- `blog_auto/prompts/slot_info.md`·`base_tone.md`: 400~600자 문구 → 1,000~1,500자 6~7단 골격(아래 1-9).

### 1-7. `blog_auto/keywords.py` — 이슈 키워드 전용(정보 슬롯)
- `blog_auto/config/keyword_rules.json`(신규):
  ```json
  {"banned_terms": ["마스크","업소용","업소","식당용","위생용품"],
   "stopwords": ["추천","가격","비교","방법","사용법","후기","순위","종류","차이","정리","할인","특가","최저가","인기","베스트"],
   "recent_topic_days": 7,
   "issue_seeds": {"12": ["연말정산","연말정산 미리보기","환율","전기요금","가스요금","한파","김장","지원금","물가","종합소득세"]}}
  ```
- `def rules() -> dict` — 파일이 없거나 깨지면 내장 기본값.
- `def banned(kw, r=None) -> bool` — `banned_terms` 중 하나라도 포함.
- `def topic_tokens(kw, r=None) -> set[str]` — 어절 중 길이 2 이상 & `stopwords` 아닌 것.
- `def recent_topics(rows, day, days=7, r=None) -> set[str]` — `ledger` 행 중 `date` 가 `day-6 … day` 인 행의 `keyword` 에서 뽑은 토큰.
- `rank(...)`: 새 인자 `banned_terms`·`recent`(하드 제외) — `banned(kw)` 면 버리고, `topic_tokens(kw) & recent` 가 비어있지 않으면 **버린다**(기존 `-2` 점수 감점 폐기). 이슈 토큰이 들어 있으면 `+6`.
- `select(slot, day, ...)`: 씨앗은 `slots.seeds_for(slot, day)` 로 받는다.
  - 정보 슬롯(`slots.INFO_SLOTS`)은 **`slots.issue_seeds(day)` 만** 쓴다(상품 씨앗 없음).
  - 상품 슬롯은 지금처럼 `SEEDS[slot]` 을 날짜순으로 회전.
  - `fallback()` 도 정보 슬롯이면 이슈 씨앗만 후보로 쓴다(상품 단어가 후보에 들어오지 않는다).

### 1-8. `blog_auto/slots.py`
- `INFO_SLOTS = ("naver_1030", "blogger_0800")`
- `SEEDS["naver_1030"] = []` (상품 씨앗 제거, 주석으로 이유 표기)
- `ISSUE_SEEDS = {월: [이슈 씨앗 8~10개]}` (1~12월; 12월은 위 목록)
- `def issue_seeds(day) -> list[str]`
- `def seeds_for(slot, day) -> list[str]` — 정보 슬롯: `issue_seeds` 회전, 상품 슬롯: `SEEDS[slot]` 회전(둘 다 `toordinal() % len`).

### 1-9. `blog_auto/facts.py` — 상위 정보성 블로그 참고
- `BLOG_SEARCH = "https://search.naver.com/search.naver?ssc=tab.blog.all&sm=tab_jum&query={q}"` (실측 2026-12-17: 200, 42만 자, `blog.naver.com/{id}/{logNo}` 링크 280건 파싱 확인)
- `def blog_search(keyword, limit=5, opener=urllib.request.urlopen, timeout=20) -> list[dict]` → `[{"title","url","blog"}]` (앵커 텍스트에서 "새 창 열림" 제거, 중복 제거, 200/블록 감지 시 빈 목록)
- `def post_lines(url, opener=..., timeout=20, max_lines=12) -> list[str]` — `m.blog.naver.com` 본문에서 **짧은 줄(소제목 후보)** 만 뽑는다(전문 복사 금지 목적).
- `def ref_brief(keyword, limit=3, searcher=None, line_fetcher=None) -> dict` → `{"ok":bool,"keyword":...,"posts":[{"title","url","blog","outline":[...]}],"error":str}`
- `collect(...)`: `kind == "info"` 이면 `facts["ref"] = ref_brief(keyword)`, `ok` 가 아니면 경고 `ref_empty` 추가. 나머지 경로(쿠팡·수익형)는 그대로.

### 1-10. `blog_auto/draft.py` — 참고 구조를 프롬프트에 넣기
- `facts_text()` 의 `keep` 에 `"ref"` 추가. `ref` 는 `[{"title","blog","outline"}]` 만 남기고 6,000자 상한 유지.
- `slot_info.md` 에 3줄 추가(아래 1-11) — `[ref]` 는 **구조 참고용**, 문장 복사 금지, 상위 글이 빠뜨린 실전 팁·체크리스트를 `[facts]` 수치로 보강.
- `base_tone.md` 의 `네이버 정보글(400~600자) 5단 골격` 줄을 `1,000~1,500자 6~7단 골격` 으로 교체:
  `첫 줄 불편 훅 → 왜 그런지·숫자 → 12월에 실제로 할 수 있는 것(리스트) → 비교표 1개 → 놓치기 쉬운 것(리스트) → 주의점(참고용) → 아쉬운 점 1줄`

---

## 2. 테스트 계약 (`tests/test_blog_auto_399_*.py`)

1. `test_manuscript_has_no_html_comment`: `write_manuscript()` 결과 본문에 `<!--` 가 없고 front matter 에 `rules_hash:` 가 있다.
2. `test_build_blocks_strips_comment_and_markdown`: `## 소제목`·`<!-- ... -->`·`**굵게**` 가 블록 텍스트에서 사라지고 글자만 남는다. 이미지 블록 순서는 유지.
3. `test_clean_text_keeps_numbers`: 정제가 숫자·단위·문장을 건드리지 않는다.
4. `test_parse_log_no`: URL·`logNo=`·숫자 입력에서 logNo 를 뽑고, 잘못된 입력은 "".
5. `test_post_alive_fake_opener`: 404 → False, 200 → True, 예외 → None.
6. `test_delete_requires_post_or_delete`: `--post` 와 `--delete` 동시 지정 시 argparse 오류.
7. `test_approve_publishes_existing_manuscript`: 원고가 있으면 poster 가 1회 호출되고 state=published·approved=True.
8. `test_approve_missing_manuscript`: 원고가 없으면 poster 호출 0회, state=approve_failed.
9. `test_run_bat_has_no_publish`: `run_blog_auto.bat` 에 `--publish` 가 없다.
10. `test_info_chars_1000_1500`: `feedback.load()["check_params"]["naver_info"]["chars"] == [1000,1500]`, `slots.SLOTS["naver_1030"]["chars"] == (1000,1500)`.
11. `test_safe_mode_uses_info_chars`: `run.run_slot(publish=False)` 경로에서 safe 강등 시 `asg["chars"] == (1000,1500)`(deps 로 파이프라인 중단 지점까지 확인).
12. `test_keyword_banned_and_recent_topic_excluded`: `마스크` 키워드·최근 7일 `위생마스크` 와 토큰이 겹치는 후보는 후보 목록에서 빠진다.
13. `test_info_slot_uses_issue_seeds_only`: 정보 슬롯의 씨앗에 `생활용품 추천`·`주방용품 추천` 이 없고 이슈 씨앗이 들어 있다. 상품 슬롯은 그대로 상품 씨앗.
14. `test_seeds_rotate_by_day`: 이틀 연속 같은 씨앗 순서가 아니다.
15. `test_ref_brief_parses_top_blogs`: 가짜 검색·가짜 본문으로 `ref_brief()` 가 제목·outline 을 만들고, `collect(info)` 가 `facts["ref"]` 를 담는다.

---


---

## 1-11. (추가 지시 12-17) 네이버 SEO 실전 규칙 3가지
1. **제목 중복 회피** — `checks.title_duplicate(title, facts)`:
   - `facts["ref"]["titles"]`(+`posts[].title`)와 정규화(공백·기호 제거) 후 `difflib.SequenceMatcher` 유사도.
   - `>= 0.85` → `CHK-TDUP` **block**(상위 글과 사실상 같은 제목), `>= 0.6` → warn, 그 밖은 통과.
   - fix 문구: 숫자·상황·대상(마감일·대상·주의점)을 앞세워 제목을 바꾼다.
2. **본문 키워드 반복 3~10회** — `checks.keyword_repeat(body, keyword, strict)`:
   - `count = 본문에서 키워드 부분일치 횟수`, `token_max = 키워드 어절 중 최대 반복`.
   - `count > 15` 또는 `token_max > 20` → `CHK-KWREP` **block**(정보글·해외·블로거), 그 외 슬롯은 warn 상한.
   - `count < 3` 또는 `count > 10` 또는 `token_max > 12` → warn.
3. **공식·대형 블로그 점령 키워드 회피** — `facts.crowded(posts)` + `ref_brief()["crowded"]`:
   - 블로그 아이디 조각(`BIG_BLOG_HINTS`: naver/kb/shinhan/gov/korea/news/bank/card…) 또는 제목 표기(`[공식]`·보도자료·정책 브리핑·카드뉴스)로 대형·공식 글을 판별.
   - 상위 3건 이상이면서 비율 `>= 0.75` 면 `crowded=True` · `collect()` 가 경고 `keyword_official_dominated` 를 남긴다.
   - `run.py` 는 정보 슬롯에서 `crowded` 이면 **다음 후보 키워드로 최대 2회** 갈아탄다(일반 블로거가 뚫을 수 있는 키워드 우선).
   - 상위 글의 `top_chars`(본문 대략 글자수)를 함께 넘겨 그보다 짧게 쓰지 않도록 프롬프트에 넣는다.

## 1-12. (추가 지시 12-17) 로컬 검수(qwen3:14b) 노이즈 차단 — `notes/398b_local_review_gate_draft.md` 반영
- `draft.DETERMINISTIC_CHECKS = set(feedback.CHECKS) - {"free_text"}`.
- `draft.local_violations(rv, fb, slot, draft=None)`:
  - 차단(=block) 조건 **모두 참**: 그 규칙 `severity == "block"` · `rule_id` 가 `M-` 로 시작하지 않음 · 그 규칙의 `check` 가 `free_text`(결정론 미담당) · `quote_in_draft(quote, draft)` 로 인용이 원고(제목·훅·본문·태그·표)에 실제 존재.
  - 그 밖은 전부 경고. (결정론이 이미 막는 F-002·F-005·F-006 되뇌기는 더 이상 글을 버리지 않는다.)
- 디버깅: `run.py` 가 `entry["local_review_warn"]`·경고 `local_review_warn:N`·성공 초안 `draft.json`(`entry["draft_path"]`)을 리포트에 남긴다.

## 1-13. (추가 지시 12-17) 자동 발행 끄기 — 오늘 안에 확정
- `blog_auto/config/blog_auto_schedule.json` 에 `"autopublish": false` 추가.
- `run.py main()`: `--due --publish` 로 들어와도 `autopublish is False` 면 **초안만** 만들고 안내를 찍는다(방어선 2중화 — bat 수정 + 코드 게이트).
- 발행은 `python -m blog_auto.run --slot naver_1030 --approve`(컨펌 후)로만.
- 12-18 08:00 `blogger_0800` 은 초안만 생성되고 발행되지 않는다(다음 확인 때 주열님 컨펌).

## 2-1. 추가 테스트 (같은 파일에 포함)
- `test_title_duplicate_top_warns_or_blocks`·`test_title_unique_passes`
- `test_keyword_repeat_upper_bound_blocks`·`test_keyword_repeat_low_warns`
- `test_crowded_detects_official_dominated`
- `test_deterministic_rule_from_local_is_only_warn`(`tests/test_blog_auto_395_fail_reason.py`)

## 3. 하지 않는 것
- 쿠팡 링크·대가성 문구 정책(`safe`, 정보글 링크 0)은 그대로 둔다.
- `naver_1930`(상품 슬롯)·`naver_1500`(해외 상품)의 키워드 소스는 바꾸지 않는다.
- 발행 판정 로직(`classify`)은 #398 몫이므로 건드리지 않는다.
- 오늘 대체 원고는 이 설계와 별개로 클로드가 직접 작성해 `blog_drafts/20261217_naver_1030/` 에 둔다(발행 금지, 컨펌 대기).
