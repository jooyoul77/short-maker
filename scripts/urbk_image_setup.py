"""UrBackup OS 이미지 백업 클린 세팅 + 캡처 + 실행. 사용: studio/.venv/Scripts/python.exe scripts/urbk_image_setup.py reset|setup|run
비밀번호 미사용(서버 관리자 미설정). 캡처는 docs/reports/urbackup_manual/ 에 저장."""
import json, sys, time, urllib.request, urllib.parse
from pathlib import Path
from playwright.sync_api import sync_playwright

SRV, CLI = "192.168.96.129", "192.168.96.130"
BASE = f"http://{SRV}:55414"
OUT = Path(__file__).resolve().parent.parent / "docs/reports/urbackup_manual"
STORE = r"C:\urbackup_store"
OUT.mkdir(parents=True, exist_ok=True)

def api(a, ses, **kw):
    d = urllib.parse.urlencode({"ses": ses, **kw}).encode()
    return json.load(urllib.request.urlopen(f"{BASE}/x?a={a}", d, timeout=30))

def session():
    return json.load(urllib.request.urlopen(BASE + "/x?a=login", b"", timeout=10))["session"]

def page(p):
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.on("dialog", lambda d: d.accept())
    pg.goto(BASE); pg.wait_for_timeout(2500)
    return pg

def shot(pg, name):
    pg.wait_for_timeout(1500); pg.screenshot(path=str(OUT / name), full_page=True); print("shot", name)

def nav(pg, label):
    pg.locator("a:visible", has_text=label).first.click(); pg.wait_for_timeout(1800)

def client_backups(pg):
    nav(pg, "Backups"); pg.get_by_text("Client", exact=True).last.click(); pg.wait_for_timeout(1800)

def reset():
    with sync_playwright() as p:
        pg = page(p)
        shot(pg, "s1_01_status_before.png")
        client_backups(pg); shot(pg, "s1_02_backups_before.png")
        for _ in range(6):
            btn = pg.locator("a:has-text('Delete'):visible, button:has-text('Delete'):visible")
            if btn.count() == 0: break
            btn.first.click(); pg.wait_for_timeout(3000)
            client_backups(pg)
        shot(pg, "s1_03_backups_after_delete.png")

def setup():
    with sync_playwright() as p:
        pg = page(p)
        nav(pg, "Settings"); shot(pg, "s2_01_server_before.png")
        pg.fill("#backupfolder", STORE); shot(pg, "s2_02_store_path.png")
        pg.locator("input[value=Save]:visible").first.click(); pg.wait_for_timeout(2500); shot(pg, "s2_03_store_saved.png")
        pg.get_by_role("link", name="Client settings", exact=True).first.click(); pg.wait_for_timeout(1500)
        pg.get_by_role("link", name="File Backups", exact=True).click(); pg.wait_for_timeout(800)
        for k in ("update_freq_incr_disable", "update_freq_full_disable"):
            if not pg.locator(f"#{k}").is_checked(): pg.locator(f"#{k}").check()
        pg.fill("#default_dirs", "")
        shot(pg, "s2_04_file_backup_off.png")
        pg.get_by_role("link", name="Image Backups", exact=True).click(); pg.wait_for_timeout(800)
        pg.fill("#image_letters", "C")
        pg.fill("#update_freq_image_full", "14"); pg.fill("#update_freq_image_incr", "1")
        shot(pg, "s2_05_image_policy.png")
        pg.locator("input[value=Save]:visible").first.click(); pg.wait_for_timeout(2500); shot(pg, "s2_06_saved.png")

def run():
    ses = session()
    print(api("start_backup", ses, start_type="full_image", start_client="1"))
    with sync_playwright() as p:
        pg = page(p)
        nav(pg, "Activities"); shot(pg, "s3_01_running_start.png")
        t0 = time.time(); n = 2
        while time.time() - t0 < 3000:
            time.sleep(60)
            st = api("progress", ses)
            act = st.get("progress", [])
            print(int(time.time() - t0), [(a.get("action"), a.get("pcdone")) for a in act]); sys.stdout.flush()
            if len(act) and n < 5: pg.reload(); pg.wait_for_timeout(2000); nav(pg, "Activities"); shot(pg, f"s3_0{n}_running.png"); n += 1
            if not act: break
        nav(pg, "Activities"); shot(pg, "s3_06_done.png")
        client_backups(pg); shot(pg, "s3_07_image_backups.png")
        nav(pg, "Status"); shot(pg, "s3_08_status_after.png")

if __name__ == "__main__":
    {"reset": reset, "setup": setup, "run": run}[sys.argv[1]]()
