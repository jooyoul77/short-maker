# Rocky Linux 9 + Bareos + ReaR 무인 랩 — 0단계 설계서

> 상태: **설계·점검만 완료. ISO/이미지 다운로드·VM 생성은 주열님 1탭 승인 후.**
> 요청 출처: 채팅 #88807. 점검일 2026-12-22.

## 1. 호스트 자원 점검 (실측)

| 항목 | 값 | 판정 |
|---|---|---|
| C: 여유 | 70.0 GB | 사용 안 함 |
| D: 여유 | 204.5 GB (사용 427 GB) | 랩 저장소 `D:\rockylab\` — 충분 |
| RAM | 총 31.1 GB / 여유 15.7 GB | srv 4 + cli 2 = 6 GB 가능 |
| CPU | 논리 12코어 | VM 당 2 vCPU 충분 |
| 실행 중 VM | 2대 (`D:\urbackuptest\` Windows Server 2022 + client, 각 2 GB·2 vCPU·NAT) | **무변경**, 그대로 둔다 |
| VMware | Workstation (`C:\Program Files\VMware\VMware Workstation\`): `vmrun.exe`, `vmware-vdiskmanager.exe`, `OVFTool`, `vnetlib.exe` 있음 | OK |
| `qemu-img` | **없음** | qcow2→vmdk 변환용으로 설치 필요(약 150 MB) |
| `genisoimage`/`mkisofs`/`xorriso`/`oscdimg` | **없음** | |
| `pycdlib` | **없음** (pip 로 설치 가능, 순수 파이썬) | seed.iso 용 |
| `ansible` | 없음 (불필요 — Python/Shell 로 충분) | |
| `ssh`/`ssh-keygen` | 있음 (Git Bash) | OK |
| `playwright` (Python) | 있음 | 매뉴얼 캡처 OK |
| WSL | docker-desktop 뿐 (Rocky 용 아님) | 사용 안 함 |

**부족한 도구 2개**: `qemu-img`(winget `SoftwareFreedomConservancy.QEMU` 또는 zip), `pycdlib`(pip). 둘 다 소용량이며 설치는 승인 후.

## 2. VM 구성 (2대)

| VM | vCPU | RAM | 디스크(동적) | 역할 |
|---|---|---|---|---|
| `rocky9-bareos-srv` | 2 | 4 GB | 40 GB (+ 백업 저장용 별도 20 GB 권장) | Bareos Director·SD·WebUI, PostgreSQL, ReaR 결과 NFS 저장소 |
| `rocky9-bareos-cli` | 2 | 2 GB | 25 GB | Bareos FD, ReaR(`mkrescue`/`mkbackup`) |

- 네트워크: 기존 Windows VM 과 같은 VMnet8(NAT) 사용하되 **고정 IP 는 NAT 대역의 DHCP 범위 밖**으로 지정(예: `.150`/`.151`). 기존 VM·`Prod` 설정은 건드리지 않는다.
- 위치: `D:\rockylab\srv\`, `D:\rockylab\cli\`. 예상 실사용 디스크 합계 약 **8~12 GB**(동적), 상한 65 GB.
- 동시 실행 시 호스트 RAM 사용: 기존 4 GB + 6 GB = 10 GB → 여유 약 5 GB 남음(렌더 작업과 겹치면 srv 를 3 GB 로).

## 3. 무인 부팅 방식 비교

| | A안: GenericCloud qcow2 + cloud-init `seed.iso` | B안: Minimal ISO + Kickstart |
|---|---|---|
| 다운로드 | `Rocky-9-GenericCloud-Base.latest.x86_64.qcow2` 약 **0.6~0.7 GB** | Minimal ISO 약 **1.8 GB** (+ 설치 시 패키지 네트워크) |
| 첫 부팅~SSH 가능 | **약 1~2분** (이미 설치된 디스크) | **약 10~15분** (설치 진행) |
| 복제 | 변환한 vmdk 하나로 srv/cli 2대 즉시 복제 | 2대 각각 설치 (또는 1대 설치 후 복제) |
| SSH 키·고정IP·호스트명 | `user-data`/`network-config` 로 선언적 주입 | `.ks` 에 `sshkey`, `network --bootproto=static` |
| `open-vm-tools`·방화벽 | `packages:`/`runcmd:` 로 설치, `firewall-cmd` | `%packages`, `firewall --enabled --service=ssh` |
| 필요 도구 | `qemu-img`(변환), `pycdlib`(seed.iso) | ISO 에 ks 주입하려면 `xorriso` 류 또는 별도 OEMDRV 이미지 + 부팅 파라미터 → **도구·부팅 조작이 더 번거로움** |
| 실패 위험 | VMware 에서 NoCloud 데이터소스 인식(`cidata` 볼륨 CD-ROM) — 검증된 방식. 대안으로 VMware GuestInfo 데이터소스(vmx `guestinfo.userdata`)도 있어 ISO 없이 가능 | VMware 에서 부팅 메뉴 키 입력/`inst.ks=` 지정이 무인화 난점 |
| 재현성 | 높음(이미지 불변 + 시드만 교체) | 보통 |

### 1안 추천: **A안 (GenericCloud qcow2 + cloud-init seed.iso)**
이유: 다운로드 1/3 수준, 부팅 후 2분 내 SSH, 시드만 바꿔 srv/cli 재생성이 0토큰으로 반복 가능. B안은 이 랩의 목적(백업·복구 검증)에 비해 설치 자동화 비용이 큼.
폴백: seed.iso 가 인식되지 않으면 GuestInfo 방식, 그래도 안 되면 Rocky Vagrant-VMware box(내부 vmdk 포함) 사용.

## 4. 자동화 흐름 (모두 0토큰: Python/Shell)

디렉터리: `tools/rockylab/` (스크립트), `D:\rockylab\` (이미지·VM·키·로그).

1. `00_preflight.py` — 공간/RAM/도구 점검, 승인 플래그 확인(`D:\rockylab\APPROVED`) 없으면 중단.
2. `10_fetch.py` — qcow2 다운로드 + SHA256 검증(공식 CHECKSUM 파일).
3. `20_convert.py` — `qemu-img convert -O vmdk -o subformat=monolithicSparse` → 기본 vmdk 1개, 디스크 확장(`vmware-vdiskmanager -x`) srv 40G/cli 25G.
4. `30_seed.py` — `ssh-keygen -t ed25519`(키는 `D:\rockylab\keys\`, **커밋 금지**), `user-data`/`meta-data`/`network-config` 생성, `pycdlib` 로 `seed.iso`(볼륨ID `cidata`).
5. `40_vm_create.py` — `.vmx` 생성(NAT, 2 vCPU, CD-ROM=seed.iso), `vmrun start nogui`, SSH 대기.
6. `50_provision_srv.sh` / `51_provision_cli.sh` — SSH 로 실행:
   - srv: EPEL/Bareos 저장소, `bareos`·`bareos-database-postgresql`·`bareos-webui`·`postgresql-server`, DB 초기화, `nfs-utils` 로 ReaR 저장소 export, 방화벽(9101-9103, 80/443, 2049).
   - cli: `bareos-filedaemon`, `rear`, `syslinux`, `xorriso`; Director 에 클라이언트 등록(비번은 실행 시 `openssl rand` 로 생성, 파일 저장 시 `.gitignore` 경로).
7. `60_verify.py`:
   - **Bareos**: cli 에 테스트 파일셋 생성 → SHA256 기록 → `bconsole run job=...` Full 백업 → 파일 삭제 → `bconsole restore ... yes` → SHA256 비교 → PASS/FAIL JSON.
   - **ReaR**: cli 에서 `rear -v mkrescue`(NFS 저장소 `OUTPUT_URL=nfs://srv/...`) → 결과 ISO 존재·크기·체크섬 확인. (실제 베어메탈 복구 부팅까지는 2단계 선택 과제)
