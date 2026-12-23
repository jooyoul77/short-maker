# DeskDive 읽기 전용 조사 (2026-12-24, lane_side)

대상: https://github.com/lymvista/DeskDive — 설치·실행·바이너리 다운로드 **하지 않음**. GitHub API(메타·릴리즈·README·SECURITY.md·docs/windows.md·이슈)만 읽음.
소스 코드(`src/`)는 직접 감사하지 않았다. 아래 안전 장치 항목은 문서 주장 + 이슈 증거 기준이다.

## 3줄 요약
1. 실체 있음(Rust, Win10/11 x64, MIT OR Apache-2.0, MCP 6툴, Claude Code 연결 `deskdive connect claude-code`). 단, 만든 지 9일(2026-12-15)·v0.4.2·Windows 바이너리 미서명.
2. 안전 장치(물리 입력 즉시 정지, 로컬 `Confirm` 클릭을 MCP가 승인 불가)는 문서상 설계는 맞으나, 이슈에 Windows 오동작이 열려 있고 우리가 검증하지 못함.
3. 판정: **보류** — 상시 도입 금지. 필요 시 격리 폴더/VM에서 해시 검증 후 수동 시범만.

## 1. 실체·라이선스·Windows
| 항목 | 확인 내용 |
|---|---|
| 개요 | OpenAI "Skydive" 대안을 표방하는 네이티브 Rust 데스크톱 제어 도구. 5역할 라우터(Speech/Brain/Decide/Motor/Verify), 백엔드 X11/Wayland/macOS/Windows |
| 라이선스 | README 배지 `MIT OR Apache-2.0`(LICENSE-MIT·LICENSE-APACHE 둘 다 존재). GitHub 감지는 Apache-2.0. 상업 사용 문제 없음 |
| 나이·인기 | 생성 2026-12-15, 별 약 5.8k·포크 654·열린 이슈 46. 9일 만의 급성장 — 홍보성/별 부풀림 가능성은 배제 못함. 기여자 PR이 활발히 머지됨(실제 활동은 있음) |
| 릴리즈 | v0.4.2(2026-12-21), Windows `deskdive-x86_64-pc-windows-msvc.zip` 6.5MB + `SHA256SUMS`. 릴리즈는 github-actions 봇이 빌드. 압축 해제 후 약 14~15MB(문서 수치 15,110,144B) — "16~17MB" 영상 수치와 약간 다름 |
| 서명 | README: Windows 바이너리 **Authenticode 미서명**(SmartScreen 경고). SignPath 서명 인증서는 "발급 대기" |
| 설치 경로 | 권장 설치가 `irm .../install.ps1 \| iex`, 또는 코딩 에이전트에 SKILL.md를 읽혀 자동 설치 — 원격 스크립트 직행 방식이라 우리 정책상 부적합 |
| Windows 설계 | 현재 SID 전용 Named Pipe(DACL), UIA 도우미는 Job Object 격리, 비밀번호 필드 보호, `excluded_apps` 지원 |

## 2. 안전 장치 (문서 주장 vs 증거)
| 주장 | 문서 근거 | 증거/리스크 |
|---|---|---|
| 물리 입력 시 즉시 정지, Esc 2번·HUD Stop | README·SECURITY.md. 데모에서 Stop ack 10.7ms | **과민 동작**: #253 Win10에서 입력이 없는데도 2초 내 "Physical input paused automation" 으로 멈춤(열림). 안전 방향(멈춤)이라 위험은 낮지만 자동화 신뢰성 저하 |
| 위험 클릭은 로컬 Confirm 클릭 필요, MCP·합성 입력은 승인 불가 | README·SECURITY.md가 이를 우회 시 "보안 이슈"로 정의 | 코드 미감사. 단 PR #269 `DESKDIVE_SKIP_PERMISSIONS=1/all` 가 머지(닫힘) — 환경변수로 검토를 줄이거나 끌 수 있음. 기본 OFF이나 우리 쪽 환경에 절대 설정 금지. 머지 여부는 PR 상태가 closed 인 것만 확인(머지 확인 못함) |
| 동작 결과 보장 | — | #287(열림): 승격(elevated) 창이 앞에 있으면 `desktop_act` 가 "executed" 로 보고하나 효과 없음. #289: 최대화한 메모장에서 Confirm 후 Enter 불발(수정 PR #291). #258: 앱 실행 후 모든 동작이 "stale observation" 으로 거부(열림). 블로거 삭제 같은 파괴적 작업에서 "성공 보고 ≠ 실제 삭제"가 문제 |
| 로컬 전용 | `deskdive doctor/self-check` 외부 전송 없음, 텔레메트리 없음(로컬 JSONL만) | **조건부**. Brain 이 Ollama 로컬(127.0.0.1)일 때만 화면이 PC 밖으로 안 나감. DeepSeek/Anthropic/OpenAI 등 API 모델이면 HUD 제외 스크린샷+프롬프트가 해당 업체로 전송됨. MCP 모드는 Brain 이 꺼지고 관찰 프레임을 **연결한 호스트(Claude Code → Anthropic)** 에 넘김 |
| 접근성 | — | #255: NVDA 가 HUD 라벨을 읽지 못함(해당 없음) |

