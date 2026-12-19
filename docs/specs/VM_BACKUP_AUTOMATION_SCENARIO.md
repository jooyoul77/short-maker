# VM 백업 자동화 시나리오 설계서 (UrBackup · Bareos+ReaR)

> 상태: **설계서만** (VM 생성·실제 설치 없음). 착수 예정 2026-12-20 14:00. 토큰 절약 제1원칙: LLM은 "명령 한 줄 → 결과 JSON" 만 보고, 화면 캡처는 **검증 시점에만** 읽는다.

## 0. 집 PC 사전 확인 결과 (2026-12-19, 읽기 전용)

| 항목 | 결과 | 시나리오 영향 |
|---|---|---|
| `vmrun.exe` / VMware Workstation | **미발견** (`Program Files`·`Program Files (x86)`·PATH 모두 없음) | 착수 전 Workstation Pro 설치 필요(무료 개인용). 설치 후 `vmrun` 경로를 `VMRUN` 환경변수로 고정 |
| OS ISO (`D:` 3단계, Downloads) | **없음** | Windows Server 2022 평가판, Rocky/AlmaLinux 9 ISO 를 `D:\vm\iso\` 에 내려받는 단계(P0) 추가 |
| 여유 공간 | C: 96GB, D: 248GB | VM 은 **D:\vm\** 에만 둔다. 예산: Win 60GB + Linux 40GB + 백업저장소 60GB + 스냅샷 여유 = 약 180GB (D: 안에서 충족) |
| CPU | 12 스레드 | VM당 2~4 vCPU, 동시에 2대 가능. 렌더 작업과 동시 실행 금지 |
| 충돌 | Docker·WSL 설치됨 | Hyper-V 계열(WSL2)과 VMware 공존은 Windows Hypervisor Platform 필요. 안되면 VM 단계 동안 `bcdedit /set hypervisorlaunchtype off` 는 **컨펌 후** |

> 메모리 총량은 이번에 확인하지 못했다. 착수 시 첫 점검 항목(P0)에 포함한다.

## 1. 사전 준비 & 100% LLM 제어 아키텍처

```
[호스트 집 PC]  LLM(클로드/로컬) ──▶ vm_ctl.py (얇은 래퍼, JSON 출력)
   ├─ vmrun            : start/stop/snapshot/revertToSnapshot/captureScreen/copyFile*/runProgramInGuest
   ├─ PowerShell/WinRM : Windows 게스트 (HTTP 5985, 로컬 전용 호스트전용망)
   ├─ SSH (키 인증)    : Linux 게스트 (22)
   └─ 시리얼 파이프    : OS 없는 부팅 구간(§4.4) \\.\pipe\vm_rocky_com1
