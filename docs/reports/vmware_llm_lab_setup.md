# VMware + LLM 리눅스 백업 테스트베드 준비

> 무료 LLM 체인(ollama) 초안입니다. **클로드 감리를 거치지 않았고 실행 검증도 하지 않았습니다.** 명령·패키지명·저장소는 착수 시 확인합니다. 시나리오 상세: `docs/specs/VM_BACKUP_AUTOMATION_SCENARIO.md`

점검 스크립트 초안: `scripts/vm_lab_host_check.py` (실행 보류)

## 1. 호스트(Windows) 필요 도구

### 1.1 vmrun 경로 확인

vmrun.exe 경로를 확인하고 환경 변수에 추가합니다.

```powershell
# vmrun.exe 경로 확인
$vmrunPath = @(
    "C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe",
    "C:\Program Files\VMware\VMware Workstation\vmrun.exe"
)

$vmrun = $vmrunPath | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($vmrun) {
    Write-Output "vmrun.exe 경로: $vmrun"
    [System.Environment]::SetEnvironmentVariable("VMRUN", $vmrun, [System.EnvironmentVariableTarget]::User)
} else {
    Write-Output "vmrun.exe를 찾을 수 없습니다."
}
```

### 1.2 Python 패키지 설치

필요한 Python 패키지를 설치합니다.

```powershell
# Python 패키지 설치
pip install paramiko fabric pyyaml
```

### 1.3 captureScreen 래퍼 설계

captureScreen 명령을 실행하는 Python 스크립트를 작성합니다.

```python
import subprocess
import os

def capture_screen(vm_path, snapshot_name, output_path):
    vmrun_path = os.getenv("VMRUN")
    if not vmrun_path:
        raise Exception("VMRUN 환경 변수가 설정되지 않았습니다.")
    
    command = [
        vmrun_path,
        "-T", "ws",
        "captureScreen",
        vm_path,
        output_path,
        snapshot_name
    ]
    
    subprocess.run(command, check=True)

# 사용 예시
vm_path = "D:\\vm\\vms\\example.vmwarevm\\example.vmx"
snapshot_name = "S0_clean"
output_path = "D:\\vm\\screenshots\\example.png"

capture_screen(vm_path, snapshot_name, output_path)
```

### 1.4 Ollama 툴콜/MCP 연동 구성

LLM이 호출할 도구 목록과 JSON 출력 형식을 정의합니다.

```json
{
    "tools": [
        {
            "name": "capture_screen",
            "description": "VM의 스크린샷을 캡처합니다.",
            "parameters": {
                "vm_path": "string",
                "snapshot_name": "string",
                "output_path": "string"
            }
        },
        {
            "name": "run_program_in_guest",
            "description": "VM 내부 프로그램을 실행합니다.",
            "parameters": {
                "vm_path": "string",
                "program_path": "string",
                "arguments": "string",
                "username": "string",
                "password": "string"
            }
        }
    ]
}
```

이 구성은 LLM이 VM의 스크린샷을 캡처하거나 내부 프로그램을 실행할 수 있도록 합니다. 각 도구의 매개변수는 명확하게 정의되어 있어 LLM이 적절한 요청을 생성할 수 있습니다.

## 2. 게스트(Linux VM) 필요 패키지 — 추천 OS 비교(Rocky/Alma/Ubuntu)와 추천 1개, 기본 패키지(openssh-server, open-vm-tools, chrony, parted, lvm2, curl, git), 백업 대상(urbackup-server/client, bareos, rear, nfs-utils). 배포판별 패키지명 차이와 설치 명령. UrBackup 과 Bareos 는 외부 저장소가 필요함에 주의

### 2.1 추천 OS 비교
- **Rocky Linux**: CentOS의 후속 버전으로, 안정성과 호환성이 뛰어남.
- **AlmaLinux**: CentOS의 소스 코드를 기반으로 한 배포판으로, CentOS와의 호환성을 유지함.
- **Ubuntu**: 최신 기술과 활발한 커뮤니티 지원으로, 풍부한 패키지와 도구를 제공.

