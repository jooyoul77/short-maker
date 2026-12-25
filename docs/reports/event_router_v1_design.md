# event_router v1 설계서 (실시간 이벤트 관제탑)

> 작성 2026-12-26 · 요청 #8069283708 · **설계서만**. `Prod` 워커(PID 35576) 변경·중단 금지.
> 내일 `3트랙 병렬 설계서`(#8069134282)와 합쳐 `Test/`부터 착수.

## 0. 목표 흐름
다이브(작업 현장)에서 이벤트 발생 → **즉시 쏨** → 피클이 판단 → 주열님과 대화.
router 는 "감지 → 0원 1차 조치 → 표준 이벤트화 → 3개 어댑터 전송" 만 한다. 판단은 피클 몫.

```
worker/dive/adb/gate ──emit()──▶ event_router ──▶ 1차 자동조치(0원)
                                      │ (표준 JSON, dedup)
                      ┌───────────────┼────────────────┐
                 Telegram          GitHub #1        Webhook stub
               (1초, 이미지+3줄)   (영구기록·5분감시)   (비활성)
```

## 1. 표준 이벤트 JSON (1종)
```json
{
  "event_id": "sha1(source|type|task_id|state_hash)[:16]",
  "ts": "2026-12-26T14:03:11+09:00",
  "source": "worker | dive | adb | gate",
  "type": "done | error | stuck | need_human | published",
  "task_id": "claude_task_chat_8069283708",
  "summary_3lines": ["무엇이 됐나", "결과/원인", "다음 한 가지"],
  "artifacts": ["D:/shorts_preview/x.mp4", "docs/reports/y.md", "shots/z.png"],
  "suggested_next": "approve | retry_once | open_log | ask_juyeol | none",
  "auto_action": {"ran": ["pytest","locked_assets"], "result": "PASS|FAIL|skipped"},
  "retry_count": 0
}
```
- `event_id` 는 **결정적 해시**(같은 상황 = 같은 id) → 중복 차단의 열쇠. 시각(`ts`)은 해시에 넣지 않는다.
- `summary_3lines` 는 정확히 3줄·쉬운 한국어, 줄당 40자 내외. `artifacts` 는 존재 확인된 경로만.
- 저장: `queue_events/events.jsonl`(append-only). `queue/` 는 워커 전용이라 **건드리지 않는다**.

## 2. 감지 → 1차 자동 조치 (집 PC 내부, 0원·0토큰)
| 트리거 | 감지 방법 | 자동 조치 |
|---|---|---|
| `done` | `shorts-queue/rendered/progress.json` 상태 변화 / done 파일 | 게이트 4종 순차 실행 |
| `error` | 워커 로그 예외·종료코드≠0 | 원인 분류 → 안전 재시도 1회 또는 `need_human` |
| `stuck` | 마지막 진척 갱신 **45분+** 정체 | 프로세스 생존·GPU 점유 확인 → 분류 |
| `published` | 업로더 결과 파일 | 전송만(조치 없음) |

**완료 시 게이트(읽기 전용, 실패해도 렌더 변경 없음):**
`pytest <관련 1~2개>`, `tools/locked_assets_gate.py`, `tools/broll_clean_gate.py`, `tools/layout_safe_gate.py`.
하나라도 FAIL → `type=error`(source=gate)로 승격, `suggested_next=open_log`. 전부 PASS → `done` + `suggested_next=approve`.
(영상 산출물이면 `quality_gate` 결과도 artifacts 에 첨부. 외부 공개 발행은 여전히 1탭 컨펌.)

**원인 분류(규칙 기반, LLM 미사용):**
| 분류 | 판별 | 처리 |
|---|---|---|
| transient | timeout·429·네트워크·일시 파일잠금 | **재시도 1회**(`retry_count`=1) |
| resource | GPU 점유·디스크 부족 | 대기 후 재시도 1회 |
| login | `needs_login`·2단계 인증 | 재시도 금지 → `need_human` |
| code/test | pytest·assert·Traceback(코드) | 재시도 금지 → `need_human` (+Test 계 롤백 규칙 안내) |
| unknown | 위에 없음 | `need_human` |
- 재시도는 **task 당 최대 1회**. 재시도 후 재실패 = 즉시 `need_human`.
- router 는 재시도를 "요청 파일 재투입"으로만 한다(워커 내부 미수정). 금전·로그인·발행 관련은 절대 자동 재시도하지 않는다.

## 3. 전송 어댑터 3종 (공통 인터페이스 `send(event) -> bool`)
1. **Telegram** — 기존 `tools/telegram_notify.py` 재사용(`send_text`·`send_video`). 이미지 첨부용 `send_photo` 만 신규(`sendPhoto` multipart, `_multipart` 재사용 약 15줄). 본문 = 3줄 요약 + `[type]` 아이콘. 대상: `done`(게이트 결과 포함)·`error`·`stuck`·`need_human`·`published`.
2. **GitHub #1** — `python scripts/github_chat_worker.py --say "요약"` 호출(기존 경로 그대로). 영구 기록이며 피클이 **5분 정각** 감시로 읽는다. 모든 비-스팸 이벤트 기록(텔레그램 제외 대상 포함 `need_human`·`error` 는 반드시). 한 댓글 = 이벤트 1개, 첫 줄에 `event_id`.
3. **웹훅 스텁** — 설정 `pickle_webhook_url`(기본 빈 값 = 비활성). 값이 있을 때만 `POST` JSON(표준 스키마 그대로, 타임아웃 5초, 실패 시 로그만):
   ```python
   def send_webhook(ev, url=cfg.get("pickle_webhook_url")):
       if not url: return False          # 현재 비활성
       req = urllib.request.Request(url, json.dumps(ev).encode(), {"Content-Type":"application/json"})
       try: return urllib.request.urlopen(req, timeout=5).status < 300
       except Exception: return False    # 전송 실패가 본 작업을 막지 않는다
   ```
   외부→피클 직통 입구가 열리면 URL 한 줄 설정 + 이 10줄로 즉시 연결.

어댑터는 서로 독립: 하나가 실패해도 나머지는 보낸다. 실패는 `events_failed.jsonl` 에 남기고 다음 주기에 1회만 재전송.

## 4. 중복·스팸 방지
- **동일 `event_id` 재발송 차단**: `sent_ids.json`(어댑터별 기록) 확인 후 전송. TTL 24h.
- **단순 접수 로그 제외**: `[chat] 작업 접수`·`[queue] poll`·`processing` 같은 중간 상태는 이벤트로 만들지 않거나 GitHub 에만 기록, **텔레그램 금지**.
- `stuck` 는 같은 task 당 45분 단위로 최대 1회(이후 `need_human` 로 한 번 승격, 반복 알림 없음).
- 동일 원인 `error` 가 10분 내 3건 이상이면 1건으로 묶어 "외 N건" 표기.
- 취침 시간대(설정)에는 `need_human`·`published` 외 텔레그램 무음(`disable_notification=true`).

## 5. 구성·파일 (Test/ 착수안)
- `studio/event_router/` : `schema.py`(검증) · `detect.py`(progress.json 폴링 60초) · `actions.py`(게이트·분류·재시도) · `adapters.py`(3종) · `dedup.py` · `cli.py`(`emit`, `selftest`)
- 별도 프로세스(분리 실행, `DETACHED_PROCESS`+로그 파일 리다이렉션). **Prod 워커와 코드 공유 없음**, 읽기 전용 감시.
- 테스트 `tests/test_event_router.py`(네트워크 불필요, 어댑터 모킹): 스키마 검증 / event_id 결정성 / dedup / 분류표 / 재시도 1회 한도 / 웹훅 비활성 시 no-op / 접수 로그 텔레그램 제외.
- 구현은 `python -m studio.fallback_coder`(무료 체인), 클로드는 스펙·테스트 계약만.

## 6. 단계별 착수 순서
1. **P0** schema+dedup+어댑터(텔레그램·GitHub)·selftest — 수동 `emit` 로 검증
2. **P1** detect(done/error) + 게이트 자동 실행
3. **P2** stuck 45분 + 원인 분류 + 재시도 1회
4. **P3** 웹훅 스텁(비활성 상태 머지) → 3트랙 설계서와 통합 후 Prod 반영은 주열님 컨펌 뒤

## 7. 미결 (주열님·3트랙 합류 때 확정)
- `dive`·`adb` 소스의 실제 emit 방식(파일 드롭 vs CLI 호출) — 3트랙 설계서와 맞춤
- 취침 시간대·무음 정책 값
- 이벤트 저장 위치(`queue_events/`) 최종 경로
