"""Windows OS 이미지 백업·복구 오프라인 매뉴얼(index.html) 생성. 캡처 PNG 는 base64 로 내장(단일 파일)."""
import base64, html
from pathlib import Path
OUT = Path(__file__).resolve().parent.parent / "docs/reports/urbackup_manual"
def img(n, cap):
    b = base64.b64encode((OUT / n).read_bytes()).decode()
    return f'<figure><img src="data:image/png;base64,{b}"><figcaption>{html.escape(cap)}</figcaption></figure>'
S = [
("0. 준비물과 구조", """<p>컴퓨터 2대(또는 VM 2대)가 필요합니다.</p><ul>
<li><b>Server</b> 192.168.96.129 — UrBackup Server 2.5.39 (백업을 받아 저장). 저장 위치 <code>C:\\urbackup_store</code></li>
<li><b>Client</b> 192.168.96.130 — 백업 대상 Windows (UrBackup Client)</li></ul>
<p>목표: Client 의 <b>Windows 전체(C: 드라이브)를 통째로 이미지</b>로 저장하고, 고장 났을 때 <b>Restore Stick(ISO)</b>로 부팅해 되돌립니다. 파일 단위 백업이 아닙니다.</p>
<p class="warn">시작 전 Server 의 <code>C:</code> 여유 공간이 Client 사용량(이번 실측 12.2GB)보다 충분히 커야 합니다. 이번 Server 여유는 22.2GB → 이미지 1회 약 5.4GB 사용.</p>""", []),
("1. 기존 흔적 지우기 (처음부터 다시 할 때만)", """<p>Backups → Client 를 열어 기존 이미지 백업의 <b>Delete</b> 를 누릅니다. '삭제 예정'으로 바뀌면 <b>Delete now</b> 를 한 번 더 눌러 바로 지웁니다. (파일 백업 기록은 UrBackup 화면에 삭제 버튼이 없어 21바이트 기록 1건이 남지만 용량은 무시해도 됩니다.) Client 쪽 옛 테스트 폴더 <code>C:\\urbk_test</code> 도 지웁니다.</p>""",
 [("s1_01_status_before.png","처음 화면(Status). Client 가 Online 인지 봅니다."),("s1_02_backups_before.png","삭제 전 Backups → Client. 이미지·파일 백업 기록이 보입니다.")]),
("2. 저장 경로와 이미지 전용 정책 설정", """<p>Settings → <b>Server</b> 탭의 Backup storage path 에 <code>C:\\urbackup_store</code> 를 넣고 Save.<br>
Settings → <b>Client settings</b> →</p><ul><li><b>File Backups</b> 탭: 주기 '비활성화' 체크, 백업 폴더 비움 (파일 백업 끔)</li>
<li><b>Image Backups</b> 탭: 백업할 볼륨 <code>C</code>, 전체 14일·증분 1일 주기. 저장 형식 vhdz.</li></ul>""",
 [("s2_01_server_before.png","Settings 첫 화면(변경 전)."),("s2_02_store_path.png","저장 경로 입력."),("s2_03_store_saved.png","Save 후."),("s2_04_file_backup_off.png","File Backups: 끔(비활성화 체크·폴더 비움)."),("s2_05_image_policy.png","Image Backups: 볼륨 C, 전체 14일, 증분 1일."),("s2_06_saved.png","Client settings 저장 완료.")]),
("3. 전체(Full) 이미지 백업 실행", """<p>Status 화면에서 Client 행의 <b>Backup now → Full image backup</b> 을 누릅니다. 진행률은 Activities 에서 봅니다. 이번 실측: <b>약 2분</b>, C: 이미지 4.79GB + EFI(ESP) 12MB + 시스템 예약(SYSVOL) 421MB. Windows 가 부팅하려면 3개 볼륨이 모두 필요하니 같이 저장됩니다.</p>""",
 [("s3_01_running_start.png","시작 직후 Activities."),("s3_02_running.png","진행 중(퍼센트 표시)."),("s3_06_done.png","끝난 뒤 Activities 가 비었습니다(= 완료)."),("s3_07_image_backups.png","Backups → Client → Image backups 에 C:, ESP, SYSVOL 3건."),("s3_08_status_after.png","완료 후 Status.")]),
("4. 복구용 Restore Stick ISO 준비", """<p>공식 사이트 urbackup.org/download.html 의 <b>UrBackup Restore Stick 2.6.0</b> 링크(uroni/urbackup_restore_cd, 1,063,256,064 바이트)에서 받아 <code>D:\\vm\\iso\\urbackup_restore_2.6.0.iso</code> 에 둡니다. 확인: <code>python scripts/urbk_image_iso_prep.py check</code>.<br>
Client VM 설정 → CD/DVD → Use ISO image file 에 이 ISO 를 지정하고 Connected 체크. 자동: <code>python scripts/urbk_image_iso_prep.py mount --yes</code> (Client 를 끄고 ISO 를 꽂아 다시 켭니다).</p>
<p class="warn">주의: 현재 Server 는 2.5.39, Restore Stick 은 2.6.0 입니다. 복구 부팅 때 서버 연결이 되는지 첫 시험에서 꼭 확인하세요(안 되면 Server 를 2.6.0 으로 올리기).</p>""", []),
("5. 복구 절차 (덮어쓰기 — 실제 실행 전 확인 필수)", """<ol><li>Client 를 끄고 ISO 를 연결한 뒤 켭니다. 부팅 메뉴(Esc)에서 CD/DVD 를 고릅니다.</li>
<li>Restore Stick 이 뜨면 Server 주소 192.168.96.129 를 입력하거나 자동 검색을 기다립니다.</li>
<li>복구할 시점의 이미지(C:, ESP, SYSVOL)를 고르고 <b>대상 디스크</b>를 정확히 선택합니다.</li>
<li>'Restore' 를 누르면 <b>대상 디스크 내용이 전부 덮어써집니다.</b> 끝나면 ISO 를 빼고 재부팅합니다.</li></ol>
<p class="warn">이 단계는 아직 실행하지 않았습니다. 주열님 확인 뒤에만 진행합니다.</p>""", []),
("6. 막힐 때", """<ul><li>Client 가 Offline: Client 의 UrBackupClientBackend 서비스·방화벽(포트 35621-35623) 확인.</li>
<li>이미지 백업이 시작 안 됨: Image Backups 탭의 볼륨 글자가 <code>C</code> 인지, 이미지 주기가 비활성화가 아닌지 확인.</li>
<li>Server 여유 공간 부족: 옛 이미지를 Delete → Delete now 로 지우고 다시 시도.</li></ul>""", []),
]
body = "".join(f"<section><h2>{t}</h2>{d}{''.join(img(n,c) for n,c in im)}</section>" for t, d, im in S)
(OUT / "index.html").write_text(f"""<!doctype html><html lang="ko"><meta charset="utf-8"><title>UrBackup Windows OS 이미지 백업·복구 매뉴얼</title>
<style>body{{font-family:'Malgun Gothic',sans-serif;max-width:960px;margin:24px auto;padding:0 16px;line-height:1.6;color:#222}}
h1{{border-bottom:3px solid #2b5fa5}}h2{{margin-top:36px;color:#2b5fa5}}img{{max-width:100%;border:1px solid #ccc}}
figcaption{{font-size:.9em;color:#555;margin-bottom:16px}}code{{background:#eef;padding:1px 4px}}.warn{{background:#fff3cd;padding:8px 12px;border-left:4px solid #e0a800}}</style>
<h1>Windows OS 이미지 백업·복구 (UrBackup)</h1><p>처음 세팅하는 사람 기준. 2026-12-22 실측 기록.</p>{body}</html>""", encoding="utf-8")
print("ok")
