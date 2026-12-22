"""Bareos WebUI 전 메뉴 읽기전용 캡처(비밀번호는 저장·출력 안 함)."""
from common import *
from playwright.sync_api import sync_playwright
OUT = Path(__file__).resolve().parents[2] / "docs/reports/bareos_rear_manual/full"; OUT.mkdir(parents=True, exist_ok=True)
SRV = VMS["srv"]["ip"]; pw = ssh(SRV, "sudo cat /root/webui_admin.txt").stdout.strip()
done = []
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1400, "height": 900})
    def shot(k):
        pg.wait_for_timeout(2500); pg.screenshot(path=str(OUT / f"{k}.png"), full_page=True); done.append(k)
    pg.goto(f"http://{SRV}/bareos/"); pg.wait_for_timeout(2500); shot("00_login")
    pg.fill("input[type=password]", pw); pg.click("button[type=submit]"); pg.wait_for_timeout(4000)
    for i, m in enumerate(["dashboard","jobs","restore","clients","schedules","storages","director","analytics","acls","settings"], 1):
        pg.goto(f"http://{SRV}/bareos/#/{m}"); shot(f"{i:02d}_{m}")
    for k, q in [("11_jobs_failed","jobs?status=f"),("12_jobs_success","jobs?status=T")]:
        pg.goto(f"http://{SRV}/bareos/#/{q}"); shot(k)
    # 상세 화면: 첫 행 클릭 시도
    for k, m in [("13_job_detail","jobs"),("14_client_detail","clients"),("15_storage_detail","storages")]:
        try:
            pg.goto(f"http://{SRV}/bareos/#/{m}"); pg.wait_for_timeout(2500)
            pg.locator("table tbody tr").first.click(); shot(k)
        except Exception as e: print("skip", k, str(e)[:80])
    b.close()
print(done)
