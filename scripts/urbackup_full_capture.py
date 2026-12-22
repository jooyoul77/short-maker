"""UrBackup 웹 전 메뉴 읽기전용 캡처(저장·변경 없음). 사용: studio/.venv/Scripts/python.exe scripts/urbackup_full_capture.py"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
B = "http://192.168.96.129:55414"
OUT = Path(__file__).resolve().parent.parent / "docs/reports/urbackup_manual/full"; OUT.mkdir(parents=True, exist_ok=True)
done = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(B); pg.wait_for_timeout(3000)
    def shot(key):
        pg.wait_for_timeout(1500); pg.screenshot(path=str(OUT / f"{key}.png"), full_page=True); done.append(key)
    def top(name):
        pg.get_by_role("link", name=name, exact=True).first.click(); pg.wait_for_timeout(2000)
    top("Status"); shot("01_status")
    top("Activities"); shot("02_activities")
    top("Backups"); shot("03_backups")
    # 클라이언트별 백업 목록
    lk = pg.locator("#content a:visible, table a:visible").filter(has_text="client")
    try:
        pg.locator("table tbody tr a:visible").first.click(); pg.wait_for_timeout(2500); shot("03b_backups_client")
    except Exception as e: print("backups client skip", e)
    top("Logs"); shot("04_logs")
    top("Statistics"); shot("05_statistics")
    top("Settings"); shot("06_settings_general_server")
    for tab, key in [("File Backups","06b_general_tab_file"),]: pass
    def sub(name):
        pg.get_by_role("link", name=name, exact=True).first.click(); pg.wait_for_timeout(2000)
    sub("Mail"); shot("07_settings_mail")
    sub("LDAP/AD"); shot("08_settings_ldap")
    sub("Users"); shot("09_settings_users")
    sub("General"); shot("06_settings_general_server")
    sub("Client settings"); 
    for i, t in enumerate(["Server","File Backups","Image Backups","Permissions","Client","Archive","Alerts","Local/passive clients","Internet/Active clients","Advanced"]):
        try:
            pg.get_by_role("link", name=t, exact=True).first.click(); pg.wait_for_timeout(1200)
            shot(f"10_client_{i:02d}_{t.split('/')[0].replace(' ','_').lower()}")
        except Exception as e: print("skip", t, e)
    top("Status")
    try:
        pg.get_by_role("link", name="Add new client", exact=True).click(); pg.wait_for_timeout(1500); shot("11_add_new_client")
    except Exception as e: print("addclient skip", e)
    try:
        pg.get_by_role("link", name="About", exact=True).first.click(); pg.wait_for_timeout(1500); shot("12_about")
    except Exception as e: print("about skip", e)
    b.close()
print(done)
