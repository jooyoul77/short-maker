"""UrBackup·Bareos 전 메뉴 Word 매뉴얼 생성(python-docx). 비밀번호는 <관리자 비밀번호> 로 마스킹.
사용: studio/.venv/Scripts/python.exe scripts/full_menu_manual.py"""
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from PIL import Image
R = Path(__file__).resolve().parent.parent / "docs/reports"
MAXW, MAXH = 6.3, 7.6

def new_doc(title, sub):
    d = Document(); st = d.styles["Normal"]; st.font.name = "Malgun Gothic"; st.font.size = Pt(10)
    st.element.rPr.rFonts.set("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia", "Malgun Gothic")
    h = d.add_heading(title, 0); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = d.add_paragraph(sub); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return d

def pic(d, path, cap):
    im = Image.open(path); w, h = im.size; s = min(MAXW / (w / 100), MAXH / (h / 100), 99)
    wi = min(MAXW, MAXH * w / h)
    d.add_picture(str(path), width=Inches(wi)); d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    c = d.add_paragraph(cap); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
    c.runs[0].font.size = Pt(8.5); c.runs[0].font.color.rgb = RGBColor(0x55, 0x55, 0x55)

def table(d, rows):
    t = d.add_table(rows=0, cols=2); t.style = "Light Grid Accent 1"
    for k, v in rows:
        c = t.add_row().cells; c[0].text = k; c[1].text = v; c[0].width = Inches(1.2); c[1].width = Inches(5.3)
        c[0].paragraphs[0].runs[0].bold = True

def menu(d, level, title, shot, cap, rows):
    d.add_heading(title, level)
    if shot and Path(shot).exists(): pic(d, shot, cap)
    table(d, [("용도", rows[0]), ("주요 항목", rows[1]), ("운영 팁", rows[2]), ("주의점", rows[3])])
    d.add_paragraph()

def bullets(d, items, style="List Bullet"):
    for i in items: d.add_paragraph(i, style=style)

def code(d, text):
    p = d.add_paragraph(); r = p.add_run(text); r.font.name = "Consolas"; r.font.size = Pt(8.5)

