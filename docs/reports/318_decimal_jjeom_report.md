# #318 소수점 '쩜' 발음 확정 보고서

- 실행 head: 7a37748 (기준 eea0149 이후). 바꾼 파일: tts_numbers(+6/-5)·quality_gate(4줄)·script_pronounce_guard(+2)·fact_check(1줄)·STANDARDS(1줄)·stats_longform/selftest(3줄)·테스트 4파일.
- 기준선: 4파일 `1 failed, 64 passed` (test_split_long_scenes — 기존 실패).
- 검증(12파일): `1 failed, 243 passed` — 실패는 test_split_long_scenes(기존)뿐. `stats_longform.selftest` 전부 OK.
- to_spoken (기본 | natural): 3.5%→삼쩜오 퍼센트 | 같음 · 1,327.7원→천삼백이십칠쩜칠원 | 천삼백이십칠쩜칠 원 · 1.50%→일쩜오 퍼센트 · 4.00~4.25%→사~사쩜이오 퍼센트 · -5.36%→-오쩜삼육 퍼센트 | 마이너스 오쩜삼육 퍼센트 · 문장→`영쩜이오 퍼센트포인트 올려 사쩜이오 퍼센트가 됐어요.`
- 게이트: `[[19.4], [4.25], [2.7], [1327.7], [19.4], [105.76]]`
- 참고(§0 C): `사쩜이`(4.2)는 게이트의 기존 접두 일치 규칙(numbers_match, 4.25≈4.2)으로 `사점이`와 똑같이 통과한다. 지시서 기대(`number_misread`)와 달라 임계값을 건드리지 않고 그대로 뒀다. `사쩜삼`(4.3)은 `number_misread`로 잡힌다.
- 남은 것: 제품 쇼츠 경로(`script_pronounce_guard._read_decimal`·`voice_plan`)는 아직 `점` — 통일은 다음 작업에서 결정.
