# #398 설계서 — 블로거 글자수 규칙 정합(F-041) + 네이버 「클릭만 되고 URL 없음」 오기록 차단

작성: 금떵이 2026-12-17 · 리포 `jooyoul77/short-maker` (main) · 기준 커밋 `2cf5493`
성격: 설계 + 단위 테스트(클로드) / 실제 코드 구현은 무료 체인(§0). 아래 표의 **After** 문자열·동작 명세가 곧 구현 조건이다.

---

## 0. 왜 (실측 근거)

### 0-1. 블로거 08:00 차단의 진짜 원인은 규칙 문구 불일치
- `check_params.blogger_econ.chars = [1300, 2000]` (강제) · `slots.SLOTS["blogger_0800"].chars = (1300, 2000)` · `studio/tools/blog_seo_gate.py: BLOGGER_CHARS = (1300, 2000)` → **셋 다 1,300~2,000**.
- 그런데 프롬프트로 그대로 들어가는 규칙 `F-041` 은 **`블로거 본문 700~1,000자`**, `prompts/slot_econ.md` 는 **`1,300~1,800자`**, `config/blog_auto_schedule.json` 의 `slots.blogger_0800.chars` 는 **`[700, 1000]`**.
- 결과: 2026-12-17 11:23 재실행(`#396`) 초안이 **842자**로 나와 `CHK-LEN 글자수 842자 (허용 1300~2000)` 로 차단. 모델은 시킨 대로(700~1,000) 썼고, 검사기가 다른 기준으로 막았다.
- `docs/reports/357_blog_seo_index_report.md` 에 "700~1,000 → 1,300~2,000 (slots.py·feedback json 두 곳)" 이라고 적혀 있으나, **F-041 문구·slot_econ 프롬프트·schedule.json 세 곳이 누락**된 채 남았다.

### 0-2. 네이버 `published` 오기록 은 fail-open
- `naver_blog_poster.py` 는 발행 클릭 후 40초 안에 주소(`logNo`)가 안 바뀌면 `status="publish_clicked"`, `url=null` 로 끝나지만 **`rep["ok"]=True`** 이고 종료코드 0 이다.
- `blog_auto/publish_naver.py: classify()` 는 `code == 0 and rep.get("ok", True)` 만 보고 `"ok"` → `publish()` 가 `state="published"`, `url=""` 로 기록.
- 실제 사고: 2026-12-17 11:52 `naver_1030` 이 `published`(url 공란)로 원장에 남았고 글이 없었다. `#397` 로 같은 원고를 12:00 에 다시 올려 `https://blog.naver.com/ohjooyoul/224520057724` 로 확인됐다(중복 위험을 사람이 감수해야 했다).

---

## 1. 변경 목록 (파일별 Before → After)

### 1-1. `blog_auto/config/blog_feedback_rules.json` — F-041 문구
- Before: `{"id": "F-041", "scope": "blogger_econ", "rule": "블로거 본문 700~1,000자, 쿠팡 링크 0건", "severity": "block", "check": "length"}`
- After : `{"id": "F-041", "scope": "blogger_econ", "rule": "블로거 본문 1,300~2,000자, 쿠팡 링크 0건", "severity": "block", "check": "length"}`
- `"updated_at": "2026-12-13"` → `"2026-12-17"` (version 은 2 그대로)

### 1-2. `blog_auto/config/blog_feedback_rules.md` — 자동 생성본 재생성
- `python -m blog_auto.feedback --render-md` 로 재생성한다(손으로 고치지 않는다).
- After: `- **F-041** (block/length) 블로거 본문 1,300~2,000자, 쿠팡 링크 0건`
- `## 추가 피드백` 섹션 내용은 반드시 보존됐는지 확인(현재 이 섹션은 비어 있음 — 비어 있는 게 정상).

### 1-3. `blog_auto/prompts/slot_econ.md` — 1행
- Before: `... 그날 핵심 키워드 1개를 이야기로 푼다. 본문 1,300~1,800자.`
- After : `... 그날 핵심 키워드 1개를 이야기로 푼다. 본문 1,300~2,000자.`
- 나머지 문장(구성·faq 2개·금지사항)은 그대로.

### 1-4. `blog_auto/config/blog_auto_schedule.json` — `slots.blogger_0800.chars`
- Before: `"chars": [700, 1000]`
- After : `"chars": [1300, 2000]`
- (지금 코드에서 이 값을 읽는 곳은 없지만, 4번째 불일치 원인이라 남겨두면 다음 사람이 또 헷갈린다. 다른 슬롯 값은 건드리지 않는다.)