### 2.2 추천 OS
**Rocky Linux**를 추천합니다. 안정성과 호환성이 우수하며, VMware 환경에서의 성능도 좋습니다.

### 2.3 기본 패키지 설치
#### 2.3.1 openssh-server
- **Rocky Linux/AlmaLinux**: `sudo dnf install openssh-server`
- **Ubuntu**: `sudo apt update && sudo apt install openssh-server`

#### 2.3.2 open-vm-tools
- **Rocky Linux/AlmaLinux**: `sudo dnf install open-vm-tools`
- **Ubuntu**: `sudo apt update && sudo apt install open-vm-tools`

#### 2.3.3 chrony
- **Rocky Linux/AlmaLinux**: `sudo dnf install chrony`
- **Ubuntu**: `sudo apt update && sudo apt install chrony`

#### 2.3.4 parted
- **Rocky Linux/AlmaLinux**: `sudo dnf install parted`
- **Ubuntu**: `sudo apt update && sudo apt install parted`

#### 2.3.5 lvm2
- **Rocky Linux/AlmaLinux**: `sudo dnf install lvm2`
- **Ubuntu**: `sudo apt update && sudo apt install lvm2`

#### 2.3.6 curl
- **Rocky Linux/AlmaLinux**: `sudo dnf install curl`
- **Ubuntu**: `sudo apt update && sudo apt install curl`

#### 2.3.7 git
- **Rocky Linux/AlmaLinux**: `sudo dnf install git`
- **Ubuntu**: `sudo apt update && sudo apt install git`

### 2.4 백업 대상 설치
#### 2.4.1 urbackup-server/client
- **Rocky Linux/AlmaLinux**: `sudo dnf install urbackup-server urbackup-client`
- **Ubuntu**: `sudo apt update && sudo apt install urbackup-server urbackup-client`

#### 2.4.2 bareos
- **Rocky Linux/AlmaLinux**: `sudo dnf install bareos bareos-filedaemon`
- **Ubuntu**: `sudo apt update && sudo apt install bareos bareos-filedaemon`

#### 2.4.3 rear
- **Rocky Linux/AlmaLinux**: `sudo dnf install rear`
- **Ubuntu**: `sudo apt update && sudo apt install rear`

#### 2.4.4 nfs-utils
- **Rocky Linux/AlmaLinux**: `sudo dnf install nfs-utils`
- **Ubuntu**: `sudo apt update && sudo apt install nfs-common`

### 2.5 주의사항
- **UrBackup**과 **Bareos**는 외부 저장소가 필요합니다. 저장소 설정을 반드시 확인하세요.
- **Rocky Linux/AlmaLinux**에서는 `dnf`를, **Ubuntu**에서는 `apt`를 사용합니다.
- 설치 명령을 실행하기 전에 항상 패키지 목록을 업데이트하세요.

이러한 패키지 설치를 통해 Linux VM의 기본 환경을 설정하고, 백업 도구를 준비할 수 있습니다.

## 3. 자동화 안전장치 — vmrun snapshot/revertToSnapshot 연동 규칙, 테스트 계정 생성과 권한(최소 sudo), 단계별 스크린샷 캡처 규격(파일명, 저장 위치, 시점)

### 3.1 snapshot/revertToSnapshot 연동 규칙

- **스냅샷 생성 규칙**:
  - `S0_clean`: VM 초기 상태.
  - `S1_os`: OS 설치 완료.
  - `S2_server`: 서버 설정 완료.
  - `S3_client`: 클라이언트 설정 완료.
  - `S4_backup`: 백업 완료.
  - `S5_restored`: 백업 복원 완료.

- **스냅샷 복구 규칙**:
  - `revertToSnapshot` 명령어 사용 시, 해당 스냅샷으로 VM을 복구합니다.
  - 예: `vmrun -T ws revertToSnapshot "D:\vm\vms\your_vm.vmx" S1_os`

