from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "partners.coupang" in pg.url][0]
    pg.get_by_text("로그인", exact=True).first.click()
    pg.wait_for_timeout(6000)
    for q in b.contexts[0].pages: print(q.url[:120], q.title()[:40])
    print(pg.inner_text("body")[:500])