### 1-5. `blog_auto/prompts/repair.md` — 보강 시 표·태그가 날아가지 않게
- Before(1문단): `같은 사실·숫자만 써서 본문을 {min}~{max}자(공백 포함, 표 제외)로 보강하고, 제목의 핵심어를 첫 문단에 넣어라. 새 숫자·새 제품·링크·CTA·대가성 문구 금지. 코드펜스·설명 없이 JSON 하나. 아래 원고(JSON)와 같은 형식으로 출력한다.`
- After: 같은 문장 뒤에 한 문장 추가(문구 그대로) —
  ` `title`·`fact_used` 는 그대로 두고, 표(`table_rows`)는 2행 이상(원본 표가 있으면 행을 지우지 않는다) · 태그(`tags`)는 정확히 5개를 유지한다.`
- 이유: 지금 보강 프롬프트는 "본문만 늘려라"만 말해서, 보강본이 표·태그를 빠뜨리면 `CHK-TABLE`/`CHK-TAG` 로 되돌아가 보강 자체가 버려진다.

### 1-6. `blog_auto/draft.py` — 보강(repair) 범위·힌트
1. `_len_range(ck)` → `_len_range(ck, slot="", fb=None)`
   - `CHK-LEN` 블록이 있으면 지금처럼 `허용 a~b` 를 파싱해 반환.
   - 없으면 `feedback.chars_range(fb, slot)` → 그것도 없으면 `(400, 600)`.
   - **중요**: 지금은 CHK-LEN 이 없으면 무조건 `(400, 600)` 이라, 블로거(1,300~2,000) 원고를 400~600자로 줄이라는 보강 지시가 나간다. `#295` 이후 제목 불일치 보강 경로에서 실제로 발생할 수 있는 버그다.
2. `_repair_once(gen, system, draft, ck, facts, safe, slot="", fb=None)`
   - `_len_range(ck, slot, fb)` 사용. `{min}`/`{max}` 는 지금처럼 **콤마 없는 정수**(`1300`)를 넣어도 되고 콤마를 넣어도 된다(테스트는 둘 다 허용).
   - 프롬프트 끝에 **빠진 구조 항목 힌트**를 덧붙인다(아래 문구 그대로, 해당 블록이 있을 때만, `\n- ` 로 이어 붙이고 중복 제거):
     - `CHK-TABLE` → `표(table_rows)를 facts 수치로 2행 이상 채운다`
     - `CHK-TAG` → `tags 를 정확히 5개로 맞춘다`
     - `CHK-LEN` → `본문을 {min}~{max}자로 보강한다`
   - 호출부 두 곳(`제목 불일치 보강`, `rnd==2 마지막 보강`)이 `slot=slot, fb=fb` 를 넘긴다.
   - 참고 구현(의미만 맞추면 됨):
     ```python
     hints = [REPAIR_HINTS[v["rule_id"]] for v in ck.get("block", []) if v.get("rule_id") in REPAIR_HINTS]
     if any(v.get("rule_id") == "CHK-LEN" for v in ck.get("block", [])):
         hints.append(f"본문을 {lo:,}~{hi:,}자로 보강한다")
     if hints:
         rp += "\n- " + "\n- ".join(dict.fromkeys(hints))
     ```
3. `_repairable(ck, lblock, rv)` — 허용 집합 확대 (`STRUCTURAL = {"CHK-LEN", "CHK-TABLE", "CHK-TAG"}`)
   - `lblock` 이 비어 있고, `ck["block"]` 의 `rule_id` 집합이 **`STRUCTURAL` 의 부분집합이면서 비어 있지 않으면** True (기존: CHK-LEN 단독만).
   - 그 외 동작(뮤즈 제목 불일치 1회 보강, 그 밖의 블록이면 False)은 그대로.
   - 효과: 842자 + 표 없음 + 태그 4개로 막힌 오늘 같은 원고가 마지막 보강 한 번을 더 받는다. 보강본이 검사를 통과하지 못하면 지금처럼 버려지므로 위험은 늘지 않는다.

### 1-7. `blog_auto/checks.py` — 구조 위반에 고칠 방법을 붙인다
- `CHK-TABLE`: `add("CHK-TABLE", "table_required", "block", "비교표 없음", fix="facts 수치로 table_rows 2행 이상 추가")`
- `CHK-TAG`  : `add("CHK-TAG", "tag_count", "block", f"태그 {len(tags)}개 (5개여야 함)", fix="tags 를 정확히 5개로")`
- `msg` 는 바꾸지 않는다(기존 테스트·리포트 호환). `fix` 만 채운다.

