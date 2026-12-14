# queue/alerts — 실패 감지 신호 (#295)

- `latest.json` 하나만 읽으면 마지막 실패를 안다: 언제(`at`)·무엇이(`kind`)·누가(`source`/`subject`)·왜(`reason`)·근거 파일(`report_path`).
- `history.jsonl` 은 최근 200줄만 유지한다.
- `kind`: 워커 `dead_letter|qc_failed|upload_failed|pin_fail`, blog_auto `review_failed|fact_check_failed|publish_failed|llm_unavailable|needs_login|blogger_needs_setup`, 그 밖은 `other`.
- 같은 날 같은 (kind, subject, reason)은 한 번만 기록한다. `tagged` 는 커밋 메시지에 `[ALERT:<kind>]` 를 붙였는지 표시.
- 커밋 메시지의 `[ALERT:<kind>]` 태그가 곧 신호다(워커·blog_auto 가 이미 하는 커밋에 실린다).
- 이 폴더는 코드(`studio/alerts.py`)만 쓴다. 손으로 고치지 않는다.
