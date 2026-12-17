# #395 blog_auto 실패 사유 1줄 요약 + safe 지터 기록 (설계서)

작성: 금떵이(설계·테스트 계약) 2026-12-17 KST · 대상: `jooyoul77/short-maker` `blog_auto`
구현 범위: `blog_auto/draft.py`, `blog_auto/run.py` **두 파일만**. 테스트 계약: `tests/test_blog_auto_395_fail_reason.py`.

## 1. 배경 (실측)

2026-12-17 실패 2건 모두 GitHub에 보이는 사유가 비어 있었다.

| 슬롯 | status.json `error` | queue/alerts/latest.json `reason` | 로컬 리포트 |
|---|---|---|---|
| `blogger_0800` (08:00, 123.5s) | `""` | `""` | `rendered/blog_auto/20261217_blogger_0800_report.json` (집 PC 전용) |
| `naver_1030` (10:30, 1421.5s) | `""` | `""` | `rendered/blog_auto/20261217_naver_1030_report.json` (집 PC 전용) |

원인(코드 확인):
- `blog_auto/run.py` `_pipeline` 의 실패 분기는 `err = "; ".join(v["msg"] for v in checks["block"])` 만 만든다.
- 그런데 두 건 모두 결정론 `checks.block` 이 비어 있고, 차단은 **로컬 LLM 검수 위반**(`draft.local_violations(rv, fb, slot)[0]`, 피드백 룰 severity=block 인 F-xxx)에서 나왔다.
  - `naver_1030` 456자(400~600 안), `blogger_0800` 1560자(1300~2000 안) → `CHK-LEN` 없음, `unverified_numbers=[]`.
  - `draft.py` `_make_draft` 는 rnd==2 에서 `checks` 만 돌려주고 `lblock`(local block)은 버린다 → `err` 가 `""`.
- `run.end()` → `finish()` → `ledger.build_status` 가 `entry["error"]` 를 그대로 `status.json` 에,
  `alerts.record(..., str(entry.get("error"))[:160])` 가 그 값을 `queue/alerts/latest.json` `reason` 에 넣는다.
  즉 **`entry["error"]` 만 채우면 두 필드가 함께 해결된다.**

## 2. 오늘 `naver_1030` 23분(1421.5초) 지연 진단

결론: **qwen3:14b 감수/수정 왕복 타임아웃이 아니라 safe 모드의 결정론 지터 대기 21분이다.**

근거:
- `status.json` `naver_1030`: `circuit="safe"`, `started_at=10:30:01`, `finished_at=10:53:43`, `duration_sec=1421.5`.
- `run.py` `run_slot`: `t0 = time.time()` 을 guard **뒤 지터 대기 전**에 잡고 `duration_sec = time.time() - t0` 로 끝낸다.
  safe 모드는 `mode_policy.safe = {slots:["naver_1030"], jitter_min:25}` 이고,
  `w = random.Random(f"{day}{slot}").randint(0, min(25, 25))` 분 만큼 `time.sleep(w*60)` 을 한다.
  - `random.Random("2026-12-17naver_1030").randint(0, 25) == 21` → **1260초**.
  - 참고: `2026-12-16naver_1030` = 17분(발행 성공), `2026-12-14` = 1분.
- 남는 시간: `1421.5 - 1260 = 161.5초`. 이 안에 키워드·facts·nvidia 생성(`gen_provider="nvidia"`),
  로컬 `qwen3:14b` 검수(라운드당 1회, 최대 2라운드)와 수정 생성, 결정론 검사가 모두 들어간다.
  - `local_review.chat` 타임아웃은 300초 → 단일 타임아웃이 났다면 최소 300초가 잡혔을 것. 161.5초라 타임아웃 아님.
  - 같은 날 `blogger_0800` 은 지터 예외 슬롯(`exempt_slots`)이라 전체 123.5초 → 통상 파이프라인 ~2분과 일치.
- 다만 `entry`/리포트에는 지터 대기 사실이 숫자로 남지 않아 `duration_sec` 만 보고는 원인을 알 수 없다 → §3-D 로 보완한다.

## 3. 설계

### A. `draft.block_summary(block, local_block, limit=200) -> str` (신규, `blog_auto/draft.py`)

`review_failed` / `fact_check_failed` 차단 사유 1줄 요약(결정론 block + 로컬 LLM block).

- 입력: `block` = `checks["block"]` 리스트(각 항목 dict, `msg` 사용), `local_block` = `local_violations(rv, fb, slot)[0]` 리스트(각 항목 `rule_id`, `quote`, `fix`).
- 항목 문자열:
  1. 결정론 block: `v["msg"]` (빈 값이면 건너뜀).
  2. 로컬 block: `quote` 가 있으면 `"{rule_id} '{quote[:24]}'"` + (`fix` 가 있으면 `" → {fix[:40]}"`),
     `quote` 가 없고 `fix` 가 있으면 `"{rule_id} {fix[:40]}"`, 둘 다 없고 `rule_id` 만 있으면 `"{rule_id}"`.
- 각 항목의 연속 공백·줄바꿈은 공백 1칸으로 접고(`" ".join(s.split())`), 빈 항목 제거, **정규화 후** 순서 유지 중복 제거.
- `"; "` 로 이어 붙이고, `limit` 글자로 자른다(기본 200). `block`/`local_block` 이 비면 `""`.
- 한 줄 보장(개행 없음).

### B. `draft._make_draft` 실패 반환에 키 2개 추가 (`blog_auto/draft.py`)

`rnd == 2` 의 실패 반환(`fact_check_failed` / `review_failed`)에:

