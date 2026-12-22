# 1부. 설치·초기 접속·포트·의존성

Server 1대가 Client 의 디스크를 이미지로 받아 저장하는 구성입니다. 이 장은 설치부터 첫 화면 접속, 방화벽 포트 개방까지 다룹니다.

!!! info "이 매뉴얼의 실측 환경"
    | 역할 | 주소 | 내용 |
    |---|---|---|
    | Server | 192.168.96.129 | UrBackup Server 2.5.39 (Windows), 저장 위치 `C:\urbackup_store` |
    | Client | 192.168.96.130 | 백업 대상 Windows, UrBackup Client |

## 1. 통신·포트 구성도

```mermaid
%%{init: {"theme":"base","themeVariables":{"fontFamily":"Pretendard, -apple-system, Malgun Gothic, sans-serif","fontSize":"14px","background":"#FFFFFF","primaryColor":"#F5F5F7","primaryBorderColor":"#86868B","primaryTextColor":"#1D1D1F","secondaryColor":"#F5F5F7","tertiaryColor":"#FFFFFF","lineColor":"#86868B","clusterBkg":"#FFFFFF","clusterBorder":"#E5E5E7","edgeLabelBackground":"#FFFFFF","textColor":"#1D1D1F"},"flowchart":{"curve":"basis","nodeSpacing":40,"rankSpacing":60,"htmlLabels":true}}}%%
flowchart LR
    B["관리자 PC<br/>웹 브라우저"] -- "TCP 55414 (웹 UI)" --> S
    subgraph S["UrBackup Server 192.168.96.129"]
        W["웹 UI / FastCGI<br/>55413·55414"]
        ST[("백업 저장소<br/>C:\urbackup_store")]
        W --- ST
    end
    subgraph C["UrBackup Client 192.168.96.130"]
        CB["Client 서비스<br/>35621·35623"]
    end
    classDef box fill:#F5F5F7,stroke:#86868B,stroke-width:1px,color:#1D1D1F
    classDef pt fill:#FFFFFF,stroke:#0071E3,stroke-width:1px,color:#1D1D1F
    class W,ST,CB,B box
    style S fill:#FFFFFF,stroke:#0071E3,stroke-width:1px
    style C fill:#FFFFFF,stroke:#86868B,stroke-width:1px
    S -- "UDP 35622 탐색(브로드캐스트)" --> C
    S -- "TCP 35623 명령" --> C
    C -- "TCP 35621 이미지 전송" --> S
```

## 2. 포트 표

| 구분 | 프로토콜 | 포트 | 방향 | 용도 |
|---|---|---|---|---|
| Server | TCP | 55414 | 관리자 PC → Server | 웹 UI (HTTP) |
| Server | TCP | 55413 | 내부 | FastCGI (웹 UI 내부 연결) |
| Server | TCP | 55415 | 외부 Client → Server | 인터넷 Client 접속(사내 전용이면 열지 않음) |
| Client | TCP | 35621 | Server ↔ Client | 파일·이미지 데이터 전송 |
| Client | UDP | 35622 | Server → Client | Client 자동 탐색 |
| Client | TCP | 35623 | Server → Client | 백업 시작 등 명령 |

!!! tip "사내망만 쓸 때"
    55415 는 열지 않아도 됩니다. 같은 대역(192.168.96.0/24) 안에서만 쓰면 위 표의 나머지 5개로 충분합니다.

## 3. 의존성

| 항목 | 요구 사항 | 확인 방법 |
|---|---|---|
| OS | Windows 10/11 또는 Server 2016 이상 | `winver` |
| 디스크 여유 | Server 저장소가 Client 사용량보다 충분히 커야 함 (이번 실측: Client 12.2GB, 이미지 1회 약 5.4GB) | 탐색기 → 속성 |
| 관리자 권한 | 설치·서비스 등록에 필요 | 관리자 권한 PowerShell |
| 네트워크 | Server·Client 가 같은 대역, 서로 ping 응답 | `ping 192.168.96.130` |
| 복구용 ISO | UrBackup Restore Stick 2.6.0 (5부에서 사용) | 파일 크기 1,063,256,064 바이트 |

## 4. 설치

=== "Server"

    1. 공식 사이트 `urbackup.org/download.html` 에서 Server 설치 파일을 받습니다.
    2. 관리자 권한으로 실행하고 기본값으로 설치합니다.
    3. 방화벽 포트를 엽니다.

    ```powershell title="Server 방화벽 (관리자 PowerShell)"
    New-NetFirewallRule -DisplayName "UrBackup Web" -Direction Inbound -Protocol TCP -LocalPort 55413,55414 -Action Allow
    New-NetFirewallRule -DisplayName "UrBackup Discovery" -Direction Inbound -Protocol UDP -LocalPort 35622 -Action Allow
    ```

    4. 서비스가 떠 있는지 확인합니다.

    ```powershell title="Server 서비스 확인"
    Get-Service | Where-Object { $_.Name -like "UrBackup*" }
    ```

=== "Client"

    1. Server 화면의 Add new client 로 만든 설치 파일, 또는 공식 Client 설치 파일을 백업 대상 PC 에 설치합니다.
    2. 방화벽 포트를 엽니다.

    ```powershell title="Client 방화벽 (관리자 PowerShell)"
    New-NetFirewallRule -DisplayName "UrBackup Client TCP" -Direction Inbound -Protocol TCP -LocalPort 35621,35623 -Action Allow
    New-NetFirewallRule -DisplayName "UrBackup Client UDP" -Direction Inbound -Protocol UDP -LocalPort 35622 -Action Allow
    ```

    3. 서비스를 확인합니다.

    ```powershell title="Client 서비스 확인"
    Get-Service UrBackupClientBackend
    ```

## 5. 초기 접속

브라우저에서 아래 주소를 엽니다.

```text title="웹 UI 주소"
http://192.168.96.129:55414
```

Status 화면에서 Client 행이 **Online** 이면 정상입니다. 이미지를 클릭하면 원본 크기로 확대됩니다.

<figure markdown="span">
  ![Status 화면 — Client 가 Online 인지 확인](img/s1_01_status_before.png){ loading=lazy }
  <figcaption>Status 화면 — Client 가 Online 인지 확인</figcaption>
</figure>

- [x] Server 서비스 기동
- [x] 웹 UI 접속 (55414)
- [ ] Status 에서 Client Online 확인
- [ ] Settings 에서 저장 경로 지정 (`C:\urbackup_store`)

## 6. 접속 실패 시

!!! warning "웹 UI 가 열리지 않을 때"
    1. Server 에서 `Test-NetConnection 127.0.0.1 -Port 55414` 가 True 인지 봅니다. False 면 서비스가 멈춘 것입니다.
    2. Server 로컬에서는 열리고 다른 PC 에서 안 열리면 방화벽 문제입니다. 2번 포트 표의 55414 를 확인합니다.
    3. 주소 대역이 다르면(VPN·다른 VLAN) 라우팅부터 확인합니다.

!!! warning "Client 가 Offline 으로 보일 때"
    1. Client 에서 `Get-Service UrBackupClientBackend` 가 Running 인지 봅니다.
    2. Client 방화벽에 TCP 35621·35623, UDP 35622 가 열려 있는지 봅니다.
    3. 자동 탐색이 막힌 망이면 Server 의 Settings 에서 Client 주소를 직접 지정합니다.

??? note "Server 서비스 재시작 명령"
    ```powershell
    Restart-Service -Name "UrBackup Server"
    ```
    서비스 이름은 설치 버전에 따라 다를 수 있어 `Get-Service` 결과의 이름을 그대로 씁니다.