8. `70_manual.py` — Playwright 로 Bareos WebUI(로그인·잡 목록·복구 결과) 스크린샷 + 터미널 로그를 HTML 로 렌더 → `docs/reports/bareos_rear_manual/index.html`(이미지 base64 인라인, **오프라인 단일 파일**).
9. `99_teardown.py` — VM stop/삭제(랩 폴더만 대상).

## 5. 토큰·안전 원칙
- 반복 실행은 전부 위 스크립트(LLM 호출 0). 스크립트 초안은 `studio.fallback_coder` 로 생성(프로젝트 규칙).
- 비밀번호·키 커밋 금지: SSH 키 전용 로그인, `PasswordAuthentication no`. Bareos 내부 비번은 런타임 생성 후 `D:\rockylab\secrets\`(gitignore).
- 기존 Windows VM 2대·`Prod`·`D:\urbackuptest\`·VMnet 설정 **무변경**. `vmrun` 은 `D:\rockylab\` 하위 vmx 에만 사용.
- 호스트 보호: 시작 전 RAM 여유 < 8 GB 또는 D: 여유 < 60 GB 면 중단.
- 대용량 다운로드·VM 생성은 **주열님 1탭 승인 후**(`APPROVED` 플래그).

## 6. 예상 소요·용량

| 단계 | 소요 | 용량 |
|---|---|---|
| 도구 설치(qemu-img, pycdlib) | 1~3분 | ~0.2 GB |
| qcow2 다운로드 | 3~10분(회선 따라) | ~0.7 GB |
| 변환·확장·VM 2대 부팅 | ~5분 | 동적 디스크 시작 ~2 GB×2 |
| 프로비저닝(패키지 설치) | 10~15분 | ~3 GB×2 |
| 검증(백업/복구/mkrescue) + 매뉴얼 | 10~15분 | ISO ~0.5 GB + 로그/캡처 수십 MB |
| **합계** | **약 35~50분, 손 0번** | **D: 약 8~12 GB** |

## 7. 실행 결과 (2026-12-22)
- 1안으로 구축·검증 완료: Bareos 백업→삭제→복구 SHA256 일치, ReaR mkrescue ISO(173MB) 생성. 스크립트 `tools/rockylab/`, 매뉴얼 `docs/reports/bareos_rear_manual/index.html`. 고정 IP 는 srv .20 / cli .21.
