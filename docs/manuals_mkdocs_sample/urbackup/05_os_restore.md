# 5부. OS 이미지 베어메탈 복구

Client 의 Windows 전체를 Server 에 저장된 이미지로 되돌리는 절차입니다. Restore Stick(ISO)으로 부팅해 Server 의 이미지를 내려받아 디스크에 씁니다.

!!! danger "대상 디스크 내용이 전부 지워집니다"
    `Start restore` 를 누르는 순간 선택한 디스크의 기존 데이터는 모두 덮어써집니다. 디스크 이름·크기를 두 번 확인하고, 남길 파일은 먼저 다른 곳에 옮깁니다. 되돌릴 수 없습니다.

## 시작 전 점검

- [ ] Server 에 복구할 시점의 이미지 3건(C:, ESP, SYSVOL)이 있다 — Backups → Client → Image backups
- [ ] Restore Stick 2.6.0 ISO 가 Client 에 연결(Connected)되어 있다
- [ ] Server(192.168.96.129)가 켜져 있고 Client 와 통신된다
- [ ] 대상 디스크의 남길 데이터를 옮겼다

<figure markdown="span">
  ![Server 의 Image backups — C:, ESP, SYSVOL 3건이 있어야 복구 가능](img/s3_07_image_backups.png){ loading=lazy }
  <figcaption>Server 의 Image backups — C:, ESP, SYSVOL 3건이 있어야 복구 가능</figcaption>
</figure>

!!! warning "버전 차이"
    Server 는 2.5.39, Restore Stick 은 2.6.0 입니다. 복구 부팅 후 Server 연결이 안 되면 Server 를 2.6.0 으로 올립니다.

## 복구 단계

**1 → 2 → 3 → 4 → 5 → 6 → 7** 순서로 진행합니다. 각 그림은 클릭하면 원본 크기로 열립니다.

### 1단계. ISO 로 부팅

Client 를 켜고 부팅 메뉴(Esc)에서 CD/DVD 를 고릅니다. 첫 항목 `Start UrBackup Restore (amd64)` 에서 Enter 를 누릅니다.

<figure markdown="span">
  ![GRUB 부팅 메뉴 — 첫 항목 선택](img/s4_01_restore_grub.png){ loading=lazy }
  <figcaption>GRUB 부팅 메뉴 — 첫 항목 선택</figcaption>
</figure>

### 2단계. 화면 모드 선택

`Graphical/modern interface (recommended)` 를 고르고 OK 를 누릅니다.

<figure markdown="span">
  ![사용자 인터페이스 선택](img/s4_03_ui_select.png){ loading=lazy }
  <figcaption>사용자 인터페이스 선택</figcaption>
</figure>

### 3단계. 키보드·시간대

키보드 배열과 시간대는 Skip 해도 됩니다. 한글 입력이 필요하면 여기서 지정합니다.

<figure markdown="span">
  ![키보드 배열 선택](img/s4_04_restore_next.png){ loading=lazy }
  <figcaption>키보드 배열 선택</figcaption>
</figure>

### 4단계. Client·이미지·대상 디스크 선택

Select client 는 `Client`, Select image 는 복구할 시점의 `C: - 날짜` 를 고릅니다.

<figure markdown="span">
  ![이미지 목록에서 복구 시점 선택](img/s4_10_image_selected.png){ loading=lazy }
  <figcaption>이미지 목록에서 복구 시점 선택</figcaption>
</figure>

Select disk to restore to 에서 **대상 디스크**를 고릅니다. 이번 실측은 VMware Virtual NVMe Disk 40G(`/dev/nvme0n1`) 한 개였습니다.

<figure markdown="span">
  ![대상 디스크 선택 — 크기와 장치명 확인](img/s4_12_disk_selected.png){ loading=lazy }
  <figcaption>대상 디스크 선택 — 크기와 장치명 확인</figcaption>
</figure>

### 5단계. 검토 화면 확인

Review 를 누르면 덮어쓰기 경고와 함께 이미지·대상 디스크가 표시됩니다.

<figure markdown="span">
  ![Review — 이미지와 대상 디스크 최종 확인](img/s4_13_after_review.png){ loading=lazy }
  <figcaption>Review — 이미지와 대상 디스크 최종 확인</figcaption>
</figure>

!!! danger "여기가 마지막 확인 지점"
    화면의 `Data on the destination disk will be overwritten!` 문구 아래 디스크가 의도한 디스크인지 봅니다. 맞으면 `Start restore`, 아니면 `Back` 입니다.

### 6단계. 복구 진행

C:, ESP, SYSVOL 순서로 복구됩니다. 이번 실측의 속도는 초당 약 750~900 Mbit 였습니다.

<figure markdown="span">
  ![복구 진행률](img/s4_15_progress.png){ loading=lazy }
  <figcaption>복구 진행률</figcaption>
</figure>

### 7단계. 완료 후 재부팅

진행률이 초록색 100% 로 바뀌면 끝입니다. ISO 를 뺀 뒤 `Restart machine` 을 누릅니다.

<figure markdown="span">
  ![복구 완료 — Restart machine](img/s4_17_finished.png){ loading=lazy }
  <figcaption>복구 완료 — Restart machine</figcaption>
</figure>

## 복구 검증 기준

아래 4개를 모두 만족해야 복구 성공으로 봅니다.

- [ ] Windows 로고 뒤 잠금 화면(로그인 화면)까지 부팅된다
- [ ] 백업 시점의 계정으로 로그인된다
- [ ] 백업 시점에 있던 파일·프로그램이 그대로 열린다
- [ ] 로그인 후 UrBackup Client 서비스가 Running 이고 Server Status 에서 Online 이다

<figure markdown="span">
  ![복구 후 Windows 부팅 — 잠금 화면 도달](img/s4_18_windows_boot.png){ loading=lazy }
  <figcaption>복구 후 Windows 부팅 — 잠금 화면 도달</figcaption>
</figure>

??? note "복구가 실패하거나 부팅이 안 될 때"
    - Server 를 찾지 못함: Server 주소 192.168.96.129 를 직접 입력하고, Server 방화벽 TCP 55414 를 확인합니다.
    - 부팅 화면에서 멈춤: 3개 볼륨(C:, ESP, SYSVOL)을 모두 같은 시점으로 복구했는지 봅니다. 하나라도 빠지면 부팅하지 않습니다.
    - 디스크가 목록에 없음: 가상 디스크 컨트롤러 종류(NVMe/SATA)가 Restore Stick 에서 인식되는지 봅니다.
