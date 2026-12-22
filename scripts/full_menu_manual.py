"""UrBackup·Bareos 전 메뉴 Word 매뉴얼 생성 (실무 운영 6부 구조). 비밀번호는 <관리자 비밀번호> 로 마스킹.
사용: python scripts/full_menu_manual.py  (기존 캡처만 사용, VM 기동 없음)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from manual_lib import Doc, draw_arch

R = Path(__file__).resolve().parent.parent / "docs/reports"


# ================================================================== UrBackup
def urbackup():
    base = R / "urbackup_manual"
    F = base / "full"
    d = Doc("UrBackup 운영 매뉴얼 (설치·계정·정책·모니터링·복구·FAQ)",
            "UrBackup Server 2.5.39 · 접속 http://192.168.96.129:55414 · 2026-12-22 · 화면은 실제 운영 랩에서 직접 캡처")

    # ---------------------------------------------------------- 1부
    d.H("1부. 설치·초기 접속", 1, "p1")
    d.H("1-1. 구성도와 번호별 이동표", 2, "p1_arch")
    d.para("서버 1대가 백업을 저장하고, 각 PC 에 설치한 클라이언트가 서버와 통신함. 백업 종류는 파일 백업(Full/증분)과 이미지 백업(디스크 통째).")
    draw_arch(F / "diag_arch.png", {
        1: ("관리자 PC 브라우저", "http://서버IP:55414", 40, 60, 360, 110, "#e0f2fe"),
        2: ("UrBackup Server", "192.168.96.129 (Windows)\n웹 55414 / 클라이언트 55415", 520, 300, 400, 130, "#dcfce7"),
        3: ("백업 대상 PC (클라이언트)", "서비스 실행 · 파일 35621\n탐색 UDP 35622", 1000, 60, 360, 130, "#fef9c3"),
        4: ("백업 저장소", "C:\\urbackup_store\n(가장 큰 디스크로 지정)", 520, 600, 400, 110, "#f3e8ff"),
        5: ("복구 USB/ISO 부팅 PC", "빈 디스크 PC 에서 이미지 복구", 1000, 560, 360, 110, "#fee2e2"),
        6: ("메일 서버 (SMTP)", "실패·경고 알림 발송", 40, 560, 360, 110, "#f1f5f9"),
    }, [(1, 2, "TCP 55414"), (3, 2, "TCP 55415"), (2, 3, "TCP 35621 · UDP 35623"), (2, 4, "로컬 디스크"),
        (5, 2, "TCP 55415"), (2, 6, "SMTP 25/465/587")])
    d.pic(F / "diag_arch.png", "그림 1. 전체 구성도 (번호는 아래 표와 동일)")
    d.grid(["번호", "구성요소", "역할", "바로가기"], [
        ["①", "관리자 PC 브라우저", "웹 UI 접속", "1-5. 접속과 화면 구조"],
        ["②", "UrBackup Server", "백업 수집·정책·웹 UI", "1-3. 서버 설치 순서"],
        ["③", "클라이언트 PC", "백업 대상, 에이전트 설치", "1-4. 클라이언트 설치"],
        ["④", "백업 저장소", "백업 파일 보관 경로", "3-1. 서버 저장 경로·정리 시간"],
        ["⑤", "복구 USB/ISO", "OS 통째 복구", "5부. 복구"],
        ["⑥", "메일 서버", "실패 알림", "4-5. 메일 알림"],
    ], [0.6, 1.8, 2.2, 1.9], {(0, 3): "p1_conn", (1, 3): "p1_srv", (2, 3): "p1_cli", (3, 3): "p3_server", (4, 3): "p5", (5, 3): "p4_mail"})

    d.H("1-2. 설치 패키지·의존성", 2, "p1_dep")
    d.grid(["대상", "필요 항목", "비고"], [
        ["서버 (Windows)", "UrBackup Server 2.5.x 설치 파일(.exe)", "서비스 자동 등록. 설치 경로 기본값 사용. 저장소 디스크 별도 확보"],
        ["서버 (Linux)", "공식 설치 스크립트 또는 배포판 패키지, 웹 UI 용 FastCGI 내장", "Rocky 9 는 EPEL 저장소 활성 후 dnf 로 설치. 방화벽 55414/tcp 허용"],
        ["Windows 클라이언트", "UrBackup Client 2.5.x 설치 파일(.exe)", ".exe 는 대화형·무인 설치(/S) 지원. 이 랩은 .exe 사용, .msi 는 사용하지 않음. 볼륨 섀도 복사(VSS) 서비스 사용 설정 확인"],
        ["Windows 이미지 백업", "관리자 권한, 시스템 예약 파티션 포함 전체 볼륨", "VSS 가 꺼져 있으면 이미지 백업 실패"],
        ["Linux 클라이언트", "설치 스크립트(.sh), 커널 스냅샷 모듈(dattobd) 또는 LVM", "스냅샷 방식이 없으면 일관성 없는 백업이 됨. 주의: 운영 서버는 사전 시험 필수"],
        ["복구 환경", "UrBackup Restore 이미지(USB/ISO)", "복구 PC 가 서버에 LAN 으로 접속 가능해야 함"],
    ], [1.4, 2.6, 2.5])

    d.H("1-3. 서버 설치 순서", 2, "p1_srv")
    d.bullets([
        "서버에 설치 파일 실행 → 설치 마침 후 서비스 UrBackup Server 가 실행 중인지 확인함.",
        "방화벽에서 아래 1-6 포트 표의 서버 쪽 포트를 허용함.",
        "브라우저로 http://서버IP:55414 접속 → Status 화면이 뜨면 정상.",
        "Settings → General → Server 에서 백업 저장 경로를 가장 큰 디스크로 지정함(3-1 참조).",
        "Settings → Users 에서 관리자 계정 생성 (2부 참조). 이 단계 전까지는 로그인 없이 누구나 접속됨.",
    ], "List Number")
    d.H("1-4. 클라이언트 설치", 2, "p1_cli")
    d.pic(F / "11_add_new_client.png", "그림 2. Status → Add new client")
    d.kv([("용도", "백업할 PC 를 서버에 등록하고 설치 파일을 받는 창"),
          ("순서", "Add new client → 이름 입력 → LAN 클라이언트(자동 탐색) 또는 인터넷 클라이언트(서버 주소·인증 키 발급) → 설치 파일(Windows/Linux/Mac) 다운로드 → 대상 PC 에서 설치"),
          ("확인", "설치 후 1~2분 안에 Status 목록에 Online 으로 표시됨"),
          ("주의", "클라이언트 이름은 중복 불가. 인터넷 클라이언트의 인증 키는 외부 유출 금지")])
    d.para("")
    d.H("1-5. 접속과 화면 구조", 2, "p1_conn")
    d.bullets([
        "주소: http://<서버 IP>:55414 (이 랩은 192.168.96.129). 같은 망의 브라우저에서 접속.",
        "상단 메뉴 6개: Status · Activities · Backups · Logs · Statistics · Settings. 하단 왼쪽은 언어, 오른쪽은 버전·About.",
        "관리자 계정을 만들기 전에는 로그인 없이 열림(익명 접근). 운영 전 반드시 계정 생성.",
        "로그인 정보 표기: 계정 admin / 비밀번호 <관리자 비밀번호> (문서에는 마스킹, 실제 값은 별도 보관).",
    ])
    d.pic(F / "12_about.png", "그림 3. About — 버전·라이선스")
    d.H("1-6. 전체 포트·방화벽 표", 2, "p1_port")
    d.grid(["포트", "TCP/UDP", "출발 → 도착", "용도", "방화벽"], [
        ["55414", "TCP", "관리자 PC → 서버", "웹 UI", "서버 인바운드 허용"],
        ["55413", "TCP", "웹 서버 → 서버 내부", "FastCGI (내부 통신)", "외부 개방 불필요"],
        ["55415", "TCP", "클라이언트 → 서버", "인터넷 클라이언트·복구 환경 접속", "서버 인바운드 허용"],
        ["35623", "UDP", "서버 → 클라이언트(브로드캐스트)", "LAN 클라이언트 자동 탐색", "서버 아웃바운드 허용"],
        ["35622", "UDP", "클라이언트 ↔ 서버", "탐색 응답", "클라이언트 인바운드 허용"],
        ["35621", "TCP", "서버 → 클라이언트", "파일 백업 전송 (클라이언트 서비스 포트)", "클라이언트 인바운드 허용"],
        ["25/465/587", "TCP", "서버 → 메일 서버", "알림 메일(SMTP)", "서버 아웃바운드 허용"],
    ], [0.9, 0.8, 1.9, 1.9, 1.3])
    d.para("주의: Windows 방화벽은 설치 시 자동 예외가 추가되지만, 망 방화벽·보안 장비는 직접 열어야 함.")

    # ---------------------------------------------------------- 2부
    d.H("2부. 계정·권한", 1, "p2")
    d.para("처음 설치하면 사용자가 없어 'Status' 상단에 사용자 미설정 경고가 표시됨. 가장 먼저 관리자 1명 생성.")
    d.menu(2, "2-1. Settings → Users (웹 사용자)", F / "09_settings_users.png", "그림 4. Settings → Users", [
        "웹 UI 로그인 사용자와 권한 관리.",
        "Create user(이름·비밀번호·권한: 전체 관리자 또는 특정 메뉴·특정 클라이언트만), 사용자 목록, 삭제, 비밀번호 변경.",
        "관리자 1명 + 점검 전용 계정(Status/Logs 만 부여) 구성. 비밀번호는 문서·메신저에 평문으로 남기지 않음.",
        "관리자 비밀번호 분실 시 서버에서 urbackupsrv reset-admin 으로 재설정. 계정이 없으면 누구나 설정 변경 가능.",
    ], "p2_users")
    d.menu(2, "2-2. Settings → LDAP/AD", F / "08_settings_ldap.png", "그림 5. Settings → LDAP/AD", [
        "회사 Active Directory/LDAP 계정으로 웹 UI 로그인 연동.",
        "Enable, 서버 주소, 포트, 로그인 이름 패턴, 그룹 매핑, 연결 테스트.",
        "소규모 환경은 미사용. 도입 시 '관리자 그룹' 매핑으로 일반 사용자와 관리자 분리.",
        "연동 설정 오류 시 로그인 불가. 로컬 관리자 계정 1개는 반드시 유지.",
    ], "p2_ldap")
    d.menu(2, "2-3. Client settings → Permissions (PC 사용자 권한)", F / "10_client_03_permissions.png", "그림 6. Client settings → Permissions", [
        "클라이언트 PC 사용자가 직접 할 수 있는 동작 제한.",
        "백업 시작·설정 변경·복구·백업 삭제 허용 여부, 트레이 아이콘 표시 여부.",
        "일반 직원 PC 는 '백업 시작'만 허용하고 설정 변경은 차단.",
        "너무 느슨하면 사용자가 백업 대상을 끄는 사고 발생.",
    ], "p2_perm")

    # ---------------------------------------------------------- 3부
    d.H("3부. 백업 정책", 1, "p3")
    d.para("서버 전체 기본값은 Settings → General, PC·그룹별 값은 Settings → Client settings 에서 설정. 이 랩에서는 값을 바꾸지 않고 화면만 캡처함.")
    d.menu(2, "3-1. General → Server (서버 일반)", F / "06_settings_general_server.png", "그림 7. Settings → General → Server", [
        "서버 전체에 적용되는 기본 동작 설정.",
        "Backup storage path(저장 경로), 서버 이름, 최대 동시 백업 수, 이미지 백업 임시 폴더, Cleanup 시간 창, 전역 소프트 쿼터, 인터넷 클라이언트 허용, 서버 URL.",
        "저장 경로는 가장 큰 디스크로 지정(이 랩은 C:\\urbackup_store). 경로 변경은 첫 백업 이전에 끝냄. Cleanup 시간 창은 심야로 지정.",
        "백업이 있는 상태에서 경로를 바꾸면 기존 백업이 따라가지 않음.",
    ], "p3_server")
    d.H("3-2. Client settings 탭별 정책", 2, "p3_client")
    d.para("서버 기본값을 그대로 쓰거나 PC·그룹별로 덮어씀. 'Add new group' 으로 그룹 생성 가능.")
    tabs = [
        ("10_client_01_file_backups.png", "File Backups", "파일 백업 주기·보관·대상 폴더 지정.", "Full·증분 주기와 보관 개수, 백업 시간대(Backup window), 포함/제외 폴더, 최적화 옵션.", "서버 기본은 Full 7일·증분 1시간. 대상 폴더는 최소로 지정해 용량 절약.", "보관 개수를 줄이면 오래된 백업이 다음 정리 때 삭제됨."),
        ("10_client_02_image_backups.png", "Image Backups", "디스크 통째(이미지) 백업 주기·보관·대상 볼륨 지정.", "이미지 Full/증분 주기, 보관 개수, 대상 볼륨(ALL 또는 C: 등), 이미지 형식(VHDX), 백업 창.", "OS 통째 복구가 목적이면 이미지 백업만 켜고 파일 백업은 끔(이 랩 구성).", "이미지 Full 은 디스크 크기만큼 시간·용량 소요. 낮 시간대 실행 시 PC 지연."),
        ("10_client_05_archive.png", "Archive", "특정 백업을 장기 보관하는 규칙.", "아카이브 주기(예: 매월), 보관 기간, 대상 백업 종류.", "월 1회 Full 을 1년 보관하는 식으로 규정 보존용 사용.", "아카이브는 자동 삭제 제외 대상이라 용량을 계속 차지."),
        ("10_client_04_client.png", "Client", "클라이언트 측 부가 동작·이름·그룹 지정.", "백업 전/후 스크립트, 인터넷 연결 모드 표시, 클라이언트 제거 옵션.", "DB 덤프 같은 사전 작업을 백업 직전에 실행할 때 사용.", "스크립트 실패 시 해당 백업을 건너뛸 수 있음."),
        ("10_client_09_advanced.png", "Advanced", "전송·성능·보안 세부 옵션.", "전송 모드(raw/hashed), 암호화/압축, 속도 제한, 임시 파일 위치, 디버그 옵션.", "인터넷 클라이언트는 전송 모드와 속도 제한으로 회선 보호.", "기본값이 대부분 적정. 이유 없이 변경 금지."),
    ]
    for fn, title, u, items, tip, warn in tabs:
        d.menu(3, f"Client settings → {title}", F / fn, f"그림. Client settings → {title}", [u, items, tip, warn])
    d.para("참고: 'Server', 'Local/passive clients', 'Internet/Active clients' 탭은 서버 버전·설정에 따라 표시됨. 로컬 LAN 클라이언트는 UDP 브로드캐스트로 자동 탐색, 인터넷 클라이언트는 서버 주소·인증 키 필요.")

    # ---------------------------------------------------------- 4부
    d.H("4부. 실시간 백업 조회·모니터링", 1, "p4")
    d.menu(2, "4-1. Status (상태)", F / "01_status.png", "그림 8. Status — 클라이언트 목록과 상태", [
        "서버가 아는 모든 클라이언트의 현재 상태 확인. 첫 화면.",
        "Computer name, Status(Online/Offline), Last file backup, Last image backup, 백업 상태(OK/오래됨), 진행 중 작업, 상단 경고, 하단 버튼 Add new client / Remove selected / Show all clients.",
        "매일 아침 'OK' 가 아닌 행만 확인. 컬럼 표시/CSV/인쇄 버튼으로 보고서 출력 가능.",
        "Offline 은 통신 불가 의미. 전원·방화벽·서비스 확인. 경고 배너의 'Stop showing' 은 영구 숨김이므로 원인 해결 후에만 클릭.",
    ], "p4_status")
    d.menu(2, "4-2. Activities (작업 현황)", F / "02_activities.png", "그림 9. Activities — 진행 중·최근 완료 작업", [
        "진행 중인 백업/복구와 최근 완료 작업 확인.",
        "위쪽: 진행 중 작업(클라이언트, 종류, 진행률, 속도, 남은 시간, 중지 버튼). 아래쪽: 최근 완료 작업(시간, 소요, 크기, 결과).",
        "수동 백업 시작 후 진행률 확인. 속도 항목으로 네트워크·디스크 병목 판단.",
        "'중지' 는 해당 백업을 불완전 종료시키므로 꼭 필요할 때만 사용.",
    ], "p4_act")
    d.menu(2, "4-3. Logs (로그)", F / "04_logs.png", "그림 10. Logs — 서버·클라이언트 로그", [
        "백업 성공/실패 사유와 서버 내부 메시지 확인.",
        "Time, Client, Message, 로그 레벨(Info/Warning/Error), 클라이언트 필터, 로그 보고 메일 설정 링크.",
        "실패 건은 Activities 의 로그 링크 또는 여기서 Error 만 필터링해 원인 확인.",
        "로그는 일정 기간 후 자동 정리됨. 장애 증빙은 CSV/Copy 로 별도 보관.",
    ], "p4_logs")
    d.menu(2, "4-4. Statistics (통계)", F / "05_statistics.png", "그림 11. Statistics — 사용량 통계", [
        "클라이언트별 저장소 사용량 확인.",
        "Clients, Files, File backup size, Image backup size, Used 합계, 일별 사용량 그래프.",
        "월말 캡처로 증가 속도를 추정, 보관 개수·기간 조정과 증설 시점 판단에 사용.",
        "통계는 하루 1회 정도 갱신되므로 방금 한 백업은 바로 반영되지 않을 수 있음.",
    ], "p4_stat")
    d.menu(2, "4-5. 메일 알림 (Settings → Mail)", F / "07_settings_mail.png", "그림 12. Settings → Mail", [
        "백업 실패·경고를 메일로 수신하는 SMTP 설정.",
        "SMTP 서버·포트·SSL, 계정/비밀번호(<SMTP 비밀번호>), 보내는 사람, 테스트 수신 주소, Send test mail 버튼.",
        "설정 후 테스트 메일로 수신 확인. 로그 보고 수신자도 함께 지정.",
        "SMTP 비밀번호는 서버에 저장됨. 전용 계정(앱 비밀번호) 사용.",
    ], "p4_mail")
    d.menu(2, "4-6. Client settings → Alerts (경고 기준)", F / "10_client_06_alerts.png", "그림 13. Client settings → Alerts", [
        "백업이 오래됐을 때 경고를 띄우는 기준 설정.",
        "Status 에서 경고/오류로 표시할 최대 경과 시간(파일·이미지 별), 알림 메일 대상.",
        "노트북은 길게, 서버는 짧게 설정.",
        "기준이 너무 짧으면 상시 경고가 떠서 무뎌짐.",
    ], "p4_alert")
    d.H("4-7. 일일 점검 체크리스트", 2, "p4_check")
    d.bullets(["Status: 모든 클라이언트 Online · 백업 OK 확인", "Activities: 멈춘 작업 없는지 확인", "Logs: Error 필터로 최근 24시간 오류 확인",
               "Statistics: 월 1회 사용량 추세 확인 후 보관 개수 조정", "Settings → Users: 계정·비밀번호 점검(<관리자 비밀번호> 는 별도 안전 보관)"], "List Number")

    # ---------------------------------------------------------- 5부
    d.H("5부. 복구 (파일 + OS 이미지)", 1, "p5")
    d.menu(2, "5-1. 파일 복구 (Backups 메뉴)", F / "03_backups.png", "그림 14. Backups — 클라이언트별 마지막 백업", [
        "클라이언트별 백업 이력 조회 후 파일 내려받기·복구.",
        "Computer name 선택 → 백업 시점 목록(Full/Incremental, 크기, 보관 여부) → 시점 클릭 → 폴더 트리, 파일 다운로드, 폴더 ZIP, Restore(원 위치). 이미지 백업은 볼륨 목록과 Mount/Download(VHD).",
        "삭제한 파일 1~2개는 해당 날짜 시점을 열어 바로 내려받는 방식이 가장 빠름. 시점별 '보관(Keep)' 표시 시 자동 삭제 제외.",
        "원 위치 복구는 현재 파일을 덮어씀. 먼저 다른 경로로 내려받아 비교 후 반영.",
    ], "p5_file")
    d.H("5-2. OS 이미지 복구 (복구 USB/ISO)", 2, "p5_os")
    d.para("빈 디스크 PC 를 복구 이미지로 부팅 → 서버 선택 → 이미지·대상 디스크 선택 → 복원 → 재부팅. 아래는 실제 랩에서 완주한 화면.")
    S = base
    for fn, cap in [("s4_02_restore_menu.png", "그림 15. 복구 부팅 메뉴"), ("s4_09_image_list.png", "그림 16. 복구할 이미지 목록"),
                    ("s4_12_disk_selected.png", "그림 17. 대상 디스크 선택"), ("s4_15_progress.png", "그림 18. 복원 진행"),
                    ("s4_17_finished.png", "그림 19. 복원 완료"), ("s4_18_windows_boot.png", "그림 20. 복구 후 Windows 부팅 확인")]:
        if (S / fn).exists():
            d.pic(S / fn, cap)
    d.para("주의: 대상 디스크는 전부 지워짐. 대상 디스크 용량은 원본 이상이어야 함. 상세 절차와 전 과정은 UrBackup_DR_Manual.docx 참조. 분기마다 복구 리허설 실시.")

    # ---------------------------------------------------------- 6부
    d.H("6부. 트러블슈팅·FAQ", 1, "p6")
    d.grid(["증상", "원인 확인", "조치"], [
        ["클라이언트가 Offline", "PC 전원, 클라이언트 서비스, 방화벽 35621/35622", "서비스 재시작, 방화벽 허용 후 Status 새로고침"],
        ["클라이언트가 목록에 안 보임", "UDP 브로드캐스트가 다른 대역으로 차단", "Add new client 로 수동 등록(인터넷 클라이언트 방식)"],
        ["이미지 백업 실패", "VSS 서비스 중지, 디스크 여유 부족", "VSS 시작, 저장소 여유 확보 후 재실행. Logs 의 Error 확인"],
        ["백업이 계속 '오래됨'", "백업 시간대(Backup window) 불일치, 주기 설정", "File/Image Backups 탭의 주기·시간대 점검"],
        ["저장소 용량 부족", "Statistics 의 증가 추세", "보관 개수 축소, 아카이브 정리, 디스크 증설"],
        ["웹 UI 접속 불가", "서비스 중지, 55414 차단", "서버에서 UrBackup Server 서비스 시작, 방화벽 확인"],
        ["관리자 비밀번호 분실", "-", "서버에서 urbackupsrv reset-admin 실행"],
        ["복구 PC 가 서버를 못 찾음", "복구 환경 네트워크, 서버 주소", "서버 IP 직접 입력, 55415/tcp 확인"],
    ], [1.8, 2.3, 2.4])
    d.para("FAQ", True)
    d.bullets([
        "Q. 파일 백업과 이미지 백업 중 무엇을 켜야 하나? → OS 통째 복구가 목적이면 이미지, 문서 보호가 목적이면 파일 백업. 둘 다 켜면 용량 2배 이상 소요.",
        "Q. 백업 중 PC 를 꺼도 되나? → 해당 백업은 불완전 종료됨. 다음 주기에 이어서 재실행.",
        "Q. 보관 개수만 줄이면 용량이 바로 줄어드나? → 다음 정리(Cleanup) 시간 창에 삭제됨.",
        "Q. 다른 PC 의 백업을 열람할 수 있나? → Users 권한에서 클라이언트별 허용 범위를 지정한 사용자만 열람.",
    ])
    d.save(base / "UrBackup_Full_Menu_Manual.docx")


# ================================================================== Bareos
def bareos():
    base = R / "bareos_rear_manual"
    F = base / "full"
    d = Doc("Bareos 운영 매뉴얼 (WebUI 전 메뉴 + ReaR 복구)",
            "Bareos 26.0 (WebUI Vue) · rocky9-bareos-srv 192.168.96.20 · 클라이언트 rocky9-bareos-cli 192.168.96.21 · 2026-12-22 · 실제 랩 캡처")

    # ---------------------------------------------------------- 1부
    d.H("1부. 설치·초기 접속", 1, "p1")
    d.H("1-1. 구성도와 번호별 이동표", 2, "p1_arch")
    d.para("Director 가 작업을 지휘하고, Storage Daemon 이 저장하며, 각 클라이언트의 File Daemon 이 데이터를 보냄. 관리자는 WebUI 로 접속. OS 통째 복구는 ReaR 이 NFS 로 저장.")
    draw_arch(F / "diag_arch.png", {
        1: ("관리자 PC 브라우저", "http://192.168.96.20/bareos/", 40, 60, 380, 110, "#e0f2fe"),
        2: ("WebUI 서버 (httpd)", "bareos-webui-vue\nbareos-webui-proxy 9104", 520, 60, 380, 130, "#dcfce7"),
        3: ("Director (bareos-dir)", "9101 · 카탈로그 DB(PostgreSQL)\n작업·스케줄 지휘", 520, 330, 380, 130, "#fef9c3"),
        4: ("Storage Daemon", "bareos-sd 9103 · 저장소(File)", 1000, 620, 380, 110, "#f3e8ff"),
        5: ("클라이언트 File Daemon", "192.168.96.21 · 9102", 520, 620, 380, 110, "#ffedd5"),
        6: ("ReaR NFS 저장소", "srv:/srv/rear · NFS 2049\n복구 ISO + 시스템 백업", 40, 600, 380, 130, "#fee2e2"),
    }, [(1, 2, "TCP 80"), (2, 3, "TCP 9101"), (3, 5, "TCP 9102"), (3, 4, "TCP 9103"),
        (5, 4, "TCP 9103"), (5, 6, "NFS")])
    d.pic(F / "diag_arch.png", "그림 1. 전체 구성도 (번호는 아래 표와 동일)")
    d.grid(["번호", "구성요소", "역할", "바로가기"], [
        ["①", "관리자 브라우저", "WebUI 접속", "1-5. 접속·로그인"],
        ["②", "WebUI 서버", "화면 제공, Director 중계", "1-3. 서버 설치 순서"],
        ["③", "Director", "작업·스케줄·카탈로그", "3부. 백업 정책"],
        ["④", "Storage Daemon", "백업 데이터 저장", "3-3. Storages"],
        ["⑤", "File Daemon", "클라이언트에서 데이터 전송", "3-2. Clients"],
        ["⑥", "ReaR NFS", "OS 통째 복구 자료", "5-2. ReaR 베어메탈 복구"],
    ], [0.6, 1.8, 2.2, 1.9], {(0, 3): "p1_conn", (1, 3): "p1_srv", (2, 3): "p3", (3, 3): "p3_sd", (4, 3): "p3_cli", (5, 3): "p5_rear"})

    d.H("1-2. 설치 패키지·의존성", 2, "p1_dep")
    d.grid(["대상", "필요 항목", "비고"], [
        ["서버 (Rocky 9)", "epel-release, Bareos 저장소 파일(bareos.repo), bareos, bareos-database-postgresql, postgresql-server", "dnf -y install 로 설치. 카탈로그 DB 초기화 후 bareos-dir/sd/fd 기동"],
        ["WebUI (Vue 방식)", "bareos-webui-vue, bareos-webui-proxy, httpd", "이 랩 방식. 프록시 9104 가 Director 9101 과 통신"],
        ["WebUI (기존 PHP 방식)", "bareos-webui, httpd, php-fpm", "구버전 방식. 신규 구축은 Vue 방식 권장"],
        ["서버 (파일 공유)", "nfs-utils", "ReaR 저장소(/srv/rear) NFS 내보내기"],
        ["Linux 클라이언트", "bareos-filedaemon, rear, xorriso, syslinux, nfs-utils", "rear·xorriso 는 AppStream/EPEL 에서 설치. 저장소 구성에 따라 패키지명 확인"],
        ["Windows 클라이언트", "winbareos 설치 파일(.exe, 64비트)", "대화형 설치에서 Director 이름·비밀번호 입력. .msi 는 사용하지 않음. 서비스 Bareos File Daemon 의 VSS 사용 가능 확인"],
    ], [1.5, 2.7, 2.3])

    d.H("1-3. 서버 설치 순서 (Rocky/Alma 9)", 2, "p1_srv")
    d.code("""# 1) 저장소 준비 후 패키지 설치
