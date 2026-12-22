"""UrBackup 1~4단계 자동 점검·설정·캡처·오프라인 매뉴얼(index.html) 생성. 토큰 0, 비밀번호 미사용
(서버는 관리자 미설정=익명 접근). 사용: studio/.venv/Scripts/python.exe scripts/urbackup_manual.py"""
import json, socket, time, html, base64, urllib.request, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

SRV, CLI = "192.168.96.129", "192.168.96.130"
BASE = f"http://{SRV}:55414"
OUT = Path(__file__).resolve().parent.parent / "docs/reports/urbackup_manual"
STORE = r"C:\urbackup_store"
TEST_DIR = r"C:\Users\Public\Documents"
OUT.mkdir(parents=True, exist_ok=True)
steps, notes = [], []

def api(a, ses, **kw):
    d = urllib.parse.urlencode({"ses": ses, **kw}).encode()
    return json.load(urllib.request.urlopen(f"{BASE}/x?a={a}", d, timeout=20))

def main():
    t = time.time(); urllib.request.urlopen(BASE + "/", timeout=10).read()
    notes.append(f"웹 UI {SRV}:55414 응답 {round((time.time()-t)*1000)}ms (HTTP 200)")
    s = socket.socket(); s.settimeout(3); t = time.time()
    try: s.connect((SRV, 55415)); r = "열림"
    except Exception: r = "닫힘"
    notes.append(f"포트 55415(FastCGI) {r} ({round((time.time()-t)*1000)}ms)")
    ses = json.load(urllib.request.urlopen(f"{BASE}/x?a=login", b"", timeout=10))["session"]
    cl = [c for c in api("status", ses)["status"] if c["ip"] == CLI]
    notes.append(f"Client {CLI}: " + ("Online" if cl and cl[0]["online"] else "Offline"))

    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
        def shot(name, stage, desc):
            pg.wait_for_timeout(1500); pg.screenshot(path=str(OUT/name), full_page=True)
            steps.append((stage, name, desc))
        def nav(label, idx=0):
            pg.get_by_role("link", name=label, exact=True).nth(idx).click(); pg.wait_for_timeout(1800)
        def save():
            pg.locator("input[value=Save]:visible").first.click(); pg.wait_for_timeout(2500)
        pg.goto(BASE); pg.wait_for_timeout(2500)
        shot("1_01_status.png", 1, "웹 UI 첫 화면(Status). Client(192.168.96.130)가 Online=Yes 로 보이는지 확인합니다.")
        nav("Settings")
        shot("2_01_server_before.png", 2, "Settings → General → Server. 변경 전 백업 저장 경로(Backup storage path)입니다.")
        pg.fill("#backupfolder", STORE)
        shot("2_02_server_path_typed.png", 2, f"백업 저장 경로를 {STORE} 로 입력합니다. (디스크 여유는 UI/API 로 확인 불가 → 서버 VM 에서 직접 확인 필요)")
        save()
        shot("2_03_server_path_saved.png", 2, "Save 후 화면. 저장 경로가 반영됐는지 확인합니다.")
        nav("Client settings")
        def tab(n): pg.get_by_role("link", name=n, exact=True).click(); pg.wait_for_timeout(1000)
        tab("File Backups")
        for k, v in {"update_freq_full": "7", "update_freq_incr": "1", "max_file_full": "4", "max_file_incr": "30"}.items():
            pg.fill(f"#{k}", v)
        shot("2_04_file_backup_intervals.png", 2, "File Backups 탭: 전체 백업 7일, 증분 1시간(단위 자동), 보관 개수(전체 4·증분 30)를 입력합니다.")
        tab("Image Backups")
        for k, v in {"update_freq_image_full": "14", "update_freq_image_incr": "1", "max_image_full": "2", "max_image_incr": "7"}.items():
            pg.fill(f"#{k}", v)
        shot("2_05_image_backup_intervals.png", 2, "Image Backups 탭: 전체 14일, 증분 1일, 보관 개수(전체 2·증분 7)를 입력합니다.")
        tab("File Backups")
        pg.fill("#default_dirs", TEST_DIR)
        shot("3_01_default_dirs.png", 3, f"File Backups 탭 하단 백업 대상 폴더(Default directories to backup)에 테스트 폴더 {TEST_DIR} 를 지정합니다.")
        save()
        shot("3_02_saved.png", 3, "Save 후 화면.")
        nav("Status")
        shot("3_03_client_status.png", 3, "Status 에서 Client 연결(Online) 상태를 다시 확인합니다.")
        b.close()

    # 4단계: 파일 백업 1회 (UI 와 동일한 서버 API)
    r = api("start_backup", ses, start_client="1", start_type="full_file")
    notes.append("파일 백업 시작 요청: " + json.dumps(r.get("result", r), ensure_ascii=False)[:150])
    for _ in range(60):
        time.sleep(5)
        stt = api("status", ses)["status"][0]
        if not stt["processes"] and stt["lastbackup"]: break
        if not stt["processes"] and _ > 6: break
    with sync_playwright() as p:
        b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.goto(BASE); pg.wait_for_timeout(2500)
        for lbl, nm, de in [("Activities", "4_01_activities.png", "Activities: 백업 진행/완료 기록"),
                            ("Backups", "4_02_backups.png", "Backups 탭: 클라이언트별 백업 목록"),
                            ("Logs", "4_03_logs.png", "Logs: 성공/오류 메시지"),
                            ("Statistics", "4_04_statistics.png", "Statistics: 사용 용량"),
                            ("Status", "4_05_status_after.png", "Status: 마지막 파일 백업 시각·상태")]:
            pg.get_by_role("link", name=lbl, exact=True).first.click(); pg.wait_for_timeout(2500)
            if lbl == "Backups":
                try: pg.get_by_text("Client", exact=True).first.click(); pg.wait_for_timeout(2000)
                except Exception: pass
            pg.screenshot(path=str(OUT/nm), full_page=True); steps.append((4, nm, de))
        b.close()
    stt = api("status", ses)["status"][0]
    notes.append(f"최종: 마지막 파일 백업={stt['lastbackup']} file_ok={stt['file_ok']} 이미지 백업은 실행하지 않음(설정 화면까지만)")
    html_out()

def html_out():
    titles = {1: "1단계 · 환경 점검", 2: "2단계 · 서버 설정", 3: "3단계 · 클라이언트·대상 지정", 4: "4단계 · 백업 실행·검증"}
    h = ["<!doctype html><meta charset=utf-8><title>UrBackup 매뉴얼</title><style>body{font-family:'Malgun Gothic',sans-serif;max-width:1000px;margin:auto;padding:20px}img{max-width:100%;border:1px solid #ccc}</style>",
         "<h1>UrBackup 1~4단계 매뉴얼</h1><p>Server 192.168.96.129 (2.5.39) / Client 192.168.96.130 (2.5.32). 5단계(복구 ISO)는 제외.</p><h2>자동 점검 결과</h2><ul>"]
    h += [f"<li>{html.escape(n)}</li>" for n in notes] + ["</ul>"]
    for k in sorted(titles):
        h.append(f"<h2>{titles[k]}</h2>")
        for st, f, d in steps:
            if st == k:
                data = base64.b64encode((OUT/f).read_bytes()).decode()
                h.append(f"<h3>{html.escape(d)}</h3><img src='data:image/png;base64,{data}' alt='{f}'>")
    (OUT/"index.html").write_text("\n".join(h), "utf-8")

if __name__ == "__main__":
    main(); print("\n".join(notes))