```python
"local_block": lblock,
"block_summary": block_summary(ck.get("block"), lblock),
```

- `lblock` 은 그 시점의 값(마지막 보강 시도 후 `local_violations` 재계산값)을 그대로 쓴다.
- 맨 끝의 도달 불가한 `return {"draft": draft, "status": "review_failed", "checks": None, ...}` 에도
  `"local_block": [], "block_summary": ""` 를 넣어 형태를 맞춘다.
- 성공(`status == "ok"`) 반환은 그대로 둔다.

### C. `run._pipeline` 실패 분기에서 `error` 채우기 (`blog_auto/run.py`)

현재:
```python
err = "; ".join(v["msg"] for v in (res.get("checks") or {}).get("block", []))[:200]
if not err and res.get("error"):
    err = _mask(res["error"])[:300]
```
변경:
```python
err = res.get("block_summary") or "; ".join(v.get("msg", "") for v in (res.get("checks") or {}).get("block", []))
err = _mask(err)[:200]
if not err and res.get("error"):
    err = _mask(res["error"])[:300]
```
- `llm_unavailable` 은 `block_summary`·`checks` 가 없으므로 기존처럼 `res["error"]`(마스킹) 로 간다.
- `res["status"] != "ok"` 뒤 `end(STATE_FOR[res["status"]], res["status"], err)` → `entry["error"] = err`.
- 이후 기존 경로 그대로: `finish()` → `ledger.build_status` → `status.json` 슬롯 `error`,
  `alerts.record(kind, slot, str(entry["error"])[:160], ...)` → `queue/alerts/latest.json` `reason`.
  **`blog_auto/alert.py`, `studio/alerts.py` 는 수정하지 않는다**(이미 `detail=err` 를 드라이브 오류 파일에 남김).
- 이미지 뒤 재검사 `ck2["block"]` 경로(`review_failed`)는 msg 가 이미 채워지므로 그대로 둔다.

### D. 지터 기록 보완 (`blog_auto/run.py`)

- `entry` 초기 dict에 `"jitter_wait_min": 0, "work_sec": 0` 추가.
- `run_slot` 지터 블록에서 `w` 계산 직후(수면 전) `entry["jitter_wait_min"] = int(w)`.
  - 지터 대상이 아니거나 `w == 0` 이면 0 그대로.
- `end()` 안 `duration_sec` 계산 다음 줄:
  `entry["work_sec"] = max(0.0, round(entry["duration_sec"] - entry.get("jitter_wait_min", 0) * 60, 1))`
  → `status.json`·리포트에 자동 포함되어 "총 1421.5초 중 지터 21분, 실제 작업 161.5초"가 보인다.

## 4. 불변 조건

- `blog_auto/config/blog_auto_schedule.json`(`mode_policy.safe = {slots:["naver_1030"], jitter_min:25}`, `exempt_slots`) 불변.
- safe 모드 판정·`CHK-SAFE-LINK`·M-001~M-006·F-xxx 게이트·`local_violations` 규칙 불변.
- 드라이런(`--dry-run`)은 `finish` 에서 조기 반환 → status.json 미변경 유지.
- `local_review.chat` 타임아웃(300s) 등 감수 로직은 바꾸지 않는다(타임아웃 아님으로 진단).

## 5. 테스트 계약 (`tests/test_blog_auto_395_fail_reason.py`, 8개)

1. `test_block_summary_joins_checks_block_with_local_violations` — 결정론 msg + 로컬 `F-002 '...' → ...` 를 `"; "` 로 이은 정확한 1줄.
2. `test_block_summary_single_line_dedupe_and_limit` — 줄바꿈·중복 정규화, 빈 입력 `""`, `limit` 자르기, quote만 있는 로컬 항목.
3. `test_draft_local_violation_failure_has_block_summary` — `checks.block == []` 이고 LLM 위반만 block 인 경우 `status=review_failed`, `local_block` 1건, `block_summary` 에 `F-002`·quote 포함, 개행 없음, ≤200자, gen 2회.
4. `test_draft_fact_check_failure_summary_from_checks_block` — M-001 단독이면 `fact_check_failed`, `local_block == []`, `block_summary` 에 `근거 없는 숫자`·`9,876원`.
5. `test_run_slot_puts_block_reason_into_status_error_and_alert_reason` — normal 모드 publish 실행: `entry.error`·`status.json` `slots.naver_1030.error`·리포트 `error`·`queue/alerts/latest.json` `reason`(=[:160]) 에 `F-002` 사유. `jitter_wait_min == 0`, sleep 미호출, `work_sec == duration_sec`.
6. `test_run_slot_puts_fact_check_reason_into_status_and_alert` — M-001 실패: `state=failed`, `error_code=fact_check_failed`, status/alert에 `근거 없는 숫자`·`9,876원`.
7. `test_safe_mode_jitter_recorded_and_work_sec_excludes_it` — 2026-12-17 `naver_1030` safe publish: sleep 이 `[21*60]`, `jitter_wait_min == 21`, `work_sec == max(0, round(duration_sec - 1260, 1))`, 리포트·status 에 동일 기록.
8. `test_safe_mode_policy_unchanged` — `mode_policy.safe.slots == ["naver_1030"]`, `jitter_min == 25`, `normal.jitter_min == 0`, `exempt_slots == ["magazine_sat", "blogger_0800"]`.

(총 8개 — 위 목록 기준.)

## 6. 구현 지시서

무료 체인(`python -m studio.fallback_coder --task ...`)이 아래 청크를 순서대로 수행한다.
`docs/specs/395_coder_tasks/T1_draft_block_summary.txt` → `T2_run_fail_reason_jitter.txt`.
