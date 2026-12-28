from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [q for q in b.contexts[0].pages if "products/9743124448" in q.url][0]
    pg.bring_to_front()
    try: pg.get_by_text("상품평", exact=False).first.click(timeout=5000)
    except Exception as e: print("tab", e)
    pg.wait_for_timeout(2500)
    for _ in range(6): pg.mouse.wheel(0, 2500); pg.wait_for_timeout(800)
    print(pg.evaluate("document.querySelectorAll('article').length"))
    open("D:/shorts_preview/reviews_9743124448.html","w",encoding="utf-8").write(pg.content())
