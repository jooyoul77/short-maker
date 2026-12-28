from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    for c in b.contexts:
        for pg in c.pages:
            if "partners.coupang" in pg.url:
                print(pg.url, pg.title())
                print(pg.inner_text("body")[:600])
                print([a.get_attribute("href") for a in pg.query_selector_all("a")][:40])