# ------------------------------------------------------------------ UrBackup
def urbackup():
    F = R / "urbackup_manual/full"
    d = new_doc("UrBackup 웹 전 메뉴 매뉴얼", "UrBackup Server 2.5.39 · 접속 http://192.168.96.129:55414 · 2026-12-22 · 화면은 실제 운영 랩에서 캡처")
    d.add_heading("1. 접속과 기본 구조", 1)
    bullets(d, [
        "접속 주소: http://<서버 IP>:55414 (이 랩은 192.168.96.129). 같은 망의 브라우저면 어디서든 열립니다. 포트 55414=웹, 55413=FastCGI, 55415=클라이언트 통신.",
        "로그인: 관리자 계정을 만들기 전에는 로그인 없이 바로 열립니다(익명 접근). 운영에서는 Settings → Users 에서 관리자 계정을 만들고 반드시 비밀번호를 설정하세요. 로그인 정보: 계정 admin / 비밀번호 <관리자 비밀번호>.",
        "상단 메뉴 6개: Status · Activities · Backups · Logs · Statistics · Settings. 하단 왼쪽은 언어 선택, 오른쪽은 버전·About 입니다.",
        "구조: 서버가 백업을 저장하고, 각 PC(Client)에 설치된 에이전트가 서버와 통신합니다. 백업 종류는 파일 백업(Full/증분)과 이미지 백업(디스크 통째)입니다.",
    ])
    d.add_page_break()
    d.add_heading("2. 상단 메뉴별 설명", 1)
    menu(d, 2, "2-1. Status (상태)", F/"01_status.png", "그림 1. Status — 클라이언트 목록과 상태", [
        "서버가 알고 있는 모든 클라이언트의 현재 상태를 한눈에 보는 첫 화면입니다.",
        "Computer name, Status(Online/Offline), Last file backup, Last image backup, File/Image Backup Status(OK/없음/오래됨), 진행 중 작업 · 상단의 경고(DOS 이름, 사용자 미설정 등) · 하단 버튼 Add new client / Remove selected / Show all clients.",
        "백업이 오래된 PC는 색으로 표시됩니다. 매일 아침 이 화면에서 'OK' 가 아닌 행만 확인하면 점검이 끝납니다. 컬럼 표시/CSV/인쇄 버튼으로 보고서도 뽑을 수 있습니다.",
        "'Offline' 은 에이전트와 통신이 안 된다는 뜻입니다(전원·방화벽·에이전트 서비스 확인). 경고 배너의 'Stop showing' 은 해당 경고를 영구히 숨기니 원인을 해결한 뒤에만 누르세요.",
    ])
    menu(d, 2, "2-2. Activities (작업 현황)", F/"02_activities.png", "그림 2. Activities — 진행 중 작업과 최근 완료 작업", [
        "지금 돌고 있는 백업/복구와 최근에 끝난 작업을 보여줍니다.",
        "위쪽: 진행 중 작업(클라이언트, 종류, 진행률, 속도, 남은 시간, 중지 버튼). 아래쪽: 최근 완료 작업(시간, 소요, 크기, 결과).",
        "수동 백업을 시작한 뒤 여기서 진행률을 지켜봅니다. 느리면 속도 항목으로 네트워크/디스크 병목을 가늠합니다.",
        "진행 중 작업의 '중지' 는 해당 백업이 불완전하게 끝나므로, 꼭 필요할 때만 쓰세요.",
    ])
    menu(d, 2, "2-3. Backups (백업 목록·파일 복구)", F/"03_backups.png", "그림 3. Backups — 클라이언트별 마지막 백업", [
        "클라이언트를 고르면 그 PC의 모든 파일 백업/이미지 백업 이력을 보고, 파일을 골라 내려받거나 복구하는 메뉴입니다.",
        "Computer name, Last file backup → 클릭 시 백업 시점 목록(Full/Incremental, 크기, 보관 여부) → 시점 클릭 시 폴더 트리 탐색, 파일 다운로드, 폴더 ZIP 다운로드, Restore(원 위치 복구) 버튼. 이미지 백업은 볼륨 단위 목록과 Mount/Download(VHD) 제공.",
        "실수로 지운 파일 1~2개는 여기서 해당 날짜의 Full/Incremental 을 열어 바로 내려받는 것이 가장 빠릅니다. 시점별로 '보관(Keep)' 표시를 하면 자동 삭제에서 제외됩니다.",
        "원 위치 복구는 같은 이름의 현재 파일을 덮어쓸 수 있습니다. 먼저 다른 경로로 내려받아 비교하세요. OS 통째 복구는 이미지 백업 + 복구 USB/ISO 가 필요합니다(별도 DR 매뉴얼 참고).",
    ])
    menu(d, 2, "2-4. Logs (로그)", F/"04_logs.png", "그림 4. Logs — 서버·클라이언트 로그", [
        "백업 성공/실패 사유와 서버 내부 메시지를 확인하는 메뉴입니다.",
        "Time, Client, Message, 로그 레벨 선택(Info/Warning/Error), 클라이언트 필터, 로그 보고서(Reporting) 메일 설정 링크.",
        "실패한 백업은 Activities 에서 로그 링크로 바로 들어가거나 여기서 Error 만 필터링해 원인을 찾습니다. 오류 로그를 메일로 받으려면 Settings → Mail 을 먼저 설정하세요.",
        "로그 기록은 일정 기간 후 자동 정리됩니다. 장애 증거가 필요하면 CSV/Copy 로 따로 보관하세요.",
    ])
    menu(d, 2, "2-5. Statistics (통계)", F/"05_statistics.png", "그림 5. Statistics — 사용량 통계", [
        "저장소가 얼마나 쓰이는지 클라이언트별로 보여줍니다.",
        "Clients, Files, File backup size, Image backup size, Used 합계, 기간별 일별 사용량 그래프(Statistics 탭), 사용량 증가 추세.",
        "디스크가 얼마나 빨리 차는지 추정해 보관 개수·보관 기간을 조정하는 근거로 씁니다. 매월 말 캡처해 두면 증설 시점을 예측할 수 있습니다.",
        "통계는 정해진 주기(보통 하루 1회)로 갱신되므로 방금 한 백업이 바로 반영되지 않을 수 있습니다.",
    ])
    d.add_page_break()
    d.add_heading("3. Settings (설정) 전 탭", 1)
    d.add_paragraph("Settings 는 왼쪽(또는 상단) 보조 메뉴 General · Mail · LDAP/AD · Users · Client settings 로 나뉩니다. 이 랩에서는 값을 바꾸지 않고 화면만 캡처했습니다.")
    menu(d, 2, "3-1. General — Server (서버 일반)", F/"06_settings_general_server.png", "그림 6. Settings → General → Server", [
        "서버 전체에 적용되는 기본 동작을 정합니다.",
        "Backup storage path(백업 저장 경로), 서버 이름, 최대 동시 백업 수, 이미지 백업 임시 폴더, Cleanup 시간 창, 전역 소프트 쿼터(global_soft_fs_quota), 인터넷 클라이언트 허용, 서버 URL 등.",
        "저장 경로는 가장 큰 디스크로 지정하세요(이 랩은 C:\\urbackup_store). 경로 변경은 첫 백업 이전에 끝내는 것이 안전합니다. Cleanup 시간 창을 심야로 두면 낮 성능에 영향이 없습니다.",
        "저장 경로를 이미 백업이 있는 상태에서 바꾸면 기존 백업이 새 경로로 따라가지 않습니다. 사용자 계정(Users)이 없으면 누구나 설정을 바꿀 수 있습니다.",
    ])
    menu(d, 2, "3-2. General — Mail (메일 알림)", F/"07_settings_mail.png", "그림 7. Settings → Mail", [
        "백업 실패/경고를 메일로 받기 위한 SMTP 설정입니다.",
        "SMTP 서버·포트·SSL, 계정/비밀번호(<SMTP 비밀번호>), 보내는 사람, 테스트 메일 주소, Send test mail 버튼.",
        "설정 후 반드시 테스트 메일을 보내 수신을 확인하세요. 로그 보고(Logs 메뉴) 수신자도 같이 정합니다.",
        "SMTP 비밀번호는 서버에 저장됩니다. 전용 계정(앱 비밀번호)을 쓰세요.",
    ])
    menu(d, 2, "3-3. General — LDAP/AD", F/"08_settings_ldap.png", "그림 8. Settings → LDAP/AD", [
        "회사 Active Directory/LDAP 계정으로 웹 UI 에 로그인하도록 연동합니다.",
        "Enable, 서버 주소, 포트, 로그인 이름 패턴, 그룹 매핑, 연결 테스트.",
        "소규모 환경은 사용하지 않아도 됩니다. 도입 시 '관리자 그룹' 매핑으로 일반 사용자와 관리자를 분리합니다.",
        "연동 설정이 틀리면 로그인이 막힐 수 있으니 반드시 로컬 관리자 계정을 하나 남겨두세요.",
    ])
    menu(d, 2, "3-4. General — Users (웹 사용자)", F/"09_settings_users.png", "그림 9. Settings → Users", [
        "웹 UI 에 로그인할 수 있는 사용자와 권한을 관리합니다.",
        "Create user(이름·비밀번호·권한: 전체 관리자 또는 특정 메뉴·특정 클라이언트만), 사용자 목록, 삭제, 비밀번호 변경.",
        "처음 설치하면 사용자가 없어 '사용자 미설정' 경고가 뜹니다. 가장 먼저 관리자(admin) 한 명을 만드세요. 읽기 전용 점검용 계정은 Status/Logs 권한만 부여합니다.",
        "관리자 비밀번호 분실 시 서버에서 urbackupsrv reset-admin 같은 명령으로 재설정해야 합니다. 비밀번호는 문서·메신저에 평문으로 남기지 마세요.",
    ])
    d.add_heading("3-5. Client settings (클라이언트별 설정)", 2)
    d.add_paragraph("Client settings 에서는 'Add new group' 으로 그룹을 만들거나 클라이언트를 골라 그 PC만의 설정을 바꿉니다. 아래 10개 탭이 있으며, 서버 기본값을 그대로 쓰거나 PC별로 덮어쓸 수 있습니다.")
    tabs = [
        ("file_backups", "10_client_01_file_backups.png", "File Backups", "파일 백업의 주기·보관·대상 폴더를 정합니다.", "전체(Full)·증분(Incremental) 주기와 보관 개수, 백업 시간대(Backup window), 포함/제외 폴더(Default directories to backup, Excluded files), 최적화 옵션.", "서버 기본은 Full 7일·증분 1시간입니다. 대상 폴더는 최소한으로 지정해 용량을 아끼세요.", "보관 개수를 줄이면 오래된 백업이 다음 정리 때 삭제됩니다."),
        ("image_backups", "10_client_02_image_backups.png", "Image Backups", "디스크 통째(이미지) 백업의 주기·보관·대상 볼륨을 정합니다.", "이미지 Full/증분 주기와 보관 개수, 백업할 볼륨(Volumes to backup: ALL 또는 C: 등), 이미지 형식(VHDX), 백업 창.", "OS 통째 복구가 목적이면 이미지 백업만 켜고 파일 백업은 끄는 구성이 용량 대비 효율적입니다(이 랩 구성).", "이미지 Full 은 디스크 크기만큼 시간·용량이 듭니다. 낮에 돌면 PC 가 느려질 수 있습니다."),
        ("permissions", "10_client_03_permissions.png", "Permissions", "클라이언트 PC 사용자가 직접 할 수 있는 일을 제한합니다.", "클라이언트가 백업 시작·설정 변경·복구·백업 삭제를 할 수 있는지, 트레이 아이콘 표시 여부.", "일반 직원 PC는 '백업 시작'만 허용하고 설정 변경은 막는 것이 일반적입니다.", "너무 느슨하면 사용자가 백업 대상을 끄는 사고가 납니다."),
        ("client", "10_client_04_client.png", "Client", "클라이언트 측 부가 동작과 이름·그룹을 지정합니다.", "클라이언트 이름 표시, 백업 전/후 스크립트 실행, 인터넷 연결 모드 표시, 클라이언트 제거 옵션 등.", "DB 덤프 같은 사전 작업을 백업 직전에 돌릴 때 사용합니다.", "스크립트가 실패하면 백업이 건너뛰어질 수 있습니다."),
        ("archive", "10_client_05_archive.png", "Archive", "특정 백업을 장기 보관(아카이브)하는 규칙을 둡니다.", "아카이브 주기(예: 매월), 보관 기간, 대상 백업 종류.", "월 1회 Full 을 1년 보관 같은 규정 보존용으로 씁니다.", "아카이브는 자동 삭제에서 제외되어 용량을 계속 차지합니다."),
        ("alerts", "10_client_06_alerts.png", "Alerts", "백업이 오래되었을 때 경고를 띄우는 기준을 정합니다.", "'Status 에서 경고/오류로 표시할 최대 경과 시간'(파일·이미지 별), 알림 메일 대상.", "Status 화면이 주황·빨강으로 바뀌는 시점을 정합니다. 노트북은 길게, 서버는 짧게 설정하세요.", "기준이 너무 짧으면 상시 경고가 떠서 무뎌집니다."),
        ("advanced", "10_client_09_advanced.png", "Advanced", "전송·성능·보안 세부 옵션입니다.", "전송 모드(raw/hashed), 암호화/압축, 속도 제한(Internet speed), 임시 파일 위치, 디버그 옵션.", "WAN/인터넷 클라이언트는 전송 모드와 속도 제한을 조절해 회선을 보호합니다.", "기본값이 대부분 최적입니다. 이유 없이 바꾸지 마세요."),
    ]
    for key, fn, title, u, items, tip, warn in tabs:
        menu(d, 3, f"Client settings → {title}", F/fn, f"그림. Client settings → {title}", [u, items, tip, warn])
    d.add_paragraph("참고: 'Server', 'Local/passive clients', 'Internet/Active clients' 탭은 서버 버전·설정에 따라 표시되며, 이 랩 캡처에서는 접속 방식(로컬 LAN/인터넷)·서버 기본값·허용 클라이언트 설정을 담고 있습니다. 로컬 LAN 클라이언트는 자동 탐색(UDP 브로드캐스트)으로 붙고, 인터넷 클라이언트는 서버 주소·인증 키가 필요합니다.")
    d.add_heading("3-6. Add new client / About", 2)
    pic(d, F/"11_add_new_client.png", "그림. Status → Add new client (새 클라이언트 등록)")
    table(d, [("용도", "백업할 PC를 서버에 등록하고 에이전트 설치 파일을 받는 창입니다."),
              ("주요 항목", "Add new client → 이름 입력 → LAN 클라이언트(자동 탐색) 또는 인터넷 클라이언트(서버 주소·인증 키 발급) → Download client(Windows/Linux/Mac 설치 파일)."),
              ("운영 팁", "LAN 이면 에이전트만 설치하면 서버가 자동으로 찾습니다. 인터넷 PC는 발급된 설치본을 사용하세요."),
              ("주의점", "클라이언트 이름은 중복되면 안 됩니다. 인터넷 클라이언트의 인증 키는 비밀로 다루세요.")])
    pic(d, F/"12_about.png", "그림. About — 버전·라이선스 정보")
    d.add_page_break()
    d.add_heading("4. 일상 점검 체크리스트", 1)
    bullets(d, ["Status: 모든 클라이언트 Online · 백업 OK 인지 확인", "Activities: 멈춘 작업이 없는지 확인", "Logs: Error 필터로 지난 24시간 오류 확인", "Statistics: 월 1회 사용량 추세 확인 후 보관 개수 조정", "Settings → Users: 계정·비밀번호 정책 점검(<관리자 비밀번호> 는 별도 안전 보관)"], "List Number")
    d.add_heading("5. 관련 문서", 1)
    d.add_paragraph("OS 이미지 복구(DR) 절차는 UrBackup_DR_Manual.docx 를 참고하세요. 이 문서는 웹 UI 전 메뉴 설명용입니다.")
    out = R / "urbackup_manual/UrBackup_Full_Menu_Manual.docx"; d.save(out); print(out)

