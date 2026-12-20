"""Wikimedia Commons 후보 검색 (사진/영상). usage: commons_search.py "query" [n]"""
import sys, json, re, urllib.parse, urllib.request, urllib.error
UA = {"User-Agent": "shorts-maker-research/1.0"}
def api(**p):
    p.update(format="json", action="query")
    u = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(p)
    import time
    for i in range(6):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))
        except urllib.error.HTTPError as e:
            if e.code != 429: raise
            time.sleep(10 * (i + 1))
    raise RuntimeError("429")
def search(q, n=12):
    r = api(generator="search", gsrsearch=q + "", gsrnamespace=6, gsrlimit=n,
            prop="imageinfo", iiprop="url|size|extmetadata|mime", iiurlwidth=1920)
    out = []
    for pg in (r.get("query", {}).get("pages", {})).values():
        ii = pg["imageinfo"][0]; m = ii.get("extmetadata", {})
        out.append(dict(title=pg["title"], w=ii["width"], h=ii["height"], mime=ii["mime"],
            lic=m.get("LicenseShortName", {}).get("value"), artist=re.sub("<[^>]+>", "", m.get("Artist", {}).get("value", "")),
            url=ii.get("thumburl") or ii["url"], orig=ii["url"], page=ii["descriptionurl"]))
    return out
if __name__ == "__main__":
    for o in search(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12):
        print(o["title"], o["w"], o["h"], o["lic"], o["mime"])
