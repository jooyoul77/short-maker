import sys
from playwright.sync_api import sync_playwright
q = sys.argv[1]
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "partners.coupang" in pg.url][0]
    inp = pg.locator("input[type=text], input[type=search]").first
    inp.fill(q); inp.press("Enter"); pg.wait_for_timeout(5000)
    items = pg.evaluate("""()=>[...document.querySelectorAll('li, .product-item, [class*=product]')].filter(e=>e.querySelector('img')&&/원/.test(e.innerText)&&e.innerText.length<300).slice(0,12).map(e=>[e.tagName,e.className,e.innerText.replace(/\\n/g,' | ')])""")
    for i in items: print(i)