### 1-8. `blog_auto/draft.py` — 수정(revise) 프롬프트에 fix 노출
- Before: `lines = [f"- {v['rule_id']} {v['msg']}" for v in ck["block"]] + [...]`
- After : 결정론 블록 줄도 `fix` 가 있으면 `- {rule_id} {msg} → {fix}` 로 만든다(`fix` 없으면 지금 그대로).
- 이유: `#396` 리포트의 revise 줄이 `- CHK-TABLE 비교표 없음` 처럼 방법 없이 지적만 해서, 재생성이 같은 실수를 반복했다.

### 1-9. `blog_auto/publish_naver.py` — `classify()` fail-closed
새 상태값 **`publish_unverified`** 를 추가한다. 판정 순서(위에서부터):

| # | 조건 | 반환 |
|---|---|---|
| 1 | `code == 0` 이고 `rep.get("ok", True)` 이고 `rep.get("error")` 가 비어 있고, `rep["url"]` 이 **글 주소 패턴**(`logNo=\d+` 또는 `blog.naver.com/<id>/\d{5,}`)에 맞음 | `ok` |
| 2 | 1번 조건인데 `rep.get("status") == "scheduled"` 이고 `rep.get("reserved")` 가 참(예약 발행은 주소가 안 생긴다) | `ok` |
| 3 | 1번 조건인데 위 두 가지에 안 걸림(`publish_clicked`, `url` 없음/빈 값/글 주소 아님) | `publish_unverified` |
| 4 | `code == 2` 또는 `status == "needs_login"` 또는 blob 에 `nid.naver.com` | `needs_login` |
| 5 | blob 에 캘차 문구(`checks.CAPTCHA_WORDS`) | `captcha_detected` |
| 6 | 그 밖 | `retryable` |

- 글 주소 판정용 정규식 상수(모듈 상단): `POST_URL_RE = re.compile(r"(?:logNo=\d+|blog\.naver\.com/[A-Za-z0-9_-]+/\d+)")`
  - 경로형은 `\d+` 로 둔다(기존 테스트가 `.../1` 같은 짧은 번호를 쓴다). `.../postwrite` 처럼 숫자 세그먼트가 없으면 글 주소가 아니다.
- `ok` 조건에는 `rep.get("error")` 가 비어 있다는 것도 포함한다(리포트에 `error` 가 남아 있으면 성공으로 보지 않는다).
- 참고 구현(의미만 맞추면 됨):
  ```python
  if res.get("code") == 0 and rep.get("ok", True) and not rep.get("error"):
      url = str(rep.get("url") or "")
      if POST_URL_RE.search(url):
          return "ok"
      if rep.get("status") == "scheduled" and rep.get("reserved"):
          return "ok"
      return "publish_unverified"
  # 이후 기존 순서 그대로: needs_login → captcha_detected → retryable
  ```
- `rep.get("ok", True)` 의 기본값 True 는 유지한다(리포트에 `ok` 키가 없는 옛 형식 호환). 대신 **URL 을 반드시 요구**해서 fail-open 을 닫는다.

### 1-10. `blog_auto/publish_naver.py` — `publish()` 재시도 금지 + 사유
- `publish_unverified` 는 **재시도하지 않는다**(이미 클릭이 나갔으므로 다시 누르면 중복 글). `retryable` 만 지금처럼 1회 재시도.
- 반환(실패 공통 형태에 `error` 를 채운다):
  ```
  {"state": "failed", "attempts": <실제 시도 수>, "error_code": "publish_failed", "url": "",
   "error": "발행 클릭만 되고 글 주소(logNo)가 없음 — 네이버 글 관리에서 확인 필요",
   "report": rep, "screenshot": rep.get("screenshot") or ""}
  ```
- `needs_login`/`captcha_detected` 실패의 `error` 는 지금처럼 비워도 된다. `retryable` 은 `rep.get("error")` 를 200자까지 넣는다(둘 다 허용, 테스트는 `publish_unverified` 의 사유만 본다).

### 1-11. `blog_auto/run.py` — 실패 사유를 status.json 까지
- Before: `return end("failed", r["error_code"], "발행 실패")` (네이버 경로)
- After : `return end("failed", r["error_code"], r.get("error") or "발행 실패")`
- 효과: `status.json` 의 `error` 와 `queue/alerts/latest.json` 의 `reason` 에 "클릭만 되고 주소 없음" 이 남아, 다음부터는 사람이 원인을 바로 안다.

### 1-12. (변경 없음) `naver_blog_poster.py`
- 리포트의 `status`/`url` 은 이미 사실대로 남는다. 여기서 `ok=False` 로 바꾸면 종료코드·큐 이동 규칙까지 흔들리므로 **손대지 않는다**(설계 판단).

---

## 2. 테스트 (`tests/test_blog_auto_398_length_rule_and_publish_verify.py`)

