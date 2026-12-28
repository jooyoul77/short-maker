# 3마디(`올려`/`시안 다시`/`올린 거 삭제해 줘`) + 올릴 때 오류 0건 4대 장치 (주열님 2026-12-28)

구현은 `free_chain`, 클로는 이 문서·`tests/test_*.py` 계약만. 기존 보안 가드(`hard_rule_guard`)·1탭 승인·`confirm_title`·기존 공개 글 보호는 그대로.

## A. `tools/channel_current.py` — 채널별 단일 슬롯
- 파일: `state/current/<channel>.json` (channel ∈ naver_blog|blogger|naver_clip|youtube). 모든 함수 `base: Path|None` 주입(기본 `ROOT/state/current`). UTF-8, 원자적 쓰기.
- 필드: `channel, link_ok(bool), partners_link, product_id, product(bool), source_file, source_sha256, preview_sha256, state(draft|live), post_id, url, updated_at`.
- `set_draft(channel, *, source_file, product=False, partners_link=None, product_id=None, link_check=None, base=None) -> dict`
  - product=True 인데 링크/상품ID 없음, 또는 `link_check(link)` False → `ValueError("파트너스 링크 먼저")`, 파일 안 씀(시안 금지).
  - source_file 없으면 `FileNotFoundError`. state=draft, post_id/url 비움(새 작업이 슬롯을 대체).
- `mark_previewed(channel, base=None)`: 현재 source 파일 sha256 을 `preview_sha256` 로 기록(미리보기 발송 성공 직후 호출).
- `refresh_draft(channel, content: str, *, send=None, base=None) -> dict` (= `시안 다시`): 슬롯의 **같은 source_file 만 덮어쓴다**(새 파일·r2~r5 금지, 디렉터리에 파일 수 증가 0). state=draft 로 돌리고 `send(path)` 가 있고 True 를 돌려주면 `mark_previewed`. 슬롯 없으면 `LookupError`.
- `check_publishable(channel, base=None) -> list[str]` (빈 리스트=OK): 슬롯 없음 / state!=draft / 파일 없음 / 상품인데 link_ok 아님 / `preview_sha256` 없음 또는 현재 파일 sha 와 불일치("미리보기와 올릴 파일 불일치") 를 각각 문자열로.
- `record_live(channel, post_id, url, base=None)` (= `올려` 성공 기록): post_id·url 둘 다 비면 `ValueError`. state=live.
- `delete_target(channel, base=None) -> {"post_id","url","source_file"}` (= `올린 거 삭제해 줘`): state!=live 또는 post_id 없음 → `LookupError`. 이 ID 1개만 반환.
- `clear_after_delete(channel, post_id, base=None) -> bool`: 슬롯 post_id 와 같을 때만 post_id/url 비우고 state=draft, True.

## B-3. `tools/mode_contract.py` — mode 계약 단일 소스
- `MODES = ("draft","live")`. `check_mode(m) -> str`: 그 외 값 `ValueError`. `publish_mode(entry) -> str`: entry["mode"]=="live" → live; None/""/draft → draft; 레거시 콘텐츠 QA 값 `safe`/`normal`(naver_blog 큐) → draft; 나머지 `ValueError`.
- `approved_publish.exec_channel` 은 `publish_mode(entry)` 로만 mode 를 dispatch 에 넘긴다(draft 도 명시 전달). 잘못된 값이면 dispatch 호출 없이 `stage=failed`, `error_tail` 에 원인.
- `channel_ops.dispatch` 는 이미 draft|live 외 거부(유지). 계약 테스트 `tests/test_publish_contract.py` 가 전 구간 잠금.

## B-1. `tools/publish_precheck.py`
- `precheck(entry, *, validator=None, link_check=None, base=None) -> {"ok":bool,"problems":[str]}` — 버튼 발송 **전** 실제 올릴 spec 으로:
  mode 계약(publish_mode) · `validator(entry)->list[str]`(주입, 기본은 기존 `validate_post` 류가 있으면 사용·없으면 생략) · 이미지 파일 존재(`entry["images"]`·`spec["images"]`·`spec["image"]`) · 상품(`entry["product"]` 또는 `requires_partners_link`)이면 링크 OK · 채널 current.json 이 있으면 `check_publishable`.
- `tg_publish_approval.send_pending` 은 항목마다 precheck 를 호출(`precheck` 인자 주입 가능, 기본 실제), 실패면 **버튼 발송 안 함**, 상태에 `blocked[id]=원인`, 텍스트로 `🚫 발송 차단 <id>: 원인1줄` 알림(같은 다이제스트 재알림 금지). 반환 목록엔 포함 안 함.

## B-2. `tools/bridge_version.py`
- `code_hash(files=None, root=None) -> str` : 기본 파일(telegram_bridge·tg_publish_approval·channel_ops·mode_contract·publish_precheck·channel_current·approved_publish)의 sha256 합성.
- `write_running(path=None, files=None, root=None) -> dict` : 브리지 **시작 시** 메모리 해시를 `state/bridge_version.json` 에 `{pid, hash, at}` 기록.
- `check(path=None, files=None, root=None) -> {"ok":bool,"running":..,"disk":..}` : 기록 해시 ≠ 현재 디스크 해시면 ok False. CLI `python -m tools.bridge_version check` 는 ok 0 / stale 1.
- `telegram_bridge.main(run)` 시작 시 `write_running()`; 텍스트 `/version` 에 `running/disk/OK|STALE` 응답; 콜백(`pub:*`) 처리 전 STALE 이면 실행하지 않고 "코드 갱신됨 — 브리지 재기동 필요" 로 응답(옛 코드로 터지는 것 차단).
- 코드 수정 후 절차(클로): 브리지 재기동 → `bridge_version check` OK 확인.

## B-4. 실패 기록
- `approved_publish.exec_channel` 실패 시 `error_tail` 은 절대 빈 값 금지(`ensure_error_tail(rec, out)`: 비면 `원인 불명: <channel>/<action>/state=..`). 실패마다 `state/approved_publish/failures.jsonl` 에 `{id, cause(1줄), screenshot(경로 또는 null), at}` 추가(스샷은 선택적 `screenshot` 콜러블 주입, 실패해도 무시). 같은 원인 재발 방지 회귀 테스트는 `tests/test_publish_contract.py` 에 누적.