[게스트]  VMware Tools 없을 때도 호스트→게스트 부팅 제어는 가능(시리얼·ISO·PXE 아님)
```

**규칙**
1. 네트워크: VMnet1(호스트전용) 고정 IP. Win `192.168.56.10`, Linux `192.168.56.20`, 호스트 `.1`. 외부 접속 없음.
2. 모든 단계는 **스냅샷 → 실행 → 검증 → 성공 시 다음 스냅샷** (`S0_clean`, `S1_os`, `S2_server`, `S3_client`, `S4_backup`, `S5_restored`). 실패 시 `revertToSnapshot` 후 1회만 재시도.
3. `vm_ctl.py` 서브명령(신규, 코드는 `fallback_coder` 가 생성): `up|down|snap|revert|shot|ps|ssh|put|get|wait-tools|wait-port`. 출력은 항상 `{"ok":bool,"step":str,"detail":str,"shot":path|null}` 한 줄.
4. 비밀번호·키는 `D:\vm\secrets\`(커밋 금지)에 두고 로그에는 `***` 로 마스킹.
5. 캡처: `vmrun -T ws captureScreen <vmx> D:\vm\evidence\<run>\<step>.png` — **단계 종료 시 1장** + 실패 시 1장. LLM 이 이미지를 읽는 것은 실패·부팅 구간만.
6. 로그: 단계별 `D:\vm\evidence\<run>\<step>.log`(명령, 종료코드, stdout 앞뒤 20줄), 전체 인덱스 `run.json`.
7. 대기는 sleep 이 아니라 조건 폴링: `vmrun getGuestIPAddress -wait`, `Test-NetConnection -Port`, `curl` 응답 코드.

**P0 사전 준비 체크리스트(착수 첫 30분)**: Workstation 설치 → `vmrun list` 응답 → ISO 3종 다운로드·SHA256 확인 → `D:\vm\{iso,vms,evidence,secrets,manuals}` 생성 → 호스트 메모리·`hypervisorlaunchtype` 점검 → 최소 VM `S0` 스냅샷으로 `captureScreen` 동작 확인.

## 2. Windows — UrBackup 시나리오

VM: `ub-srv`(Windows Server 2022 평가판, 2vCPU/4GB/60GB + 백업디스크 60GB), `ub-cli`(Windows 10/11 또는 Server, 2vCPU/3GB/40GB).

| # | 단계 | 방법 | 성공 검증 | 스냅샷 |
|---|---|---|---|---|
| W1 | 무인 OS 설치 | `autounattend.xml` 을 **가상 플로피/보조 ISO**(`oscdimg`) 로 부착. 내용: 디스크 파티션, 로캘 ko-KR, 관리자 비밀번호, AutoLogon 1회, `FirstLogonCommands` 로 WinRM 활성화(`winrm quickconfig -q`, `Set-Item WSMan:\localhost\Service\AllowUnencrypted`는 호스트전용망에서만), 고정 IP | `Test-WSMan 192.168.56.10` 성공 | S1_os |
| W2 | VMware Tools | `vmrun installTools` → 게스트 무인 설치 | `vmrun checkToolsState` = running | — |
| W3 | UrBackup Server 설치 | `Invoke-Command` 로 설치파일 `UrBackup Server x.y.z.exe /S` (NSIS 사일런트). 설치파일은 `copyFileFromHostToGuest` 로 전달(호스트에서 미리 다운로드, 버전·SHA256 기록) | 서비스 `UrBackupWinServer` Running | — |
| W4 | **웹서버/Web UI** | UrBackup 내장 웹서버 = **TCP 55414**. 방화벽 `New-NetFirewallRule -DisplayName UrBackup-UI -LocalPort 55414 -Protocol TCP`, 클라이언트용 `55413/55415 TCP`, 디스커버리 `35622 UDP` 허용. 초기 관리자는 첫 접속 시 생성되므로 `urbackupsrv`/`/x?a=login` API 로 `admin` 계정 생성 후 백업 저장 경로를 `E:\urbackup` 로 설정 | 호스트에서 `curl http://192.168.56.10:55414/` = 200, `captureScreen` + 브라우저 헤드리스 캡처(`playwright screenshot`) 1장 | S2_server |
| W5 | Client 무인 설치 | `ub-cli` 에 서버가 생성한 클라이언트 설치파일(Web UI → 클라이언트 추가 → 설치파일 다운로드, 또는 `UrBackupClient /S`) 실행. 서버 주소는 설치 시 포함 | 서버 Web UI 클라이언트 목록에 `online` | S3_client |
| W6 | 파일 백업 | 클라이언트에 테스트 폴더 `C:\TestData`(난수 파일 + SHA256 목록) 생성·백업 경로 등록 → `urbackupclientctl start-backup`, 서버 측은 API `start_backup` | 서버 백업 목록 상태 OK, 파일 수·용량 일치 | — |
| W7 | 이미지 백업 | 클라이언트에 이미지(볼륨 스냅샷 VSS) 백업 활성화 후 전체 이미지 1회 | 이미지 백업 항목 생성, `.vhdz` 파일 존재 | S4_backup |
| W8 | 복구 테스트 | (a) 파일: 삭제한 `C:\TestData` 를 Web UI/`urbackupclientctl restore-start` 로 복원 → SHA256 목록 대조. (b) 이미지: 서버에서 이미지를 VHD 로 변환·새 VM 디스크로 부착 후 부팅, 또는 복구 USB ISO 로 부팅(§4.4 방식 적용) | 해시 100% 일치 / 복구 VM 로그인 가능 | S5_restored |

위험·주의: Server 평가판은 180일. 2단계 인증·계정 로그인 등 외부 서비스는 **사용하지 않음**(공개 발행·결제 없음).

## 3. Linux — Bareos + ReaR 시나리오

VM: `bareos-srv`(Rocky/AlmaLinux 9, 2vCPU/4GB/40GB + 백업디스크 40GB), `bareos-cli`(같은 OS, 2vCPU/2GB/20GB, 복구 대상).

