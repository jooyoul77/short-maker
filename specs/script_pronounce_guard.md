# script_pronounce_guard — 화면 대본 → TTS 구어체 변환·숫자 보존 검사 (작업 #171)
module: studio/tools/script_pronounce_guard.py
allowed_imports: re, sys, typing
max_lines: 200
min_tests: 10
python: 3.11+
stdlib_only: true

## 목적
화면에 띄우는 원문은 그대로 두고, TTS가 읽을 문장만 아나운서 구어체로 바꾼다. 바꾼 문장이 원문의 핵심 숫자를 빠뜨리거나 다른 숫자로 왜곡하지 않았는지 검사한다. 저장소의 다른 모듈을 import 하지 않는 독립 모듈이다.

## 공개 함수(시그니처 원문)
- `def normalize_for_tts(text: str) -> str`
- `def read_clock_hours(text: str) -> str` (작업 #195)
- `def clock_hours(text: str) -> list[int]` (작업 #195 — 게이트가 '두 시'와 '2시'를 같은 값으로 세게)
- `def verify_numbers_preserved(display_text: str, spoken_or_stt_text: str) -> dict`
- `def guard_script_lines(lines: list[str]) -> list[dict]`

## normalize_for_tts 규칙
1. 사전 단어를 먼저 치환: `5G`→`파이브쥐`, `USB`→`유에스비`, `FOMC`→`에프오엠씨`.
2. 숫자 토큰은 `\d[\d,]*(?:\.\d+)?` + 바로 뒤 단위(최대 1개)로 본다. 정수는 한자어 수사로 읽고, `일`은 십·백·천·만·억 앞에서 생략한다(`10,000`→`만`, `1,234`→`천이백삼십사`). `억`·`만` 묶음 사이에는 공백 1칸을 둔다(`96,800`→`구만 육천팔백`).
3. 소수는 정수부 + `점` + 소수 각 자리(공백 없이)로 읽는다(`4.25`→`사점 이오`). 읽기 전에 소수 끝의 0을 지운다(`4.00`→`사`, `3.40`→`삼점 사`).
4. 고유어 수사 단위(1~99): `명`·`개`·`시간`·`살`·`마리`·`권`·`병`·`잔`·`대`(`18명`→`열여덟 명`, `3시간`→`세 시간`, `2개`→`두 개`, `20명`→`스무 명`, `45명`→`마흔다섯 명`). 100 이상이면 한자어로 읽는다.
5. 단위 읽기(숫자와 단위 사이 공백 1칸): `%`→`퍼센트`, `bp`→`비피`, `mAh`→`밀리암페어`, `℃`·`°C`→`도`, `kg`→`킬로그램`, `km`→`킬로미터`, `GB`→`기가바이트`, `MB`→`메가바이트`. `건`·`원`·`회`·`번`·`년`·`월`·`일`·`분`·`초`는 글자 그대로 두되 숫자와 공백 1칸.
6. 시각 `1시`~`12시`는 고유어 수사로 읽는다(`2시`→`두 시`, `12시`→`열두 시`). 정규식 `(?<!\d)(1[0-2]|[1-9])시(?!간|리즈|장|작|점|설|대|기|험)` — `24시간`·`2시간`·`2시리즈`·`2시장`·`13시`는 건드리지 않는다. 화면 자막은 `2시` 그대로.
7. 그 밖의 글자·공백은 그대로 둔다. 예시 표의 값을 하드코딩하지 말고 위 규칙으로 계산한다.

## verify_numbers_preserved 규칙
- display_text에서 숫자 토큰 `\d[\d,]*(?:\.\d+)?`을 순서대로 뽑아 정규화한다(쉼표 제거, 소수 끝 0 제거: `4.00`→`4`, `10,000`→`10000`).
- spoken 쪽은 공백·줄바꿈을 모두 지운 문자열로 비교한다.
- 값마다 후보 표기를 만들어 하나라도 들어 있으면 보존으로 본다: ①원문 숫자(`18`·`4.25`) ②한자어 읽기(`십팔`) ③1~99면 고유어 읽기(`열여덟`) ④소수면 `사점이오` 꼴.
- 반환은 정확히 `{"ok": bool, "expected_numbers": [...], "missing": [...]}`. `missing`은 빠지거나 왜곡된 값(정규화 문자열). 숫자가 없으면 `{"ok": True, "expected_numbers": [], "missing": []}`.

## guard_script_lines 규칙
- 각 줄마다 `{"display": 원문 줄, "spoken": normalize_for_tts(원문 줄), "ok": verify_numbers_preserved(원문 줄, spoken)["ok"]}` 를 순서대로 담아 같은 길이의 리스트로 돌려준다.

## 입출력 예 (테스트에 그대로 넣는다)
| 입력 | normalize_for_tts 출력 |
| 4.00% | 사 퍼센트 |
| 4.25% | 사점 이오 퍼센트 |
| 3.4% | 삼점 사 퍼센트 |
| 10,000mAh | 만 밀리암페어 |
| 96,800건 | 구만 육천팔백 건 |
| 18명 | 열여덟 명 |
| 3시간 | 세 시간 |
| 2개 | 두 개 |
| 20명 | 스무 명 |
| 1,234 | 천이백삼십사 |
| 5G | 파이브쥐 |
| USB | 유에스비 |
| FOMC | 에프오엠씨 |
| 25℃ | 이십오 도 |

## verify 예시
- `verify_numbers_preserved("4.00%", "사 퍼센트")` → ok True, expected_numbers ["4"], missing []
- `verify_numbers_preserved("18명", "열일곱 명")` → ok False, missing ["18"]
- `verify_numbers_preserved("10,000mAh", "만 밀리암페어")` → ok True
- `verify_numbers_preserved("4.25%", "4.25퍼센트")` → ok True

## 금지
- allowed_imports 밖 top-level import 금지. `print`·`eval`·`exec`·`__import__`·네트워크·환경변수·절대경로 금지.
- 예시 표를 if/elif 로 하드코딩하지 말 것. 테스트는 `tmp_path` 말고 파일을 쓰지 않는다.
- 확인 안 된 API를 지어내지 말 것.

## 출력 형식
`# === MODULE ===` 아래 ```python 블록 하나, `# === TEST ===` 아래 ```python 블록 하나. 다른 말 금지.
