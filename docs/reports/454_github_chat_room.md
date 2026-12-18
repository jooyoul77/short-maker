# #454 GitHub 3자 공용 작업 채팅방

- 채팅방: https://github.com/jooyoul77/short-maker/issues/1 (`💬 공용 작업 채팅방`, 닫지 말 것)
- 설정: `chat/room.json` (repo·이슈 번호·허용 작성자·폴링 간격 25초)

## 파일
| 파일 | 역할 |
|---|---|
| `scripts/github_chat_worker.py` | 폴링 워커(기존 워커와 완전 분리) |
| `chat/start_chat_worker.bat` / `chat/stop_chat_worker.bat` | 시작 / 중지 |
| `chat/.state.json`, `chat/worker.log` | 로컬 상태·로그(gitignore) |

## 시작·중지
- 시작: `chat\start_chat_worker.bat` (최소화 창으로 상주). 로그온 때 자동 시작은 작업 스케줄러에 이 bat 을 "로그온 시" 로 등록하면 된다(아직 등록 안 함).
- 중지: `chat\stop_chat_worker.bat` (포트 47454 점유 프로세스 종료). 중복 실행은 같은 포트 잠금으로 자동 차단.
- 1회 확인: `python scripts/github_chat_worker.py --once` · 워커 명의로 글/사진 올리기: `--say "내용" [--image 파일] [--who "집 PC 클로드"]`

## 동작
- 20~30초마다 이 이슈 댓글만 조회. `since` + ETag(304 는 호출 한도 소모 없음), 마지막 처리 id 저장 → 재시작 안전. 첫 실행은 기존 대화를 건너뛰고 기준선만 잡는다.
- 답하는 대상: 허용 작성자(`jooyoul77` — 금떵이도 같은 계정이라 `[금떵이]` 머리말 글 포함)의 댓글.
- 기본 = 로컬 LLM(ollama `qwen3:14b`, 환경변수 `GH_CHAT_MODEL`), `[클로드]` = `claude -p`(읽기 전용 도구 Read/Grep/Glob, 8턴), `[작업]` = `queue/orders/claude_task_chat_<댓글id>.txt` 로 접수해 커밋·push.
- 답글은 1900자 이내, 끝에 `— 로컬 LLM` / `— 집 PC 클로드`.
- 이미지: `--say ... --image 파일` 이 `chat/media/` 에 커밋·push 후 raw URL 을 마크다운으로 첨부.

## 무한 루프 방지
1. 워커 댓글은 숨김 표식 `<!-- gh-chat-worker -->` 를 달고, 표식 댓글은 항상 무시.
2. 처리 전에 `last_id` 를 먼저 저장 → 같은 댓글 2번 답 없음(재시작 포함).
3. 허용 작성자 외 댓글은 무시(공개 리포라 남이 댓글을 달아도 클로드가 움직이지 않음).
4. 실패 시 지수 백오프(최대 300초), 단일 인스턴스 잠금.

## 확인 결과
테스트 댓글 1개 → 약 13초 만에 로컬 LLM 답글 1개 확인, 재조회 시 추가 답글 0개(루프 없음), 테스트 댓글·답글은 삭제함. `[클로드]`·`[작업]` 경로는 코드만 작성, 실호출 테스트는 하지 않음.

## 주의
- 이 리포는 **공개**라 채팅 내용이 누구에게나 보인다. 비밀번호·토큰·개인정보는 쓰지 말 것.
- 토큰은 파일에 저장하지 않고 git 자격증명 관리자(또는 `GH_TOKEN`)에서 실행 때만 읽는다. `gh` CLI 는 이 PC에 없다.

## 주열님이 폰에서 쓰는 법
1. GitHub 앱 → short-maker → Issues → `💬 공용 작업 채팅방` 에 댓글을 쓴다(사진은 끌어다 붙이기).
2. 그냥 쓰면 로컬 LLM이 짧게 답하고, `[클로드]` 를 넣으면 집 PC 클로드가, `[작업]` 을 넣으면 작업 큐로 접수된다.
3. 답이 안 오면 PC에서 `chat\start_chat_worker.bat` 이 켜져 있는지 본다(약 30초 안에 답이 옴).
