# #335 미니비서 1호기 MVP 보고서

## 만든 파일 (전부 신규, 기존 파일 수정 0)
- `studio/mini_assistant.py` — 로직(헤드리스): 엔진 라우팅, 대화 히스토리, 작업 리스트, `queue/state.json` 읽기, 스레드 실행
- `studio/mini_assistant_app.py` — tkinter 창(어두운 테마)
- `82_mini_assistant.bat` — 더블클릭 실행(`pythonw`, 콘솔 없음)
- `83_mini_assistant_build_exe.bat` — PyInstaller 가 이미 있을 때만 `.exe` 빌드(설치 시도 안 함, 없으면 건너뜀)
- `tests/test_mini_assistant_mvp_335.py` — 7개

## 실행
저장소 루트의 `82_mini_assistant.bat` 더블클릭.

## 화면
- 왼쪽: 엔진 선택(`자동 5단 무료 체인` / `로컬 Ollama 전용(0원)`), 대화창, 입력창(Enter=전송, Shift+Enter=줄바꿈)
- 오른쪽: 작업 현황(🕒대기 ⏳진행 ✅완료 ❌실패, ☐/☑ 수동 체크=더블클릭), 선택 항목 메모, 하단 `queue/state.json` 요약(10초마다 읽기 전용 갱신)
- 일반 입력 = 대화(`gemini_text.generate`). `/작업 …`(또는 `/task`, `/코드`) = `fallback_coder.run` 을 백그라운드 스레드로 실행. 진행 로그는 대화창에 흐르고 끝나면 리스트 자동 갱신. 위젯은 메인 스레드만 만지고 스레드→`queue.Queue`→`after(150ms)` 폴링.
- 로컬 전용은 `gemini_text.OLLAMA_API/OLLAMA_MODELS` 와 `_openai_chat` 만 써서(원본 수정 없음) `generate` 자리에 주입.

## 앱 상태 파일
`%LOCALAPPDATA%\mini_assistant\history.json`, `tasks.json`(저장소 밖, 환경변수 `MINI_ASSISTANT_HOME` 로 변경 가능). 재시작 시 대화·작업 복원(대기/진행 중이던 작업은 "앱 종료로 중단됨" 실패 처리).

## 되는 것 / 안 되는 것
- 되는 것: 위 전부, 히스토리 200개 제한, 깨진/빈/없는 state.json 처리.
- 안 되는 것: 작업 자동 판별(접두어 `/작업` 필요 — 오분류 방지), 작업 취소 버튼, 스트리밍 응답, 대화창 마크다운, 작업 중 앱 종료 시 스레드 중단은 daemon 처리뿐. 큐(`queue/`)에 새 작업 투입은 안 함(읽기만).

## pytest
`studio\.venv\Scripts\python.exe -m pytest tests\test_mini_assistant_mvp_335.py -q` → 7 passed. GUI 스모크(창 생성·작업 위젯 갱신)도 확인.

## 롤백
위 신규 5개 파일 + 이 보고서를 삭제하면 끝. 상태 폴더는 `%LOCALAPPDATA%\mini_assistant` 삭제.

## 수동 확인 필요
- 실제 Ollama 켠 상태에서 로컬 전용 대화·`/작업` 1건 실행
- 무료 체인 키가 있는 PC 에서 자동 모드 응답
- 어두운 테마 가독성, 한글 입력(IME) 동작