### 3.2 테스트 계정 생성과 권한

- **계정 생성**:
  - 테스트 계정 `testuser` 생성.
  - `sudo` 권한 부여.

  ```bash
  sudo adduser testuser
  sudo usermod -aG sudo testuser
  ```

- **비밀번호 설정**:
  - 비밀번호는 `D:\vm\secrets`에 저장.
  - 예: `echo "testuser:your_password" | sudo chpasswd`

### 3.3 스크린샷 캡처 규격

- **파일명 규칙**:
  - `YYYYMMDD_HHMMSS_<스냅샷이름>.png`
  - 예: `20231001_123456_S0_clean.png`

- **저장 위치**:
  - `D:\vm\evidence\`

- **캡처 시점**:
  - 각 스냅샷 생성 직후.
  - 예: `vmrun -T ws captureScreen "D:\vm\vms\your_vm.vmx" "D:\vm\evidence\20231001_123456_S0_clean.png"`

## 4. 실행 절차 — 리부팅 후 순서를 번호 목록으로(P0 점검부터 첫 캡처까지)

1. **P0 점검**:
   - VMware Workstation Pro 설치 확인.
   - `vmrun.exe` 경로 확인 (`C:\Program Files (x86)\VMware\VMware Workstation\vmrun.exe` 또는 `C:\Program Files\VMware\VMware Workstation\vmrun.exe`).

2. **P1 VM 설정**:
   - VM 네트워크 설정 (`VMnet1` 서브넷 확인).
   - 고정 IP 설정 (`192.168.56.20`).

3. **P2 VMware Tools 설치**:
   - VM 실행 후 VMware Tools 설치.
   - `vmrun -T ws start "D:\vm\vms\your_vm.vmx" nogui`
   - `vmrun -T ws installTools "D:\vm\vms\your_vm.vmx"`

4. **P3 초기 스냅샷 생성**:
   - `S0_clean` 스냅샷 생성.
   - `vmrun -T ws snapshot "D:\vm\vms\your_vm.vmx" S0_clean "Initial clean state"`

5. **P4 OS 설치**:
   - OS 설치 진행.
   - 설치 완료 후 `S1_os` 스냅샷 생성.
   - `vmrun -T ws snapshot "D:\vm\vms\your_vm.vmx" S1_os "OS installation complete"`

6. **P5 서버 설정**:
   - 서버 설정 진행.
   - 설정 완료 후 `S2_server` 스냅샷 생성.
   - `vmrun -T ws snapshot "D:\vm\vms\your_vm.vmx" S2_server "Server configuration complete"`

7. **P6 클라이언트 설정**:
   - 클라이언트 설정 진행.
   - 설정 완료 후 `S3_client` 스냅샷 생성.
   - `vmrun -T ws snapshot "D:\vm\vms\your_vm.vmx" S3_client "Client configuration complete"`

8. **P7 백업 설정**:
   - 백업 설정 진행.
   - 백업 완료 후 `S4_backup` 스냅샷 생성.
   - `vmrun -T ws snapshot "D:\vm\vms\your_vm.vmx" S4_backup "Backup complete"`

9. **P8 백업 복원**:
   - `S4_backup` 스냅샷으로 복구.
   - `vmrun -T ws revertToSnapshot "D:\vm\vms\your_vm.vmx" S4_backup`

10. **P9 최종 스냅샷 생성**:
    - `S5_restored` 스냅샷 생성.
    - `vmrun -T ws snapshot "D:\vm\vms\your_vm.vmx" S5_restored "Backup restored"`

11. **P10 스크린샷 캡처**:
    - 각 스냅샷 생성 직후 스크린샷 캡처.
    - 예: `vmrun -T ws captureScreen "D:\vm\vms\your_vm.vmx" "D:\vm\evidence\20231001_123456_S0_clean.png"`

12. **P11 종료**:
    - VM 종료.
    - `vmrun -T ws stop "D:\vm\vms\your_vm.vmx"`
