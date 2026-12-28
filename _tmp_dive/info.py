import re
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    ctx = b.contexts[0]
    pg = [pg for pg in ctx.pages if "partners.coupang" in pg.url][0]
    pg.goto("https://partners.coupang.com/#affiliate/ws/link/0"); pg.reload(); pg.wait_for_timeout(4000)
    pg.wait_for_timeout(500)
    inp = pg.locator("input[type=text], input[type=search]").first
    inp.fill("한경희 복합식 가습기 4L"); inp.press("Enter"); pg.wait_for_timeout(5000)
    it = pg.locator(".product-item").nth(4); it.hover()
    before = len(ctx.pages)
    it.locator(".btn-open-detail").click(); pg.wait_for_timeout(4000)
    for q in ctx.pages: print(q.url[:160])
    print(re.findall(r"coupang\.com/vp/products/\d+[^\s\"']*", pg.content())[:5])
    print(pg.evaluate("()=>[...document.querySelectorAll('.ant-modal a, .ant-drawer a')].map(a=>a.href).slice(0,10)"))
