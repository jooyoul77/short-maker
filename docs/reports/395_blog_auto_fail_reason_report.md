# #395 blog_auto 실패 사유 1줄 요약 + safe 지터 기록 보고

1. 시작 HEAD 37a4d49 (main). 끝 커밋은 push 후 `git log -1` 참고.
2. 바뀐 파일: blog_auto/draft.py, blog_auto/run.py, docs/specs/395_coder_tasks/T1_draft_block_summary.txt(재시도용 지시 보강), 이 보고서.
3. 신규 테스트 8 passed. 기존 blog_auto 테스트 8개 파일 70 passed (test_blog_auto_alert_295.py 는 리포에 없어 제외; alert 관련 파일 glob 도 0건).
4. `python -m blog_auto.selftest --no-claude` 이상 없음 (인자 없이는 usage 가 나와 --no-claude 로 실행).
5. safe 모드 불변: blog_auto_schedule.json / alert.py / studio/alerts.py / 테스트 파일 diff 없음.
6. 오늘 naver_1030 23분 지연: safe 지터 21분(1260초) + 실제 작업 약 161.5초. qwen3 타임아웃 아님. 이제 jitter_wait_min / work_sec 로 기록됨.
7. 남은 위험: 로컬 LLM 위반 quote 24자·fix 40자·전체 200자 자름, 문장이 길면 잘림.
8. 청크 내역: T1 은 무료 코더 2회(최초+재시도) 모두 "턴 상한 6" 으로 실패 — block_summary 함수만 추가하고 _make_draft 반환문 2곳은 못 고쳤다. T2 는 1회 실행에 턴 상한으로 끝났고 entry 필드·지터 기록·work_sec 까지만 적용, 실패 err 의 block_summary 반영은 못 했다. CLAUDE.md 예외(무료 체인 2회 실패 시 최소 패치)에 따라 클로드가 직접 최소 패치: draft.py 반환문 키 2개(local_block, block_summary) + 도달불가 반환문, run.py err 한 줄. 재시도 1회 상한 때문에 T2 재실행은 하지 않았다.
