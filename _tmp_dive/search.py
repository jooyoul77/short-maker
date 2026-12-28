import sys, json
from playwright.sync_api import sync_playwright
q = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "partners.coupang" in pg.url][0]
    pg.goto("https://partners.coupang.com/#affiliate/ws/link/0")
    pg.wait_for_timeout(4000)
    inp = pg.locator("input[type=text], input[type=search]").first
    inp.fill(q); inp.press("Enter"); pg.wait_for_timeout(6000)
    print(pg.url)
    print(pg.inner_text("body")[:2500])
    pg.screenshot(path="_tmp_dive/search.png")