| # | 단계 | 방법 | 성공 검증 |
|---|---|---|---|
| L1 | 무인 OS 설치 | `ks.cfg`(kickstart) 를 `OEMDRV` 라벨 보조 ISO 로 부착(자동 인식). 내용: 최소 설치, 파티션(`/boot`, LVM `/`), 루트 SSH 공개키, `%post` 에서 `sshd` 활성·고정 IP·`dnf` 업데이트 | `ssh root@192.168.56.20 true` |
| L2 | Bareos 저장소 | `dnf` 저장소 추가(공식 Community 저장소, 버전 고정 기록), EPEL | `dnf list bareos-director` |
| L3 | DB·핵심 데몬 | `postgresql-server` 초기화 → `dnf install bareos bareos-database-postgresql` → `bareos-dbcheck`/`/usr/lib/bareos/scripts/create_bareos_database`·`make_bareos_tables`·`grant_bareos_privileges` → Director(9101)/SD(9103)/FD(9102) 활성. SD 저장소 `/backup/bareos` | `systemctl is-active bareos-dir bareos-sd bareos-fd`, `bconsole` 에서 `status dir` |
| L4 | **bareos-webui** | `dnf install bareos-webui httpd php` → `bareos-webui` 설정(`/etc/bareos-webui/directors.ini`) → bconsole 에서 `configure add console name=admin password=*** profile=webui-admin` → 방화벽 `80/tcp` → `httpd` 활성(SELinux 는 `setsebool -P httpd_can_network_connect on`) | `curl http://192.168.56.20/bareos-webui/` = 200, 로그인 후 `playwright` 캡처 |
| L5 | 클라이언트 등록 | `bareos-cli` 에 `bareos-filedaemon` 설치, Director 에 Client·FileSet·Job 정의(`bconsole configure add client ...`) | `bconsole` `status client=cli-fd` OK |
| L6 | ReaR | `bareos-cli` 에 `dnf install rear syslinux xorriso genisoimage`. `/etc/rear/local.conf`: `OUTPUT=ISO`, `BACKUP=BAREOS`, `BAREOS_CLIENT=cli-fd`, `BAREOS_FILESET=LinuxAll`, `ISO_DEFAULT=automatic` 계열 값, `KERNEL_CMDLINE+=" console=tty0 console=ttyS0,115200"`, `USER_INPUT_*` 로 무인 응답 | `rear -v mkrescue` 성공, `/var/lib/rear/output/rear-*.iso` 생성 |
| L7 | 백업 | Bareos Full 백업 실행(`bconsole run job=cli-full yes`) → ISO 를 호스트로 `scp`/`vmrun copyFileFromGuestToHost` | Job 상태 `T`(성공), 파일 수·용량 확인, 테스트 데이터 SHA256 목록 보관 |
| L8 | 장애 재현 | `bareos-cli` 디스크를 파괴(`dd` 로 앞부분 덮어쓰기 또는 새 빈 디스크로 교체한 뒤 부팅 불가 상태) | 부팅 불가 확인(캡처) |
| L9 | 베어메탈 복구 | §4.4 방식으로 ReaR ISO 부팅 → `rear recover` → 재부팅 | 로그인 가능, 해시 목록 100% 일치 |

## 4. 부팅 전(OS 없음) 구간 제어 방식 — §3 L9 · §2 W8 공통

VMware 는 `vmrun` 에 게스트 키 입력 명령이 **없다**. 그래서 다음 3중 수단을 쓴다.

1. **무화면 자동 진행 (1순위)**: ReaR ISO 를 `ISO_DEFAULT=automatic`, 커널 인자 `auto_recover`(또는 `unattended`) 로 만들어 메뉴 입력 없이 `rear recover` 가 자동 시작되게 한다. 사용자 질문은 `USER_INPUT_<식별자>` 변수를 `local.conf` 에 미리 넣어 응답.
2. **시리얼 콘솔 (관찰·보정)**: `.vmx` 에 `serial0.present="TRUE"`, `serial0.fileType="pipe"`, `serial0.fileName="\\.\pipe\vm_cli_com1"`, `serial0.pipe.endPoint="server"`. 호스트 파이썬이 파이프를 읽고 써서 부트 메뉴·로그를 텍스트로 받고, 필요한 키를 전송. 화면 이미지 해석 의존을 줄여 **토큰 절약**.
3. **캡처 (최후 검증)**: `captureScreen` 으로 "Recovery finished" 화면을 1장 남겨 매뉴얼 증빙.

