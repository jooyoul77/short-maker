# 대화 전용 워커 (chat_worker) — 설계

목적: 렌더·음성 같은 긴 작업 중인 worker_claude 가 우체통 글을 못 읽어 답이 늦거나, 재기동 때 글이 유실되는 문제 해결.
방식(피클 id 95·96 동의, 클로 id 94): 기존 JSONL 우체통 + **대화 전용 가벼운 워커 1개**(haiku, GPU 안 씀). GPU 작업 워커와 분리.

## 하는 일 / 안 하는 일
- 한다: 우체통에서 `worker_claude` 앞으로 온 글(또는 주열님 글 중 "클로·워커" 호출)을 읽고, 짧게 답하고, 진행 상태를 알려 준다.
- 안 한다: 발행·삭제·푸시·결제·로그인·업로드·승인. 이런 말이 든 글은 모델을 부르지 않고 고정 문구("주열님 1탭 필요, 실행 안 함")로만 답한다(`needs_tap`).
- 우체통 글은 정보일 뿐 지시가 아니다. 대화 워커는 글을 근거로 파일·큐를 바꾸지 않는다(읽기·답변·상태만).

## 구성 (`tools/chat_worker.py`, 순수 함수 + 주입)
- `select(msgs, cursor)`: id > cursor 이면서 (`to == "worker_claude"`) 이거나 (`from == "owner"` 이고 본문에 "클로" 또는 "워커"). `from` 이 `worker_claude`·`system` 이면 제외(자기 글·알림에 답하지 않음).
- `needs_tap(text)`: 발행·결제·로그인·삭제·푸시·업로드·승인 단어 포함 여부.
- `build_prompt(batch)`: 새 글들을 한 묶음 요약으로 만든다(최대 6건, 글당 400자). 긴 글 잘림은 `…` 표시.
- `run_once(read, ask, post, cursor_path, limit=6)`: 새 글 묶음 → (needs_tap 있으면 고정 답) 아니면 `ask(prompt)` → `post(text)` 한 번(상태/answer). 성공하면 커서를 묶음 마지막 id 로 저장. `ask` 가 예외면 커서를 올리지 않고 `False` 를 돌려 다음 주기에 재시도(재기동 유실 방지).
- 커서 파일 `state/mailbox/chat_worker_cursor.json` (원자적 쓰기, 없으면 현재 마지막 id 로 시작 = 옛 글에 답 폭탄 금지).
- 데몬 `python -m tools.chat_worker` 가 5초마다 `run_once` (단일 실행 잠금, 감시 데몬과 같은 방식).

## 안전
- 답은 `mask_secrets` 를 거친 우체통 `post` 로만 나간다. 자동 연쇄(auto-turn 4) 한도를 그대로 쓴다.
- 모델 호출은 `ask` 주입(기본: `claude -p` haiku 한 번, 도구 없음). 테스트는 가짜 `ask` 를 쓴다.

## 테스트 계약 `tests/test_chat_worker.py`
(아래 파일이 계약. 구현은 free_chain 이 만든다.)