## 3. 활용 판정
- **Claude Code MCP 연결: 가능**(`deskdive connect claude-code` 가 `deskdive mcp` 를 등록. 툴 6개: desktop_observe, desktop_act, overlay_annotate, session_status, session_resume, session_stop). `deskdive connect` 는 Claude 설정 파일을 수정하므로 실행 전 백업 필요.
- **우리 쇼츠 비상 UI(블로거 중복글 삭제 등): 보류**.
  - 파괴적 작업(삭제)은 사람 Confirm 이 필수라 어차피 무인 불가 → 우리 "무컨펌 자율" 구간에 못 들어가고 1탭 컨펌 영역(계정·삭제)과 겹침.
  - 실행·검증 결과 불일치 버그(#287·#258·#289)와 9일차 신생 프로젝트, 미서명 바이너리 → 계정이 로그인된 PC에 올리기엔 이름 값이 낮음.
  - 스크린샷에 계정 화면이 담기므로 Brain 에 로컬 모델이 아니면 외부 전송됨(MCP 시 Anthropic).
- 대안 우선순위: ① Playwright 로 `chrome_youtube_profile` 쪽 셀렉터 보강/좌표 클릭, ② 블로거 API(구글 계정 로그인 필요라 컨펌 영역), ③ 그래도 UI 가 막히면 사람이 1탭 처리.
- 재평가 조건(모두 충족 시): v0.5.x 이상 + Authenticode(SignPath) 서명 + #287/#258/#253 해결 + 2~3주 경과 후 이슈·보안 공지 재확인.

## 시범이 꼭 필요할 때의 안전 절차 (실행은 주열님 승인 후)
1. `D:\` 아래 새 빈 폴더에 `deskdive-x86_64-pc-windows-msvc.zip` 과 `SHA256SUMS` 를 받아 해시 대조(`irm|iex` 설치 금지).
2. 가능하면 VM/별도 Windows 사용자 계정. 일반 사용자 권한(관리자 금지), `DESKDIVE_SKIP_PERMISSIONS` 미설정, `deskdive doctor --json` 먼저.
3. Brain 은 로컬 Ollama 또는 MCP 전용. `excluded_apps` 에 비밀번호 관리자·결제 앱을 넣는다. 렌더(GPU) 작업 중에는 실행 금지.
4. 블로거 시범은 테스트 글 1개로만, 삭제 Confirm 은 사람이 직접 클릭.

## 한계
- 소스 코드·바이너리 직접 분석 없음(요청대로). 위 판정은 공식 문서·릴리즈 메타·이슈 기반.

## 증분: 격리 설치 결과 (#7997744263, 2026-12-24)
**보안 게이트: 통과(조건부)**
- 공식 확인: 저장소 `lymvista/DeskDive`(비포크·비아카이브), 릴리즈 v0.4.2 는 github-actions 봇 게시. 라이선스 Apache-2.0(MIT OR Apache-2.0). 보안 공지 0건, 악성·키로거·전송 의심 이슈 없음(검색 4건 모두 무관). 소스 직접 감사는 안 함.
- SHA256 3중 일치: 직접 계산 = 릴리즈 `SHA256SUMS` = GitHub API digest = `1f327ca41c5c63f5c1246e41d80a4d2813bb3d4949fbf4a8949c67f90bc01003`. 단 같은 릴리즈의 해시라 무결성만 증명, 제작자 진위는 증명 못 함. Authenticode 미서명.
- 설치: `Test\deskdive\dl\`(zip·SHA256SUMS), `Test\deskdive\bin\deskdive.exe`(15,596,544B). PATH·MCP(`deskdive connect`)·자동시작 등록 없음. `Test/deskdive/.gitignore` 로 커밋 제외.
- 실행 확인: `deskdive.exe --version` → `deskdive 0.4.2`(rc 0), `--help` 정상. 마우스·키보드 조작, doctor, 블로거 접속은 하지 않음.

**안전 수칙**
- 마우스·키보드를 만지면 즉시 정지(문서 기준, Esc 두 번·HUD Stop). 시범 중 손 떼지 않기.
- 위험 클릭은 사람이 로컬에서 Confirm 버튼을 눌러야 진행. `DESKDIVE_SKIP_PERMISSIONS` 는 절대 설정 금지.
- Brain 은 로컬 Ollama 만. 일반 권한, GPU 렌더 중 실행 금지.

**수동 실행 / 제거 (1줄)**
- 실행: `D:\shorts-maker\Test\deskdive\bin\deskdive.exe doctor`  (처음엔 `--version`/`--help` 만 권장)
- 제거: `Remove-Item -Recurse -Force D:\shorts-maker\Test\deskdive`  (`deskdive connect` 를 쓴 적이 있으면 먼저 `deskdive disconnect`)
