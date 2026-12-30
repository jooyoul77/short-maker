# ship — Test → QA → Prod 승격 한 줄 도구 (2026-12-30)

목적: 오늘 손으로 19번 반복한 절차(QA 통과 확인 → 겹침·유휴 검사 → 태그 → main 빨리감기 → QA 폴더 동기화 → 워커 재기동 → 확인)를 한 명령으로 묶는다.
재사용: `tools/promote.py` 의 `next_tag`·`is_idle`·`qa_marker`. 새로 만드는 것은 판단 함수 3개와 조립(main).

## 순수 함수 (테스트 계약: tests/test_ship_plan.py)
- `overlap(changed, dirty) -> list[str]`: 두 목록의 교집합(정렬). Prod 의 미커밋·미추적 파일을 덮어쓰지 않기 위한 검사.
- `worker_restart_needed(changed) -> bool`: 바뀐 파일 중 워커가 import 하는 운영 코드(`studio/`·`ai_gateway/`·`tools/` 아래 `.py`, `tests/` 제외)가 있으면 True.
- `plan(qa_sha, head_sha, idle, changed, dirty) -> dict(ok, reason)`: 이유 우선순위
  `nothing_to_ship`(changed 비어 있음) → `qa_not_passed`(qa_sha != head_sha) → `not_idle` → `overlap:<파일,…>` → ok.

## 조립 규칙
- 푸시·`queue/` 접근·외부 발행 없음. 실패 시 태그·병합 전에 멈춘다(롤백할 것이 없다).
- 병합 후 검증 실패(워커 상태 파일 갱신 없음)는 롤백 안내를 출력한다(`git reset` 은 하지 않는다 — 규칙상 금지, 태그로 사람이 복원).
- 워커 재기동은 `is_idle` 이 True 일 때만(plan 에서 이미 보장).
