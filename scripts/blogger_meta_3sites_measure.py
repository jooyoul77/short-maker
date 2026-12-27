import json
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT = Path(r"D:\shorts_preview\blogger_meta_3tokens_20261227")
OUT.mkdir(parents=True, exist_ok=True)
SITES = {"mintlify": "https://mintlify.com", "vercel": "https://vercel.com", "raycast": "https://raycast.com"}
JS = """() => {
 const cs = e => e ? getComputedStyle(e) : null;
 const pick = (e) => { const s = cs(e); return s ? {color:s.color, bg:s.backgroundColor, fontSize:s.fontSize, fontWeight:s.fontWeight, lineHeight:s.lineHeight, letterSpacing:s.letterSpacing, fontFamily:s.fontFamily.split(',')[0], radius:s.borderRadius, border:s.borderTopWidth+' '+s.borderTopStyle+' '+s.borderTopColor, padding:s.padding} : null; };
 const h1 = document.querySelector('h1'), p = document.querySelector('p');
 const btn = [...document.querySelectorAll('a,button')].find(b => { const s=cs(b); return s.backgroundColor!=='rgba(0, 0, 0, 0)' && parseFloat(s.borderRadius)>0 && b.offsetWidth>60; });
 const card = [...document.querySelectorAll('div,section,li')].find(d => { const s=cs(d); return parseFloat(s.borderRadius)>=6 && s.borderTopWidth!=='0px' && d.offsetWidth>200 && d.offsetWidth<700; });
 return {body:pick(document.body), h1:pick(h1), p:pick(p), button:pick(btn), card:pick(card), rootBg:cs(document.documentElement).backgroundColor};
}"""
res = {}
with sync_playwright() as pw:
    b = pw.chromium.launch()
    for k, u in SITES.items():
        try:
            pg = b.new_page(viewport={"width": 1440, "height": 900})
            pg.goto(u, wait_until="domcontentloaded", timeout=45000)
            pg.wait_for_timeout(3000)
            res[k] = {"url": u, "source": "measured", **pg.evaluate(JS)}
        except Exception as e:
            res[k] = {"url": u, "source": "FAILED", "error": str(e)[:200]}
    b.close()
(OUT / "tokens.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(res, ensure_ascii=False, indent=0)[:7000])
