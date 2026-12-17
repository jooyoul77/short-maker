# 리틀리 카드 제목에서 가격 제거 — 실시간 가격 배지로 일원화 (2026-12-18)

## 왜
주열님 확정: 리틀리 카드 제목에 `(가격)`을 넣지 않고 **리틀리 실시간 가격 배지**에 맡긴다
("그렇게 하도록하자 맘에들어야 가격도 보니.. 자동으로 하게 클로설계. 애들코딩").
가격은 이미 블록의 `price` 필드로 넘어가 리틀리 화면에서 배지로 표시되므로, 제목에 같은 값을
한 번 더 적으면 표기 위치가 두 곳이 되고 쿠팡 가격이 바뀔 때 제목만 옛 가격으로 남는다.

## 무엇을 바꿨나
| 파일 | 변경 |
|---|---|
| `scripts/littly_sync.py` | `strip_price_suffix()` 추가 — 제목 끝 `(11,520원)`·`[11520원]` 꼴만 떼고, `(2개입)` 같은 이름 자체 괄호는 보존. `numbered_title()` 이 이 함수를 거치므로 `--title` 로 직접 넣어도 가격이 남지 않는다. `--price` 도움말을 "실시간 가격 배지용, 제목에는 넣지 않음"으로 명시. 자체 검사 9→10종. |
| `scripts/publish_bundle.py` | `card_title()` 반환을 `[NN] {이모지} {이름}` 으로. `price` 인자는 **호환용으로 계속 받되 제목에 쓰지 않는다**(블록 `price` 필드로만 전달). 이름에 가격이 붙어 와도 `lts.strip_price_suffix` 로 제거. 도움말·docstring 갱신. |
| `tests/test_publish_bundle.py` | `test_card_title_variants` 기대값을 가격 없는 형식으로, 계획 단계 `title`/`price` 분리 검증, `--approve` 실행에서 `littly_sync.py` argv 가 `--title "[28] 까르데코 커튼"` + `--price 11520` 인지 확인. `strip_price_suffix`·`numbered_title` 전용 테스트 2건 추가. |
| `docs/specs/405_publish_bundle.md` | 3) littly 단계 제목 형식을 `[NN] 🚪 이름` 으로 정정. |
| `STANDARDS.md` §10 | 리틀리 카드 제목 규칙(가격 금지·`--price` 는 배지용) 명시. |

## 지켜진 것
- `--price` 옵션은 그대로다. 기존 호출(`91_publish_bundle_approve.bat`, 큐 작업 `--price 17860` 등)은
  손대지 않아도 되고, 값은 리틀리 블록 `price` 필드로 계속 간다.
- 다른 곳에서 리틀리 제목을 만드는 코드는 없다(전수 grep: `card_title` 사용처는 `publish_bundle.py` 하나,
  `littly_sync.py` 호출처는 `publish_bundle.run_littly`·`studio/publish_run.py --list` 뿐).

## 검증 (무료·로컬, 네트워크 0)
- `python -m pytest tests/test_publish_bundle.py -q` → **37 passed**
- `python scripts/littly_sync.py --self-test` → **10/10 통과**
- 관련 테스트 묶음(`-k "littly or publish or upload or worker or product_meta or livingpick"`) → **248 passed**
- 오프라인 실측 2건
  - `publish_bundle.py --only littly --number 30 --card-title "르젠 듀웰 미니 가습기 (17,860원)" --emoji 💧 --price 17860 --littly-fixture …` → 계획 `title=[30] 💧 르젠 듀웰 미니 가습기`, `price=17860`, `url=…?subId=lp30`
  - `littly_sync.py --title "[30] 💧 … (17,860원)" --price 17860 --offline --dry-run` → 예상 목록에 `[30] 💧 … | 가격 17860` (제목에 `(17,860원)` 없음)
- 전체 `pytest` 는 이 작업 환경에 `scipy` 가 없어 `tests/test_anchor_tuner_*.py`·`tests/test_ref_batch_384.py`·
  `control_tower_mvp/tests/test_app.py` 가 **수집 단계에서** 실패한다(이번 변경과 무관, 손대지 않은 파일).

## 워커 재시작
- **불필요.** 워커·스케줄러는 `scripts/publish_bundle.py`·`scripts/littly_sync.py` 를 실행 시점마다
  새 프로세스로 부르므로(`subprocess.run`), 다음 발행부터 바로 새 제목 규칙이 적용된다.
- 단, 집 PC에서 이미 떠 있는 장기 실행 프로세스가 `publish_bundle` 을 **import 해서** 쓰는 경우가 있으면
  그 프로세스만 재시작이 필요하다. 현재 확인된 사용처(`90/91_*.bat`, 큐 작업 `DIRECT_ARGS`, `studio/publish_run.py`)는
  모두 실행 시점 호출이라 해당 없음.

## 롤백
`git revert <이 커밋>` — `card_title()` 이 다시 `(가격원)` 을 붙인다.
