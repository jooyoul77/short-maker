"""Commons 파일 다운로드+출처 기록. usage: commons_fetch.py outdir scene:File:Title ..."""
import sys, os, json, time, urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from commons_search import api, UA
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
meta = []
for a in sys.argv[2:]:
    sc, title = a.split(":", 1)
    r = api(titles=title, prop="imageinfo", iiprop="url|size|extmetadata|mime", iiurlwidth=1920)
    pg = list(r["query"]["pages"].values())[0]; ii = pg["imageinfo"][0]; m = ii["extmetadata"]
    url = ii.get("thumburl") if ii["mime"].startswith("image") else ii["url"]
    ext = os.path.splitext(ii["url"].split("?")[0])[1].lower()
    n = len([x for x in meta if x["scene"] == sc]) + 1
    fn = f"{sc}_{n:02d}{ext}"
    for i in range(5):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120).read(); break
        except Exception as e:
            time.sleep(8 * (i + 1))
    open(os.path.join(out, fn), "wb").write(data)
    import re
    meta.append(dict(scene=sc, file=fn, title=title, license=m.get("LicenseShortName", {}).get("value"),
        author=re.sub("<[^>]+>", "", m.get("Artist", {}).get("value", "")), source=ii["descriptionurl"], original=ii["url"]))
    print(fn, len(data)); time.sleep(3)
p = os.path.join(out, "sources.json")
old = json.load(open(p, encoding="utf8")) if os.path.exists(p) else []
json.dump(old + meta, open(p, "w", encoding="utf8"), ensure_ascii=False, indent=1)
