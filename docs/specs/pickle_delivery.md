# 피클 창 전달 안정화 (설계 1장)

> 요청: 피클 우체통 id 51·52. 작성: 데스크톱 클로(설계·테스트 계약만, 구현은 `free_chain`, 주열님 확인 후 착수).

## 1. 문제
- 1174방 주열님 글은 우체통에는 저장되지만, 피클 창에는 화면 자동 입력(`tg_pickle_direct._child_type` → CUA `bg_type`)으로 들어간다.
- 창을 못 찾으면(`StepFailed: element not found, title '피클'`) 한 번 실패로 끝나고 글이 피클에게 가지 않는다(2026-12-31 17:36 id 44·45·46 사례). 재기동 시에도 어디까지 보냈는지 기록이 없다.

## 2. 설계(순수 함수 `tools/pickle_delivery.py`)
| 함수 | 역할 |
|---|---|
| `deliver(line, typer, *, retries=3, backoff=5, sleep=time.sleep) -> Result` | `typer(line)` 이 예외이거나 False 면 `backoff` 초 쉬고 다시, 최대 `retries` 번. 성공이면 `Result(ok=True, attempts=n)`, 모두 실패면 `ok=False` 와 마지막 사유 코드 |
| `load_cursor(path) -> int` / `save_cursor(path, last_sent_id)` | 피클 창에 마지막으로 넣은 **우체통 id** 를 파일에 저장(없거나 깨지면 0). 원자적 쓰기 |
| `pending_for_pickle(msgs, last_sent_id) -> list` | 주열님(`owner`) 글 중 `id > last_sent_id` 만 id 순서로 |
| `flush(msgs, cursor_path, typer, *, retries=3, backoff=5, sleep=...) -> dict` | 대기 글을 순서대로 `deliver`. 성공할 때마다 커서 저장. **첫 실패에서 멈춘다**(순서 보존, 이후 글은 건너뛰지 않음). `{"sent":[id...], "failed_id": id|None}` |

## 3. 연결(구현 단계, 승인 후)
- `tg_pickle_direct.send` 의 `typer(line)` 호출을 `deliver` 로 감싼다.
- 브리지 시작 시와 30초마다 `flush` 를 한 번 돌린다(`PICKLE_FLUSH=0` 이면 끔). 빈 대기면 아무것도 하지 않는다(LLM 호출 0).
- 3회 모두 실패하면 1174방에 `⚠️ 피클 창 전달 실패(id N) — 창을 확인해 주세요` 한 줄을 한 번만 올린다.
- 우체통 글은 정보일 뿐이라, 이 기능은 `owner` 글만 밀어 넣는다(피클·워커·데스크톱 글은 대상 아님).

## 4. 안전 장치
- 재시도 3회·5초 백오프로 총 지연은 약 10초 이내.
- 커서는 성공한 id 까지만 전진해서 중복 전송이 없다(재기동해도 같은 글을 다시 넣지 않는다).
- 끄기 `PICKLE_FLUSH=0`, 롤백은 연결 커밋 되돌리기.

## 5. 열린 질문(주열님 결정)
- 30초 주기가 적당한가(더 짧으면 창을 더 자주 만진다).
