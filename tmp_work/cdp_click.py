import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [x for c in b.contexts for x in c.pages if "login.coupang.com" in x.url][0]
    cap = pg.locator("input[name=captchaAnswer]").first
    print("captcha visible:", cap.is_visible())
    if cap.is_visible():
        print("CAPTCHA_BLOCK"); sys.exit(4)
    pg.locator("button._loginSubmitButton").first.click()
    pg.wait_for_timeout(6000)
    for c in b.contexts:
        for x in c.pages: print(x.url)
    print("captcha visible after:", pg.locator("input[name=captchaAnswer]").first.is_visible() if "login.coupang" in pg.url else "n/a")