부팅 순서: `.vmx` 에 `bios.bootOrder="cdrom,hdd"`(복구 시), 완료 후 `vmrun` 으로 ISO 를 분리(`disconnect`)하거나 `.vmx` 편집 후 재기동. 복구 후 SSH 가 올라오면 이후는 일반 SSH 제어로 복귀.

## 5. 상세 한글 매뉴얼 자동 생성 규칙

**산출물**: `D:\vm\manuals\UrBackup_설치복구_매뉴얼.md`, `D:\vm\manuals\Bareos_ReaR_설치복구_매뉴얼.md` (최종 PDF/Word 는 요청 시).

**입력(자동 수집)**: `run.json`(단계 목록·소요시간·성공 여부), 단계 로그 `*.log`, 증빙 캡처 `*.png`, 공식 영문 문서 원문 링크(UrBackup Admin Manual, Bareos Documentation, ReaR Documentation)와 사용한 **버전·SHA256**.

**절차**
1. `manual_collect.py` 가 `run.json` 을 단계(챕터)별로 묶어 `outline.json` 생성: 챕터 = 개요 / 준비물 / 설치 / 설정 / 웹 UI / 백업 / 복구 / 문제 해결 / 부록(명령 모음).
2. 챕터별로 **실제 성공한 명령 그대로**를 코드블록에 넣고, 캡처를 `![단계명](경로)` 로 삽입. 실패 후 해결한 경우 "문제 해결" 에 증상·원인·해결로 기록.
3. 각 챕터 초안은 **공식 영문 매뉴얼의 해당 절 구조**를 따르되 번역하지 않고 "무엇을/왜/어떻게/확인법" 4칸으로 한글로 풀어쓴다(로컬 LLM 우선: `python -m ai_gateway` 무료 체인, 챕터당 1회 호출).
4. 문체: 짧은 구어체가 아니라 **매뉴얼 평어체**(`~합니다` 통일), 번역투(`~을 통해`·`~측면에서`) 금지, 영어 용어는 첫 등장에 `한글(English)`, 포트·경로·명령은 원문 그대로. 검수 `python -m ai_gateway.anti_ai_check` + `docs/HUMANIZE_KR.md` 기준.
5. 필수 표: 포트 표(55414 등), 스냅샷 표, 검증 결과 표(단계/명령/기대값/실제값/PASS).
6. 품질 게이트: 모든 챕터에 캡처 ≥1장 또는 로그 발췌 ≥1건, 검증 결과 PASS 만 "완료" 표기, 비밀번호·키 마스킹, UTF-8(BOM 없음). 미충족 챕터는 "미검증" 배지를 붙인다.
7. 재현성: 매뉴얼 맨 앞에 환경(호스트 사양·VMware 버전·ISO 버전)과 소요시간을 기록. 다시 돌리면 `run.json` 만 바꿔 같은 스크립트로 재생성.

## 6. 착수 순서·토큰 예산 (내일 14:00)

1. P0 사전 준비(Workstation·ISO) — 사람 컨펌 불필요, 다운로드·설치는 무컨펌 자율 범위.
2. `vm_ctl.py`·`manual_collect.py`·`autounattend.xml`·`ks.cfg` 는 규칙대로 **계약 테스트만 클로드, 구현은 `fallback_coder`**.
3. Windows(§2) → Linux(§3) 순. 단계별 판정은 JSON 한 줄 + 실패 시에만 캡처 판독.
4. 예상 LLM 호출: 단계 판정 약 35회(스크립트화), 캡처 판독 ≤8장, 매뉴얼 챕터 생성 약 18회(로컬 우선).

## 7. 미결·위험

- VMware Workstation 미설치 / WSL2·Docker 와 하이퍼바이저 충돌 가능.
- ISO 미보유: 라이선스(평가판) 확인 필요, 다운로드는 1회.
- Windows 10/11 클라이언트 라이선스: 평가용으로 Server 를 클라이언트로 재사용 가능.
- Bareos Community 저장소 URL·버전 호환은 착수 당일 확인 후 매뉴얼에 고정.
- ReaR 의 `BACKUP=BAREOS` 지원·`USER_INPUT_*` 변수명은 설치된 ReaR 버전 문서로 재확인.
