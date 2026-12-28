import sys
from playwright.sync_api import sync_playwright
q, idx = sys.argv[1], int(sys.argv[2])
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "partners.coupang" in pg.url][0]
    inp = pg.locator("input[type=text], input[type=search]").first
    inp.fill(q); inp.press("Enter"); pg.wait_for_timeout(5000)
    it = pg.locator(".product-item").nth(idx)
    print("ITEM:", it.inner_text().replace("\n"," | "))
    it.hover(); pg.wait_for_timeout(800)
    print("BTNS:", [(e.inner_text(), e.get_attribute("class")) for e in it.locator("button, a").all()])
    pg.screenshot(path="_tmp_dive/hover.png")
