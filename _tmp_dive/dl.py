import re, json, io, urllib.request, os
from PIL import Image
from playwright.sync_api import sync_playwright
PID="9743124448"; OUT=f"docs/blog_drafts/assets/coupang_{PID}"; os.makedirs(OUT, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
    pg = [q for q in b.contexts[0].pages if f"products/{PID}" in q.url][0]
    srcs = pg.evaluate("""()=>[...document.querySelectorAll('img')].map(i=>i.src).filter(s=>/\\/(48x48ex|640x640ex)\\//.test(s))""")
paths=[]
for s in srcs:
    k = re.sub(r"^.*?/(?:48x48ex|640x640ex)/", "", s)
    if k not in paths: paths.append(k)
print(len(paths))
meta=[]
for n,k in enumerate(paths,1):
    data=None
    for sz in ("1000x1000ex","500x500ex"):
        try:
            data=urllib.request.urlopen(urllib.request.Request(f"https://thumbnail.coupangcdn.com/thumbnails/remote/{sz}/{k}",headers={"User-Agent":"Mozilla/5.0"}),timeout=30).read(); break
        except Exception as e: print("fail",sz,k[:30],e)
    if not data: continue
    im=Image.open(io.BytesIO(data)).convert("RGB"); f=f"{n:02d}.jpg"; im.save(f"{OUT}/{f}",quality=90)
    meta.append({"no":n,"file":f,"width":im.width,"height":im.height,"scene":""}); print(f,im.size)
json.dump({"pid":PID,"source":"쿠팡 상품 갤러리(공식 이미지만, 리뷰 사진 제외)","dir":OUT+"/","count":len(meta),"images":meta},open(f"docs/research/coupang_{PID}_images.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
