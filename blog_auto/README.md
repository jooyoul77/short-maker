# blog_auto
제미나이(작성)·Ollama(검수)·Python(실행)으로 네이버 3편·토 매거진·구글 블로거를 자동 발행. 기본은 드라이런, 스케줄러만 `--publish`. 자세히는 `docs/blog-auto.md`.
```
studio\.venv\Scripts\python.exe -m blog_auto.run --slot naver_1030 --dry-run
studio\.venv\Scripts\python.exe -m blog_auto.feedback --add "룰" --scope all
studio\.venv\Scripts\python.exe -m blog_auto.selftest --no-claude
```

## 2026-12-23 수리 (Test, 발행·삭제·비공개 전환 없음)
- **6일 무기록 원인**: 스케줄러(`blog-auto`)는 매일 돌았다. #399 이후 `run_blog_auto.bat` 이 `--due`(드라이런)만 돌리고, 드라이런은 `finish()` 가 ledger/status 를 건드리지 않아 "기록 0건"으로 보였다. 실제로는 매일 초안이 `review_failed`(글자수 781~961자)·`facts_failed` 로 끝났다. → `state/runs.jsonl`(드라이런 포함 전 실행 기록) + `python -m blog_auto.watchdog`(시간 지났는데 성공 기록 없으면 초안 재실행, 하루 2회까지, `heartbeat.json`) 를 bat 에 연결.
- **781자·표 누락 원인**: `USE_TYPED_ROUTER`·`BLOG_PARITY` 둘 다 꺼짐 + 통짜 프롬프트 1방 → 무료 LLM 이 짧게 끊음. → `sectioned.py`: 메타 1칸 + 6단 소제목 6칸 + 비교표 1칸을 각각 작은 JSON 으로 받아(칸별 글자 하한·금지어 검증, 실패 칸만 재시도) 코드가 병합. 실패하면 기존 통짜 경로로 폴백. 끄기 `BLOG_SECTIONED=0`.
- **회수**: `python -m blog_auto.retract --status|--plan|--apply <url|logNo>`. `--apply` 는 `--confirm <logNo>` 가 있고 전환 후 비공개 재확인이 될 때만 ledger(`retracted`)·status·published.md 를 동기화한다. 삭제 기능 없음.
