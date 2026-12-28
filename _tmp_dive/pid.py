from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [pg for c in b.contexts for pg in c.pages if "partners.coupang" in pg.url][0]
    print(pg.evaluate("""()=>{const out=[];document.querySelectorAll('a,img,[data-product-id],[data-id]').forEach(e=>{const s=(e.href||e.src||'')+JSON.stringify(e.dataset||{});if(/products\\/\\d+|itemId|productId|vendorItem|\\d{9,}/.test(s))out.push(s.slice(0,200))});return out.slice(0,15)}"""))
