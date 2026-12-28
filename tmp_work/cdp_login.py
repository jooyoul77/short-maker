import sys
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = None
    for c in b.contexts:
        for x in c.pages:
            if "login.coupang.com" in x.url or "partners.coupang.com" in x.url:
                pg = x
    print("page:", pg.url if pg else None)
    if not pg: sys.exit(3)
    btns = pg.eval_on_selector_all("button,input[type=submit],a.login__button", "els=>els.map(e=>[e.tagName,(e.innerText||e.value||'').trim(),e.type,e.className])")
    print(btns)
    inputs = pg.eval_on_selector_all("input", "els=>els.map(e=>[e.type,e.name,e.value?'filled':'empty'])")
    print(inputs)
