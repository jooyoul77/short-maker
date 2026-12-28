import re, json
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [q for q in b.contexts[0].pages if "coupang.com/vp/products/9743124448" in q.url][0]
    pg.bring_to_front(); pg.wait_for_timeout(3000)
    print(pg.title())
    print(pg.evaluate("()=>document.querySelector('h1,h2.prod-buy-header__title,.product-title')?.innerText"))
    imgs = pg.evaluate("""()=>[...document.querySelectorAll('img')].map(i=>i.src||i.dataset.src).filter(s=>s&&/thumbnail|image|coupangcdn/.test(s))""")
    print(len(imgs)); [print(i[:160]) for i in imgs[:40]]
    print(pg.inner_text("body")[:600])
