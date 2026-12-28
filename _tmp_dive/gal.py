import re
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [q for q in b.contexts[0].pages if "coupang.com/vp/products/9743124448" in q.url][0]
    r = pg.evaluate("""()=>{const o=[];document.querySelectorAll('img').forEach(i=>{const s=i.src;if(/thumbnails|vendor_inventory|retail\\/images/.test(s)){o.push([s,i.naturalWidth,(i.closest('[class]')||{}).className?.slice(0,50)])}});return o}""")
    seen=set()
    for s,w,c in r:
        if s in seen: continue
        seen.add(s); print(w,c,s[:170])
