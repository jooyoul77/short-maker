from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "login.coupang" in pg.url][0]
    pg.locator("button.login__button--submit, button[type=submit]").first.click()
    pg.wait_for_timeout(8000)
    print(pg.url[:120]); print(pg.inner_text("body")[:400])