sudo dnf -y install epel-release
sudo dnf -y install bareos bareos-database-postgresql postgresql-server
sudo dnf -y install bareos-webui-vue bareos-webui-proxy httpd nfs-utils
# 2) WebUI 로그인용 콘솔 사용자 생성 (비밀번호는 직접 정해 <관리자 비밀번호> 로 입력)
echo 'configure add console name=admin password=<관리자 비밀번호> profile=webui-admin tlsenable=no' | sudo bconsole
# 3) 서비스 기동·방화벽
sudo systemctl enable --now httpd bareos-webui-proxy
sudo firewall-cmd --permanent --add-service=http && sudo firewall-cmd --reload
# 4) 확인: 브라우저에서 http://<서버IP>/bareos/ → 로그인 화면""")
    d.para("주의: 프로필 파일 /etc/bareos/bareos-dir.d/profile/webui-admin.conf 가 없으면 'configure add console' 에서 오류 발생. 비밀번호는 주기적으로 교체.")
    d.H("1-4. 클라이언트 설치", 2, "p1_cli")
    d.bullets([
        "Linux: dnf -y install bareos-filedaemon → 서버에서 bconsole 로 'configure add client' 실행(비밀번호 자동 생성) → systemctl enable --now bareos-fd.",
        "Windows: winbareos .exe 설치 → 설치 중 Director 이름·비밀번호 입력 → 서비스 시작 확인 → 서버에서 클라이언트 등록.",
        "확인: WebUI Clients 화면에 표시되고 'status client=이름' 이 정상 응답.",
        "주의: 호스트명 해석이 안 되면 'Failed to connect' 오류. 양쪽 /etc/hosts 또는 DNS 확인.",
    ])
    d.H("1-5. 접속·로그인", 2, "p1_conn")
    d.bullets([
        "URL: http://192.168.96.20/bareos/ . 하단 노란 배너는 HTTP(비암호) 경고. 운영 전 HTTPS 인증서 적용.",
        "로그인 계정: Director 콘솔(Console) 사용자. 이 랩은 admin / <관리자 비밀번호> (서버 /root/webui_admin.txt 에 600 권한 보관, 문서에는 마스킹).",
        "상단 메뉴: Dashboard · Jobs · Restore · Clients · Schedules · Storages · Director · Analytics. 오른쪽 위에 Director 와 로그인 사용자 표시. ACLs·Settings 는 사용자 메뉴.",
    ])
    d.pic(F / "00_login.png", "그림 2. WebUI 로그인 화면")
    d.H("1-6. 전체 포트·방화벽 표", 2, "p1_port")
    d.grid(["포트", "TCP/UDP", "출발 → 도착", "용도", "방화벽"], [
        ["80 (443)", "TCP", "관리자 PC → WebUI 서버", "WebUI 접속", "서버 인바운드 허용"],
        ["9104", "TCP", "httpd → bareos-webui-proxy (서버 내부)", "프록시 통신", "외부 개방 불필요"],
        ["9101", "TCP", "프록시·bconsole → Director", "관리 콘솔", "서버 내부, 관리 PC 허용 시 제한 대역만"],
        ["9102", "TCP", "Director·Storage → 클라이언트 FD", "백업 지시·데이터 전송", "클라이언트 인바운드 허용"],
        ["9103", "TCP", "Director·클라이언트 FD → Storage Daemon", "백업 데이터 저장", "서버 인바운드 허용"],
        ["5432", "TCP", "Director → PostgreSQL", "카탈로그 DB", "로컬 전용, 외부 차단"],
        ["2049 (+111)", "TCP/UDP", "ReaR 클라이언트 → 서버 NFS", "복구 ISO·백업 저장", "서버 인바운드 허용"],
        ["22", "TCP", "관리 PC → 서버·클라이언트", "SSH 관리", "관리 대역만 허용"],
    ], [0.9, 0.8, 2.0, 1.6, 1.4])

    # ---------------------------------------------------------- 2부
    d.H("2부. 계정·권한", 1, "p2")
    d.para("WebUI 로그인 계정은 Director 의 Console 사용자. 권한은 Profile(ACL)로 결정됨.")
    d.menu(2, "2-1. ACLs (권한 프로필)", F / "09_acls.png", "그림 3. ACLs", [
        "로그인 사용자가 볼 수 있는 Job·Client·FileSet 등 제한 목록.",
        "Console(사용자), Profile, 허용 Job/Client/Catalog/Command ACL 요약.",
        "점검 전용 계정은 Command ACL 을 읽기 전용으로 제한한 프로필 부여.",
        "전체 허용 시 웹에서 삭제·복구까지 가능. 관리자 계정은 최소 인원.",
    ], "p2_acl")
    d.menu(2, "2-2. Settings (WebUI 설정)", F / "10_settings.png", "그림 4. Settings", [
        "화면 동작(언어, 갱신 주기, 표시 개수, 테마)의 사용자별 설정.",
        "언어, 자동 새로고침 주기(Jobs 10초), 목록 행 수, 알림 표시 옵션, 연결 Director 선택.",
        "상황실 모니터는 갱신 주기를 짧게, 일반 사용은 길게 두어 Director 부하 절감.",
        "브라우저·계정별 설정이며 Director 설정 파일과 무관.",
    ], "p2_set")
    d.H("2-3. 콘솔 사용자 추가·비밀번호 교체", 2, "p2_console")
    d.code("""echo 'configure add console name=점검계정 password=<관리자 비밀번호> profile=webui-admin tlsenable=no' | sudo bconsole
echo reload | sudo bconsole""")
    d.para("주의: 비밀번호는 문서·메신저에 평문으로 남기지 않음. 퇴사자 계정은 즉시 삭제 후 reload.")

    # ---------------------------------------------------------- 3부
    d.H("3부. 백업 정책", 1, "p3")
    d.para("정책은 Job(무엇을) · FileSet(어떤 파일) · Schedule(언제) · Pool/Storage(어디에) 조합. 설정 파일은 /etc/bareos/bareos-dir.d/ 아래에 있고 변경 후 reload 필요.")
    d.menu(2, "3-1. Schedules (스케줄)", F / "05_schedules.png", "그림 5. Schedules", [
        "Job 자동 실행 일정 목록.",
        "스케줄 이름, 실행 규칙(예: 매일 21:00 Incremental, 매주 일요일 Full), 활성 여부.",
        "Full 은 주말 심야, Incremental 은 평일 심야로 분리. Jobs → Timeline 으로 겹침 점검.",
        "스케줄 변경 후 Director 'reload' 필요. 파일 위치 /etc/bareos/bareos-dir.d/schedule/.",
    ], "p3_sch")
    d.menu(2, "3-2. Clients (클라이언트)", F / "04_clients.png", "그림 6. Clients", [
        "백업 대상 PC/서버(File Daemon) 등록 상태 확인.",
        "이름, 주소, FD 버전, 마지막 백업, 활성(Enabled) 여부, 연결 상태.",
        "추가는 클라이언트에서 'bconsole → configure add client' 실행(비밀번호 자동 생성). 사용 중지는 Disable.",
        "호스트명 해석 실패 시 'Failed to connect to Storage daemon' 발생. /etc/hosts·DNS 확인.",
    ], "p3_cli")
    d.menu(2, "3-3. Storages (저장소)", F / "06_storages.png", "그림 7. Storages", [
        "백업이 쓰이는 저장 장치(Storage Daemon)와 용량 상태 확인.",
        "Storage 이름, 장치(File), 미디어 유형, 상태, 마운트된 볼륨, 사용 현황.",
        "디스크 여유가 20% 미만이면 증설 또는 보관 기간 단축 검토.",
        "Storage 이름·미디어 유형이 Job 설정과 다르면 'No suitable device' 오류.",
    ], "p3_sd")
    d.H("3-4. 수동 실행 (Jobs → Run)", 2, "p3_run")
    d.pic(F / "16_jobs_tab_run.png", "그림 8. Jobs → Run (수동 실행)")
    d.kv([("용도", "등록된 Job 을 즉시 수동 실행"),
          ("주요 항목", "Job, Client, FileSet, Level(Full/Incremental/Differential), Storage, Pool, Priority, 시작 시각(When)"),
          ("운영 팁", "새 클라이언트 등록 직후 Full 1회 실행해 기준 백업 생성"),
          ("주의", "이전 Full 이 없으면 Incremental 도 Full 로 승격됨. Full 은 부하가 크므로 업무 시간 외 실행")])
    d.para("")
    d.H("3-5. bconsole 명령 모음", 2, "p3_cmd")
    d.code("""echo 'run job=backup-cli level=Full yes' | sudo bconsole
echo 'list jobs' | sudo bconsole ; echo 'list joblog jobid=N' | sudo bconsole
echo 'status client=cli' | sudo bconsole ; echo 'status storage=File' | sudo bconsole
echo reload | sudo bconsole
systemctl status bareos-dir bareos-sd bareos-fd httpd bareos-webui-proxy""")

    # ---------------------------------------------------------- 4부
    d.H("4부. 실시간 백업 조회·모니터링", 1, "p4")
    d.menu(2, "4-1. Dashboard", F / "01_dashboard.png", "그림 9. Dashboard", [
        "최근 24시간 작업 결과 요약. 첫 화면.",
        "Running / Waiting / Successful / Warning / Failed 건수 카드(클릭 시 해당 상태 Jobs 목록), 최근 작업 목록, 구독 안내 배너.",
        "아침에 Failed 0건인지만 확인. 카드 클릭으로 실패 작업 바로 이동.",
        "숫자는 주기 갱신. 방금 끝난 작업은 새로고침(우측 ↻) 후 확인.",
    ], "p4_dash")
    d.menu(2, "4-2. Jobs (작업 조회)", F / "02_jobs.png", "그림 10. Jobs — 작업 목록과 탭(Show·Actions·Run·Rerun·Timeline)", [
        "백업·복구 작업 이력 조회, 실행, 재실행의 핵심 메뉴.",
        "필터(Job Name·Client·Type·Level·Status), 검색, 컬럼(ID·Type B/R·Level F/I/D·Status·시작·소요·파일 수·바이트·속도·오류 수), 행 오른쪽 버튼(재실행·복구·상세).",
        "작업 ID 클릭 시 로그. 실패 시 로그 마지막 줄 오류 우선 확인. 10초 자동 갱신(↻ 10s) 켜짐.",
        "Run 으로 시작한 Full 은 부하가 큼. 업무 시간 외 실행.",
    ], "p4_jobs")
    for t, fn, cap, rows in [
        ("Actions 탭", "16_jobs_tab_actions.png", "그림 11. Jobs → Actions", ["선택 작업의 일괄 처리(취소·삭제 등).", "작업 선택 체크박스 → Cancel / Delete 등 버튼.", "멈춘 작업(Waiting) 정리에 사용.", "삭제는 복구 가능성에 영향. 보관 정책 확인 후 실행."]),
        ("Rerun 탭", "16_jobs_tab_rerun.png", "그림 12. Jobs → Rerun", ["실패·이전 작업을 같은 설정으로 재실행.", "재실행할 작업 선택 후 Rerun 버튼.", "일시 네트워크 오류 실패를 원인 해결 직후 재시도할 때 사용.", "원인이 남아 있으면 같은 오류 재발. 로그 먼저 확인."]),
        ("Timeline 탭", "16_jobs_tab_timeline.png", "그림 13. Jobs → Timeline", ["작업 실행 시간을 시간축으로 확인, 겹침 점검.", "기간 선택, 작업별 막대, 겹치는 작업 표시.", "스케줄 겹침으로 저장소가 병목인지 판단하고 시작 시각 분산.", "선택한 기간의 기록만 표시."]),
    ]:
        d.menu(3, "Jobs → " + t, F / fn, cap, rows)
    d.H("4-3. 상태별 작업 목록", 2, "p4_status")
    d.pic(F / "11_jobs_failed.png", "그림 14. Jobs 필터: status=Failed (Dashboard 의 Failed 카드 클릭 시 동일 화면)")
    d.pic(F / "12_jobs_success.png", "그림 15. Jobs 필터: status=Successful")
    d.menu(2, "4-4. Director", F / "07_director.png", "그림 16. Director — 서버 상태와 메시지", [
        "Director 자체의 상태·버전·구성·메시지 확인.",
        "이름·버전·시작 시각, 실행 중 작업, 스케줄러 목록, 최근 Director 메시지, 연결 중인 콘솔.",
        "원인 불명 오류는 최근 메시지부터 확인. 서비스 재시작 후 정상 기동 확인에도 사용.",
        "구성 변경 후 reload 하지 않으면 미반영. 재시작은 실행 중 작업을 중단시킴.",
    ], "p4_dir")
    d.menu(2, "4-5. Analytics", F / "08_analytics.png", "그림 17. Analytics — 백업 통계", [
        "백업 용량·성공률·소요 시간 추세 차트.",
        "기간별 백업 바이트, 작업 수, 성공/실패 비율, 클라이언트별 사용량.",
        "증가 추세로 증설 시기 예측. 실패율 증가 시 네트워크·클라이언트 점검.",
        "백업 기록이 적은 초기에는 그래프가 비어 있음.",
    ], "p4_ana")
    d.H("4-6. 일일 점검 체크리스트", 2, "p4_check")
    d.bullets(["Dashboard: Failed 0건 확인", "Jobs: Timeline 으로 겹침·지연 확인", "Storages: 디스크 여유 20% 이상 확인",
               "Director: 최근 메시지에 오류 없는지 확인", "systemctl status bareos-dir bareos-sd bareos-fd httpd bareos-webui-proxy"], "List Number")

    # ---------------------------------------------------------- 5부
    d.H("5부. 복구 (파일 + OS/ReaR)", 1, "p5")
    d.menu(2, "5-1. 파일 복구 (Restore 메뉴)", F / "03_restore.png", "그림 18. Restore — 파일 복구 마법사", [
        "백업 파일을 골라 원하는 클라이언트·경로로 복구.",
        "Client, Backup Job, 복구 시점(Merge all/특정 JobId), 파일 트리 선택, Restore Client, Where(복구 경로), Replace(덮어쓰기 정책), 실행.",
        "원본 보호를 위해 Where 를 /tmp/bareos-restore 같은 별도 경로로 지정, 확인 후 이동. 이 랩에서는 삭제 후 복구해 SHA256 일치 확인.",
        "Where=/ 는 원위치 덮어쓰기. Replace 정책 확인 필수. 복구도 Job(RestoreFiles)으로 기록됨.",
    ], "p5_file")
    d.H("5-2. ReaR 베어메탈 복구", 2, "p5_rear")
    d.para("Bareos 는 파일 단위 백업, ReaR 은 OS 통째 복구 ISO 생성. 이 랩(rocky9-bareos-cli 192.168.96.21)에서 복구까지 완주함. 전체 화면은 Bareos_ReaR_DR_Manual.docx 참조.")
    d.para("가. 복구 ISO 만들기 (정상 상태일 때)", True)
    d.code("""# /etc/rear/local.conf
OUTPUT=ISO
BACKUP=NETFS
BACKUP_URL=nfs://rocky9-bareos-srv/srv/rear
BOOTLOADER=GRUB2
# 생성
sudo rear -v mkbackup      # ISO + 백업 (mkrescue 는 ISO 만)""")
    d.para("나. 장애 시 복구 순서", True)
    d.bullets(["빈 디스크 VM 을 ReaR ISO 로 부팅 → GRUB 메뉴에서 'Recover' 선택",
               "콘솔 로그인: root (암호 없음) → rear -v recover 실행",
               "디스크 레이아웃 자동 재생성 → NFS 에서 백업 복원 → 부트로더 재설치",
               "'Finished recovering your system' 확인 후 ISO 분리, 재부팅, 서비스 정상 여부 점검"], "List Number")
    for fn, cap in [("r4_01_grub.png", "그림 19. 복구 ISO 부팅 (GRUB)"), ("r4_04_shell.png", "그림 20. 복구 콘솔"),
                    ("r4_08_restoring.png", "그림 21. 시스템 복원 진행"), ("r4_09_progress.png", "그림 22. 복원 진행률")]:
        if (base / fn).exists():
            d.pic(base / fn, cap)
    d.para("주의: 복구 시 대상 디스크는 전부 지워짐. 대상 디스크 용량은 원본 이상이어야 함. 분기마다 복구 리허설 실시.")

    # ---------------------------------------------------------- 6부
    d.H("6부. 트러블슈팅·FAQ", 1, "p6")
    d.grid(["증상", "원인 확인", "조치"], [
        ["Failed to connect to Storage daemon", "호스트명 해석, 9103 방화벽", "/etc/hosts 또는 DNS 수정, firewall-cmd 로 9103 허용"],
        ["No suitable device found", "Job 의 Storage·미디어 유형 불일치", "Storage 설정과 Job 설정의 이름·Media Type 일치시킴 후 reload"],
        ["클라이언트 상태 확인 실패", "bareos-fd 서비스, 9102, 비밀번호 불일치", "systemctl status bareos-fd, 포트 허용, 'configure add client' 로 재등록"],
        ["WebUI 로그인 실패", "콘솔 계정·프로필, bareos-webui-proxy", "'configure add console' 재실행, 프록시 서비스 재시작"],
        ["WebUI 화면이 열리지 않음", "httpd 서비스, 80 방화벽", "systemctl restart httpd, firewall-cmd --add-service=http"],
        ["작업이 Waiting 에서 멈춤", "저장소 볼륨 없음·사용 중", "Storages 상태 확인, 필요 시 Jobs → Actions 에서 취소"],
        ["Incremental 이 Full 로 실행", "이전 Full 없음, FileSet 변경", "정상 동작. Full 1회 완료 후 Incremental 정상화"],
        ["rear recover 실패", "대상 디스크 용량 부족, NFS 접속 불가", "디스크를 원본 이상으로 교체, 서버 NFS(2049) 확인 후 재실행"],
    ], [1.9, 2.1, 2.5])
    d.para("FAQ", True)
    d.bullets([
        "Q. 설정을 바꿨는데 반영이 안 됨 → Director 'reload' 필요. 재시작은 실행 중 작업을 끊으므로 reload 사용.",
        "Q. 파일 복구와 ReaR 복구 구분 → 일부 파일은 Restore 메뉴, 디스크·OS 전체는 ReaR.",
        "Q. 백업이 계속 쌓여 디스크가 찬다 → Pool 의 보관 기간(Volume Retention)을 줄이거나 저장 디스크 증설.",
        "Q. 복구를 원본에 바로 덮어써도 되나 → 별도 경로에 먼저 복구해 확인 후 이동하는 방식이 안전.",
    ])
    d.save(base / "Bareos_ReaR_Full_Menu_Manual.docx")


if __name__ == "__main__":
    urbackup()
    bareos()