| 테스트 | 잠그는 것 | 지금(수정 전) |
|---|---|---|
| `test_f041_text_matches_enforced_chars` | F-041 문구 숫자 == `check_params.blogger_econ.chars` | 실패 |
| `test_every_length_rule_matches_its_check_params` | 길이 규칙 4종(F-011·F-021·F-031·F-041) 전부 params 와 일치 | 실패 |
| `test_blogger_prompt_carries_enforced_range` | `feedback.prompt_text("blogger_0800")` 에 `1,300~2,000`, `700~1,000` 없음 | 실패 |
| `test_slot_econ_prompt_carries_enforced_range` | slot_econ.md 에 `1,300~2,000자`, `1,300~1,800` 없음 | 실패 |
| `test_blogger_system_prompt_has_single_range` | 실제 시스템 프롬프트(공통+슬롯+룰) 조립본에 범위가 하나 | 실패 |
| `test_schedule_chars_match_rules` | schedule.json blogger chars == [1300, 2000] | 실패 |
| `test_feedback_md_matches_json` | 생성 md F-041 줄도 1,300~2,000 (render 누락 방지) | 실패 |
| `test_repair_prompt_keeps_table_and_tags` | repair.md 에 `table_rows`·`태그`·`5개` | 실패 |
| `test_repair_range_uses_slot_chars_without_len_block` | CHK-LEN 없을 때 슬롯 값(1300,2000) 폴백 | 실패 |
| `test_repair_prompt_hints_missing_table_and_tags` | 보강 프롬프트에 "2행 이상"·"정확히 5개" 힌트 | 실패 |
| `test_repairable_allows_structural_blocks_only` | 구조 3종만 True, `M-001`/로컬 block 있으면 False, CHK-LEN 단독 True 유지 | 실패 |
| `test_revise_line_includes_table_fix` | revise 줄에 `fix` 문구 | 실패 |
| `test_classify_publish_clicked_is_not_ok` | `publish_clicked` → `publish_unverified`, 글 주소 아닌 url 도 `ok` 아님, 정상 `published`+logNo → `ok`, 예약 → `ok` | 실패 |
| `test_publish_clicked_records_failed_without_retry` | `publish()` 가 failed/publish_failed/시도 1회, 사유에 `logNo` 또는 `주소` | 실패 |
| `test_ok_without_status_key_needs_url` | `{"ok": True}` 만 있는 리포트도 published 아님 | 실패 |
| `test_run_naver_click_without_url_is_recorded_failed` | run_slot → status.json·ledger 모두 `failed`, `error` 에 사유 | 실패 |

전부 성공해야 구현 완료. 기존 테스트(`test_blog_auto_retry.py` 의 `test_rss_dup_after_failure_means_no_retry` 등)도 그대로 통과해야 한다 — RSS 로 존재가 확인된 경우(`published`, url 공란)는 **지금 동작 유지**.

> 이 테스트 파일은 수정 전 리포(`2cf5493`)에서 **16개 전부 실패**하는 것을 확인했다(설계 검증). 설계 검증용 임시 워크트리에서 이 명세대로 구현했을 때 16/16 통과 + 회귀(`test_blog_auto_*`·`test_362b_unified_publish`·`test_blog_seo_gate`) 통과까지 확인했고, **그 코드는 커밋하지 않았다**(§0 — 구현은 무료 체인 몫).

## 3. 구현 순서 (무료 체인)

1. 1-1 → 1-2(`--render-md`) → 1-3 → 1-4 → 1-5 → 1-7 → 1-6 → 1-8 → 1-9 → 1-10 → 1-11.
2. `python -m pytest tests/test_blog_auto_398_length_rule_and_publish_verify.py -q` → 16 passed.
3. 회귀: `python -m pytest tests/test_blog_auto_feedback.py tests/test_blog_auto_retry.py tests/test_blog_auto_repair_295.py tests/test_blog_auto_run.py tests/test_blog_auto_checks.py tests/test_blog_auto_395_fail_reason.py tests/test_362b_unified_publish.py -q`
4. 커밋 `fix(blog_auto): #398 F-041 1,300~2,000 정합 + 발행 URL 없으면 published 금지` → push.

## 4. 하지 말 것
- `slots.py`·`studio/tools/blog_seo_gate.py` 의 1,300~2,000 을 다른 값으로 바꾸지 않는다(이미 맞다).
- `naver_blog_poster.py`·발행 셀렉터·`safe` 모드 정책을 건드리지 않는다.
- 캘차·로그인 0회 재시도 규칙, RSS 중복 차단 규칙을 바꾸지 않는다.
- `publish_unverified` 를 `retryable` 로 뭉뚱그리지 않는다(중복 발행 위험).
