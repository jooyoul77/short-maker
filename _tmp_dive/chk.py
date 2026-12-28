from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "login.coupang" in pg.url][0]
    for i in pg.query_selector_all("input"):
        print(i.get_attribute("type"), i.get_attribute("name"), "filled=", bool(i.input_value()))
