# 전 데몬 Windows 서비스화 설계 — 1장 (분류표 + 전환 절차)

> 상태: **설계만**. 실행 중인 프로세스 종료·재등록·서비스 설치는 이 문서 범위 밖(주열님 지시 #91593).
> 조사 방식: 프로세스 목록·`worker_loop.bat`·`studio/comfy_ondemand.py` 읽기 전용 확인 (2026-12-23).

## 0. 핵심 제약 3가지
1. **세션 0 격리**: 서비스는 사용자 데스크톱에 창을 못 띄운다 → 무창은 자동 달성, 대신 **Chrome(로그인 프로필)·VMware GUI·GPU 데스크톱 의존 작업은 서비스 불가**.
2. **계정 홈 의존**: Claude CLI 인증(`~\.claude`)·Chrome 프로필·`.env.local` 은 `ohjoo` 사용자 홈/폴더 권한에 묶임. LocalService/NetworkService 는 이 홈을 못 읽는다.
3. **venv 래퍼 이중 표시**: `.venv\Scripts\python.exe` 는 시스템 python 을 자식으로 띄워 프로세스가 2개로 보인다(정상). 서비스 래퍼(NSSM/WinSW)는 자식 트리 전체를 종료 관리한다.

## 1. 상주 프로세스 분류표

| # | 데몬 (현재 실행 형태) | ① 서비스화 | ② 필요한 권한·경로 | ③ 권장 계정 |
|---|---|---|---|---|
| 1 | `studio.worker --bridge` (`worker_loop.bat` ← vbs 숨김 실행) | **조건부** | `D:\shorts-maker` 읽기/쓰기, `queue/`·`shorts-queue/`, `studio/.env`, `claude` CLI 로그인 상태(`~\.claude`), GPU 렌더(ffmpeg NVENC)·ComfyUI 호출, Chrome 업로드 일부 | **전용 저권한 서비스 계정 `svc_shorts`** (claude 로그인·HF 캐시 `D:\ai-cache` 를 그 계정으로 1회 세팅). GPU 렌더는 서비스에서도 CUDA/NVENC 가능(드라이버 공용), 단 Chrome 필요 task 는 #7 로 분리 |
| 2 | `github_chat_worker.py` (채팅방 폴링) | **O** | GitHub 토큰(`.env.local`), `gh`/git push, 레포 읽기쓰기, 외부 HTTPS | **svc_shorts** (토큰 파일은 해당 계정만 ACL). 현재 `worker_loop` 와 `git_push.lock` 공유 |
| 3 | `control_tower_mvp\collector.py --loop 60` (pythonw) | **O** | `control_tower_mvp` 읽기쓰기, 로컬 DB/JSON, 외부 API 읽기 | **LocalService** 가능(홈 의존 없음 확인 시) → 아니면 svc_shorts. 최소권한 1순위 후보 |
| 4 | `streamlit run app.py` 127.0.0.1:8501 | **O** | 127.0.0.1 바인딩 유지(외부 노출 금지), collector 산출물 읽기 | **LocalService** (읽기 전용 ACL). 포트 방화벽 열지 않음 |
| 5 | `control_tower_mvp\tray.py` (트레이 아이콘) | **X** | 사용자 데스크톱 UI 자체가 목적 | **사용자 세션 필수**. 서비스 상태를 `sc query` 로 읽어 표시만 하도록 축소 권장 |
| 6 | `ollama serve` + `ollama app.exe` (트레이 앱이 serve 기동) | **조건부** | `%USERPROFILE%\.ollama` 모델 경로, GPU(CUDA), 127.0.0.1:11434 | 서비스는 **svc_shorts** + `OLLAMA_MODELS=D:\...` 지정. 단 `ollama app.exe`(트레이)는 끄고 `serve` 만 서비스화. GPU 렌더와 VRAM 경합 → 렌더 중 ollama 호출 금지 규칙 유지 |
| 7 | Chrome 로그인 프로필 작업(유튜브/네이버 업로드, `chrome_youtube_profile/`) | **X** | 실제 Chrome 창·로그인 쿠키·2단계 인증 | **사용자 세션 필수**. 무창은 `--headless=new` 또는 작업 스케줄러 "로그온 시 실행(숨김)" 로 대체 |
| 8 | VMware 게스트/VMRun (해당 task 시) | **X** | VMware Workstation GUI·사용자 VM 폴더 | **사용자 세션 필수** (vmrun `nogui` 는 사용자 계정 스케줄러로) |
| 9 | `node vite preview --port 5199` (`work\astryx_sample`) | **X(불필요)** | 임시 미리보기 | 상주 대상 아님 → 서비스화 제외, 작업 후 종료 규칙 |
| 10 | `worker_watchdog.py`·작업 스케줄러 task들(`install_*_task.ps1` 계열: blog_auto·radar·longform_radar·kostat·livingpick_health·ref_batch) | **스케줄러 유지** | 주기 실행형이라 서비스보다 스케줄러가 적합 | 사용자 세션 불필요 task 는 `svc_shorts` + "로그온 여부 무관" + 숨김. watchdog 은 서비스 자동 복구(`sc failure`)로 대체 가능 |
| 11 | **ComfyUI** | **서비스화 안 함** | GPU 대량 점유 | **기존 `COMFY_ONDEMAND=1` 온디맨드 유지**(`studio/comfy_ondemand.py` — 필요 시 기동, 유휴 시 종료). 서비스 관리 대상 제외 |

## 2. 서비스 래퍼 공통 정책 (NSSM 또는 WinSW — 먼저 정할 1가지 참고)
- **무창**: 래퍼가 `python.exe` 를 세션 0 에서 직접 실행 → `.bat`·`.vbs` 불필요. 재시작 루프(`ping 16초`)는 래퍼의 `AppRestartDelay=15000` 로 대체. exit code 3(중복 실행)은 `AppExit 3 Exit` 로 매핑.
- **자동 재시작**: 시작 유형 지연된 자동(Automatic Delayed), 복구 `sc failure ... actions=restart/15000`.
- **통합 로그**: `D:\_scratch\logs\<서비스명>\stdout|stderr.log`, 래퍼 로테이션(크기 10MB·일 1회), **7~14일 보관** 정리는 스케줄 task 1개(`forfiles /d -14`). 비밀값 마스킹은 기존 규칙(값 출력 금지) 준수.
- **임시 공간 통일**: 서비스 env 에 `TEMP=TMP=D:\_scratch\tmp\<서비스명>` , `HF_HOME=D:\ai-cache\hf` 유지. `D:\_scratch` 는 현재 **미존재** → 전환 0단계에서 생성하고 `svc_shorts` 에만 쓰기 ACL.
- **최소권한**: 서비스 계정은 로컬 로그온 거부(`SeDenyInteractiveLogonRight`), `D:\shorts-maker` 는 수정 권한, `studio/.env`·토큰 파일은 `svc_shorts`+관리자만 읽기. 불가침 목록(`.env`·`queue/`·`chrome_youtube_profile/` 등) 내용은 건드리지 않고 ACL 만 점검.

## 3. 안전 전환 절차 (1개씩 Test → QA → Prod, 롤백 포함 — 5줄)
1. **준비**: `D:\_scratch` 생성, `svc_shorts` 계정·ACL 준비, 기존 시작 방식(vbs/스케줄러/bat) 파일은 **삭제 말고 보존**, 전환 순서는 위험 낮은 것부터 `collector → streamlit → github_chat_worker → ollama serve → studio.worker`.
2. **Test**: 서비스를 **다른 포트·`--dry-run`·별도 임시 큐**(`D:\_scratch\test_queue`)로 설치해 무창 기동·로그 생성·재시작(프로세스 강제 종료 → 15초 내 복귀)만 확인. 기존 데몬은 그대로 가동(동시 실행 금지 데몬은 락 파일 충돌 방지 위해 해당 데몬만 유휴 시간에).
3. **QA**: 유휴 시간에 기존 데몬 1개를 중지 → 같은 설정으로 서비스 기동 → 샘플 task 1건(`pytest` 관련 1~2파일 + 더미 지시서)을 끝까지 통과, 로그 로테이션·권한 거부(비밀 파일 읽기 불가) 확인.
4. **Prod**: 해당 데몬 1개만 서비스로 확정(자동 시작), 기존 시작 항목 **비활성화(삭제 아님)**, 24시간 관찰 후 다음 데몬으로.
5. **롤백**: 문제 시 `sc stop → sc delete`(또는 NSSM remove) 후 기존 비활성 항목 재활성화(`worker_loop.bat`/스케줄러 task) → 5분 내 원복. 서비스 설치 스크립트와 원복 스크립트를 한 쌍으로 저장.

## 4. 먼저 정할 1가지
**서비스 래퍼 = NSSM vs WinSW** (그리고 `svc_shorts` 계정에 claude CLI 로그인을 1회 세팅해도 되는가). `studio.worker` 가 `claude -p` 를 호출하므로, 이 계정 인증 이전이 안 되면 #1·#2 는 사용자 세션에 남는다.
- 추천: **NSSM** (exit code 매핑·로테이션·env 주입이 한 줄 설정, 이미 `.bat` 루프를 쓰는 구조와 1:1 대응).

## 5. 이번 문서의 비범위
- 실제 서비스 설치·계정 생성·프로세스 종료·재기동·작업 스케줄러 변경 (모두 **하지 않음**).
