# gui_agent_v1 (Test 전용, Prod 무수정)
눈 perception.py (multimon 캡처 + OmniParser) → 뇌 planner.py (Ollama gemma4:12b, 2회 실패 시 Escalate) → 손 action_backend.py (기본 lite SendInput, `BACKENDS` 에 Cua/UFO² 등록으로 교체, 환경변수 GUI_AGENT_BACKEND) → 기억 skill_runner.py (skills/*.json 재생·learn·logs/process_events.jsonl).
실행: `studio\.venv\Scripts\python.exe Test\gui_agent_v1\skill_runner.py run coupang_save_html`
안전: 결제·계정삭제·발행·캡차 단어 거부, 차단 제목 감지 시 중단, 마우스 (0,0) 비상정지.
터미널: `terminal_tool.py` — `run_cmd`/`classify_result`/`run_and_judge`(subprocess 직통, 0토큰, 위험명령 차단, process_events.jsonl 기록). action_backend 기본 후보 메모: Cua Driver 0.86(#8048939904).
백그라운드(v2): bg_backend.py — 눈 UFO² UIA(uia_cli.py) + 손 Cua Driver(bg_* op), 기본 GUI_AGENT_BACKEND=auto(실패 시 lite 폴백). 스모크 `python bg_smoke.py`(계산기, 커서·포커스 불변). 캡차·로그인·2단계 UI 감지 시 SafetyStop.
매뉴얼(v2 확장): manual_recorder.py — 테스트 VM 전용(vm_ok=True/MANUAL_RECORDER_VM=1). step() 마다 스크린샷+빨간박스+번호배지, steps.jsonl 기록, build() 로 단일 manual.html(이미지 내장)+manual.md. IP·계정·비번·이메일 마스킹, 외부 전송 없음. 테스트 tests/test_manual_recorder.py.
