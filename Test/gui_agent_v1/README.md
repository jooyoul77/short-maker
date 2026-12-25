# gui_agent_v1 (Test 전용, Prod 무수정)
눈 perception.py (multimon 캡처 + OmniParser) → 뇌 planner.py (Ollama gemma4:12b, 2회 실패 시 Escalate) → 손 action_backend.py (기본 lite SendInput, `BACKENDS` 에 Cua/UFO² 등록으로 교체, 환경변수 GUI_AGENT_BACKEND) → 기억 skill_runner.py (skills/*.json 재생·learn·logs/process_events.jsonl).
실행: `studio\.venv\Scripts\python.exe Test\gui_agent_v1\skill_runner.py run coupang_save_html`
안전: 결제·계정삭제·발행·캡차 단어 거부, 차단 제목 감지 시 중단, 마우스 (0,0) 비상정지.
터미널: `terminal_tool.py` — `run_cmd`/`classify_result`/`run_and_judge`(subprocess 직통, 0토큰, 위험명령 차단, process_events.jsonl 기록). action_backend 기본 후보 메모: Cua Driver 0.86(#8048939904).
