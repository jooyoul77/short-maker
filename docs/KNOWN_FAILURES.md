# 알려진 기존 실패 테스트 (2026-12-14 `a37a18e` 기준)

아래 4건은 이 날짜의 `main` 에서 **이미** 실패한다. 발음·숫자·자막 작업을 이 목록 때문에 멈추지 않는다.
고치는 것은 대본·기대값 판단이라 별도 지시서로 다룬다.

| 테스트 | 증상 | 원인 |
|---|---|---|
| `tests/test_issue_subs_anchor_pauses.py::test_natural[5.36%-…]` | 기대 `오 점 삼육 퍼센트`, 실제 `오 점 삼 육 퍼센트` | `ai_gateway/tts_numbers.to_spoken(natural=True)` 의 소수부 한 자씩 읽기 규칙에 테스트 기대값이 맞춰지지 않음 |
| `tests/test_issue_subs_anchor_pauses.py::test_natural[-5.36%-…]` | 위와 같음(마이너스) | 같음 |
| `tests/test_issue_subs_anchor_pauses.py::test_tts_text_natural` | 위와 같음 | 같음 |
| `tests/test_natural_script_judge.py::test_nat_golden_trailer` | 기대 `verdict=fail`, 실제 `warn` | `#299` 트레일러 대본 개편 뒤 골든 기대값 미갱신 |