# ------------------------------------------------------------------ Bareos
def bareos():
    F = R / "bareos_rear_manual/full"
    d = new_doc("Bareos WebUI 접속·전 메뉴 매뉴얼 + ReaR 복구 요약", "Bareos 26.0 (WebUI Vue) · rocky9-bareos-srv 192.168.96.20 · 2026-12-22 · 실제 랩 캡처")
    d.add_heading("1. 접속·설치·계정", 1)
    bullets(d, [
        "접속 URL: http://192.168.96.20/bareos/ (Apache httpd 가 WebUI 를 서비스하고, 내부에서 bareos-webui-proxy(9104)가 Director 9101 과 통신). 하단 노란 배너는 HTTP(비암호) 경고이며, 운영에서는 HTTPS 인증서를 붙이세요.",
        "이 랩의 구성: 패키지 bareos-webui-vue + bareos-webui-proxy, 서비스 httpd · bareos-webui-proxy 모두 enable, 방화벽에 80/tcp 허용.",
        "로그인 계정: Director 의 콘솔(Console) 사용자. 이 랩은 admin / <관리자 비밀번호> (서버 /root/webui_admin.txt 에 600 권한으로 저장, 문서에는 마스킹).",
    ])
    d.add_heading("1-1. 설치되어 있지 않을 때 (Rocky/Alma 9)", 2)
    code(d, """# 1) Bareos 저장소 등록 후 패키지 설치
sudo dnf -y install bareos-webui-vue bareos-webui-proxy
# 2) WebUI 로그인용 콘솔 사용자 생성 (비밀번호는 직접 정해 <관리자 비밀번호> 로 입력)
echo 'configure add console name=admin password=<관리자 비밀번호> profile=webui-admin tlsenable=no' | sudo bconsole
# 3) 서비스 기동·방화벽
sudo systemctl enable --now httpd bareos-webui-proxy
sudo firewall-cmd --permanent --add-service=http && sudo firewall-cmd --reload
# 4) 확인: 브라우저에서 http://<서버IP>/bareos/ → 로그인 화면""")
    d.add_paragraph("프로필(profile)은 /etc/bareos/bareos-dir.d/profile/webui-admin.conf 가 있어야 하며, 없으면 'configure add console' 에서 오류가 납니다. 비밀번호는 주기적으로 교체하세요.")
    pic(d, F/"00_login.png", "그림 1. WebUI 로그인 화면")
    d.add_page_break()
    d.add_heading("2. 상단 메뉴별 설명", 1)
    d.add_paragraph("상단 메뉴: Dashboard · Jobs · Restore · Clients · Schedules · Storages · Director · Analytics. 오른쪽 위에 현재 Director 와 로그인 사용자(admin @ bareos-dir)가 표시되고, 하단 상태줄에 연결 상태·WebUI 버전이 표시됩니다. ACLs · Settings 는 사용자 메뉴에서 진입합니다.")
    menu(d, 2, "2-1. Dashboard", F/"01_dashboard.png", "그림 2. Dashboard", [
        "최근 24시간 작업 결과를 숫자로 요약하는 첫 화면입니다.",
        "RUNNING / WAITING / SUCCESSFUL / WARNING / FAILED 건수 카드(클릭 시 해당 상태 Jobs 목록), 최근 작업 목록(ID·작업명·클라이언트), 구독 안내 배너.",
        "아침에 가장 먼저 열어 FAILED 가 0인지만 보면 됩니다. 카드를 눌러 바로 실패 작업으로 이동할 수 있습니다.",
        "숫자는 일정 주기로 갱신됩니다. 방금 끝난 작업은 새로고침(우측 ↻)을 눌러 확인하세요.",
    ])
    menu(d, 2, "2-2. Jobs (작업)", F/"02_jobs.png", "그림 3. Jobs — 작업 목록과 탭(Show·Actions·Run·Rerun·Timeline)", [
        "백업·복구 작업의 이력 조회, 실행, 재실행을 하는 핵심 메뉴입니다.",
        "필터(Job Name·Client·Type·Level·Status), 검색, 목록 컬럼(ID·Type B/R·Level F/I/D·Status·시작·소요·파일 수·바이트·속도·오류 수), 행 오른쪽 버튼(재실행·복구·상세). 상단 탭 Show/Actions/Run/Rerun/Timeline.",
        "작업 ID 를 누르면 로그가 열립니다. 실패 시 로그 마지막 줄의 오류를 먼저 보세요. 10초 자동 갱신(↻ 10s)이 켜져 있습니다.",
        "Run 으로 실행하는 Full 백업은 부하가 큽니다. 업무 시간 밖에 실행하세요.",
    ])
    for t, fn, desc, rows in [
        ("Actions 탭", "16_jobs_tab_actions.png", "그림 3-1. Jobs → Actions", ["선택한 작업에 대한 일괄 작업(취소·삭제 등)을 수행합니다.", "작업 선택 체크박스 → Cancel / Delete 등 동작 버튼.", "멈춘 작업(WAITING)을 정리할 때 씁니다.", "삭제는 카탈로그 기록만 지우는 것이 아니라 복구 가능성에 영향을 줄 수 있으니 보관 정책을 확인한 뒤 실행하세요."]),
        ("Run 탭", "16_jobs_tab_run.png", "그림 3-2. Jobs → Run (수동 실행)", ["등록된 Job 을 지금 수동으로 실행합니다.", "Job 선택, Client, FileSet, Level(Full/Incremental/Differential), Storage, Pool, Priority, 시작 시각(When).", "새 클라이언트를 등록한 직후 Full 을 한 번 실행해 기준 백업을 만드세요.", "Level 을 Incremental 로 고르더라도 이전 Full 이 없으면 자동으로 Full 로 올라갑니다."]),
        ("Rerun 탭", "16_jobs_tab_rerun.png", "그림 3-3. Jobs → Rerun", ["실패/이전 작업과 같은 설정으로 다시 실행합니다.", "재실행할 작업 선택 후 Rerun 버튼.", "일시 네트워크 오류로 실패한 백업을 원인 해결 직후 재시도할 때 편합니다.", "같은 원인이 남아 있으면 같은 오류로 또 실패합니다. 로그부터 확인하세요."]),
        ("Timeline 탭", "16_jobs_tab_timeline.png", "그림 3-4. Jobs → Timeline", ["작업 실행 시간을 시간축 그래프로 겹침 여부까지 한눈에 봅니다.", "기간 선택, 작업별 막대, 겹치는 작업 표시.", "스케줄이 겹쳐 저장소가 병목인지 판단하고 시작 시각을 분산합니다.", "그래프는 선택한 기간 내 기록만 보여줍니다."]),
    ]:
        menu(d, 3, "Jobs → " + t, F/fn, desc, rows)
    menu(d, 2, "2-3. Restore (복구)", F/"03_restore.png", "그림 4. Restore — 파일 복구 마법사", [
        "백업된 파일을 골라 원하는 클라이언트·경로로 복구합니다.",
        "Client, Backup Job, 복구 시점(Merge all/특정 JobId), 파일 트리 선택, Restore Client, Where(복구 경로), Replace(덮어쓰기 정책), 실행.",
        "원본을 보호하려면 Where 를 /tmp/bareos-restore 처럼 다른 경로로 지정해 확인 후 이동하세요. 이 랩에서는 삭제 후 복구하고 SHA256 이 일치함을 검증했습니다.",
        "Where=/ 로 원위치 복구하면 파일이 덮어쓰기 됩니다. Replace 정책을 반드시 확인하세요. 복구도 하나의 Job(RestoreFiles)으로 기록됩니다.",
    ])
    menu(d, 2, "2-4. Clients (클라이언트)", F/"04_clients.png", "그림 5. Clients", [
        "백업 대상 PC/서버(File Daemon) 등록 상태를 봅니다.",
        "이름, 주소, FD 버전, 마지막 백업, 활성(Enabled) 여부, 연결 상태 확인.",
        "새 클라이언트 추가는 클라이언트에서 'bconsole → configure add client' 로 하는 것이 가장 안전합니다(비밀번호 자동 생성). 사용 중지는 Disable 로 처리하세요.",
        "호스트명 해석이 안 되면 'Failed to connect to Storage daemon' 오류가 납니다. 양쪽 /etc/hosts 또는 DNS 를 확인하세요.",
    ])
    menu(d, 2, "2-5. Schedules (스케줄)", F/"05_schedules.png", "그림 6. Schedules", [
        "Job 이 언제 자동 실행되는지 정의한 일정 목록입니다.",
        "스케줄 이름, 실행 규칙(예: 매일 21:00 Incremental, 매주 일요일 Full), 활성 여부.",
        "Full 은 주말 심야, Incremental 은 평일 심야처럼 나누고 Timeline 으로 겹침을 점검하세요.",
        "스케줄을 바꾸면 Director 에 'reload' 가 필요합니다. 설정 파일은 /etc/bareos/bareos-dir.d/schedule/ 입니다.",
    ])
    menu(d, 2, "2-6. Storages (저장소)", F/"06_storages.png", "그림 7. Storages", [
        "백업이 실제로 쓰이는 저장 장치(Storage Daemon)와 용량 상태를 봅니다.",
        "Storage 이름, 장치(File), 미디어 유형, 상태, 마운트된 볼륨, 사용 현황.",
        "저장 디스크 여유가 20% 아래로 내려가면 증설 또는 보관 기간 단축을 검토하세요.",
        "Storage 이름·미디어 유형이 Job 설정과 다르면 'No suitable device' 오류가 납니다.",
    ])
    menu(d, 2, "2-7. Director", F/"07_director.png", "그림 8. Director — 서버 상태와 메시지", [
        "Director(관리 서버) 자체의 상태, 버전, 구성, 메시지를 확인합니다.",
        "Director 이름·버전·시작 시각, 실행 중 작업, 스케줄러 목록, 최근 Director 메시지, 연결 중인 콘솔.",
        "원인 불명의 오류는 여기서 최근 메시지를 먼저 보세요. 서비스 재시작 후 정상 기동 여부도 이 화면에서 확인됩니다.",
        "구성 변경 후 'reload' 하지 않으면 반영되지 않습니다. 재시작은 실행 중 작업을 중단시킬 수 있습니다.",
    ])
    menu(d, 2, "2-8. Analytics", F/"08_analytics.png", "그림 9. Analytics — 백업 통계", [
        "백업 용량·성공률·소요 시간 추세를 차트로 봅니다.",
        "기간별 백업 바이트, 작업 수, 성공/실패 비율, 클라이언트별 사용량.",
        "증가 추세로 저장소 증설 시기를 예측하고, 실패율이 늘면 네트워크·클라이언트 상태를 점검합니다.",
        "백업 기록이 적은 초기에는 그래프가 비어 있을 수 있습니다.",
    ])
    d.add_heading("3. 관리 메뉴 (ACLs · Settings)", 1)
    menu(d, 2, "3-1. ACLs (권한 프로필)", F/"09_acls.png", "그림 10. ACLs", [
        "로그인 사용자(콘솔)가 볼 수 있는 Job·Client·FileSet 등을 제한하는 권한 목록입니다.",
        "Console(사용자), Profile, 허용 Job/Client/Catalog/Command ACL 요약.",
        "점검 전용 계정은 Command ACL 을 읽기 전용으로 제한한 프로필을 만들어 부여하세요.",
        "권한을 지나치게 열면(전체 허용) 웹에서 삭제·복구가 가능합니다. 관리자 계정은 최소 인원만 두세요.",
    ])
    menu(d, 2, "3-2. Settings (WebUI 설정)", F/"10_settings.png", "그림 11. Settings", [
        "WebUI 화면 동작(언어, 갱신 주기, 표시 개수, 테마)을 사용자별로 정합니다.",
        "언어, 자동 새로고침 주기(Jobs 10초), 목록 페이지당 행 수, 알림 표시 옵션, 연결 Director 선택.",
        "상황실 모니터링용 화면은 갱신 주기를 짧게, 일반 사용은 길게 두면 Director 부하가 줄어듭니다.",
        "이 설정은 브라우저/계정별이며 Director 설정 파일과는 무관합니다.",
    ])
    d.add_heading("3-3. 상태별 작업 목록", 2)
    pic(d, F/"11_jobs_failed.png", "그림 12. Jobs 필터: status=Failed (Dashboard 의 FAILED 카드 클릭 시 동일 화면)")
    pic(d, F/"12_jobs_success.png", "그림 13. Jobs 필터: status=Successful")
    d.add_page_break()
    d.add_heading("4. Run 등 자주 쓰는 CLI 명령 (bconsole)", 1)
    code(d, """echo 'run job=backup-cli level=Full yes' | sudo bconsole
echo 'list jobs' | sudo bconsole ; echo 'list joblog jobid=N' | sudo bconsole
echo 'status client=cli' | sudo bconsole ; echo 'status storage=File' | sudo bconsole
echo 'restore client=cli fileset=TestSet where=/ select all done yes' | sudo bconsole
echo reload | sudo bconsole
systemctl status bareos-dir bareos-sd bareos-fd httpd bareos-webui-proxy""")
    d.add_heading("부록. ReaR CLI 베어메탈 복구 요약", 1)
    d.add_paragraph("Bareos 는 파일 단위 백업, ReaR 은 OS 통째 복구 ISO 를 만듭니다. 이 랩(rocky9-bareos-cli 192.168.96.21)에서 실제 복구까지 완주했습니다. 상세 화면은 Bareos_ReaR_DR_Manual.docx 를 참고하세요.")
    d.add_heading("A. 복구 ISO 만들기 (정상 상태일 때)", 2)
    code(d, """# /etc/rear/local.conf
OUTPUT=ISO
BACKUP=NETFS
BACKUP_URL=nfs://rocky9-bareos-srv/srv/rear
BOOTLOADER=GRUB2
# 생성
sudo rear -v mkbackup      # ISO + 백업 (mkrescue 는 ISO 만)""")
    d.add_heading("B. 장애 시 복구 순서", 2)
    bullets(d, ["새(빈) 디스크 VM 을 ReaR ISO 로 부팅 → GRUB 메뉴에서 'Recover' 선택",
                "콘솔 로그인: root (암호 없음) → rear -v recover 실행",
                "디스크 레이아웃 자동 재생성 → NFS 에서 백업 복원 → 부트로더 재설치",
                "'Finished recovering your system' 확인 후 ISO 분리, 재부팅, 서비스 정상 여부 점검"], "List Number")
    code(d, "rear -v recover      # 복구 콘솔에서 실행\n# 완료 후: reboot")
    d.add_paragraph("주의: 대상 디스크 용량은 원본 이상이어야 하며, 복구 시 대상 디스크는 모두 지워집니다. 정기적으로 복구 리허설을 하세요.")
    out = R / "bareos_rear_manual/Bareos_ReaR_Full_Menu_Manual.docx"; d.save(out); print(out)

if __name__ == "__main__":
    urbackup(); bareos()
