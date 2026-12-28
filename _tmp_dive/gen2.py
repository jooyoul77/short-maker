import sys, re
from playwright.sync_api import sync_playwright
q, idx = sys.argv[1], int(sys.argv[2])
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "partners.coupang" in pg.url][0]
    inp = pg.locator("input[type=text], input[type=search]").first
    inp.fill(q); inp.press("Enter"); pg.wait_for_timeout(5000)
    it = pg.locator(".product-item").nth(idx)
    print("ITEM:", it.inner_text().replace("\n"," | "))
    it.hover(); it.locator(".btn-generate-link").click(); pg.wait_for_timeout(5000)
    t = pg.inner_text("body")
    print(re.findall(r"https?://link\.coupang\.com/\S+", t))
    print(t[-700:].replace("\n"," | "))
    pg.screenshot(path="_tmp_dive/gen.png")
