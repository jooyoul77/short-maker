# 396 claim_check — 반증 게이트 + 3분류 근거 표

근거: `docs/reports/builderjoshkim_channel_audit_20261221.md` P1(반증 요청)·P2(근거 표). 범위: **Test 환경만**, Prod 무인 배포 금지.

## 모듈 `ai_gateway/claim_check.py`
- `build_prompt(text: str, facts: list[dict]|None) -> str` — "이 대본의 숫자·단위·인과가 틀렸다는 걸 증명해 봐" 반증 프롬프트. JSON 만 출력하도록 강제.
  응답 스키마: `{"claims":[{"text","kind":"official|computed|assumed","source","formula","issue":"none|contradiction|unsupported|rounding|unit","fix"}]}`
- `parse_response(raw: str) -> list[dict]` — 코드펜스·앞뒤 잡글 허용, 파싱 실패 시 `[]`. kind/issue 정규화(모르는 값 → `assumed`/`unsupported`).
- `run_claim_check(text, facts=None, *, generate=None) -> dict`
  - `generate(prompt)->{"text":str|None,...}` 주입 가능(기본 `studio.gemini_text.generate`, 무료 체인, 클로드 호출 없음).
  - 반환 `{"ok", "skipped", "claims", "flags", "table", "error"}`. 모델 실패/빈 응답은 `skipped=True, ok=True`(게이트가 막지는 않음, 경고만) + `error`.
  - `flags` = issue != none 인 항목(`contradiction`·`unit`·`rounding`·`unsupported`). `ok` = `contradiction`/`unit` 이 없을 때.
  - 대본에 핵심 숫자가 없고 facts 도 없으면 모델을 호출하지 않고 `skipped=True`.
  - 입력 `facts`(research_facts.json 형식)에 있는 숫자는 출처가 확정된 `official` 로 보정한다(모델이 `assumed` 로 쓴 경우 승격, 근거 `source` 채움).
- `apply_fixes(text, claims) -> (text, applied)` — issue 가 `contradiction`/`unit` 이고 `fix` 가 있으며 `text` 가 대본에 **그대로 1회 존재**할 때만 치환. 그 외는 건드리지 않는다. 호출자가 명시적으로 `auto_fix=True` 일 때만 쓴다.
- `render_table(claims) -> str` — 마크다운 표. 열: 구분(공식값/계산값/가정값)·주장·출처/산식·검수. 가정값·flag 항목은 "사람 재검토" 표시.
- CLI: `python -m ai_gateway.claim_check 대본.txt [research_facts.json]` → 표 출력, flag 가 contradiction/unit 이면 종료 1.

## 연동 (Test 한정)
- `scripts/generate_issue_script.py` 의 시안 생성 직후 `CLAIM_CHECK=1` 환경변수일 때만 호출(기본 꺼짐). 결과 표를 시안 리포트에 덧붙인다. `normalize_tts_text`·STANDARDS 규칙은 건드리지 않는다.
