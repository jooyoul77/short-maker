import sys,json,urllib.request,urllib.parse,re
def q(s,n=8):
    u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":s,"gsrnamespace":6,"gsrlimit":n,"prop":"imageinfo","iiprop":"url|extmetadata|size","iiurlwidth":1600,"format":"json"})
    import time
    for _ in range(5):
        d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"research-bot/1.0"})))
        if "error" not in d: break
        time.sleep(4)
    else: print("ERR",d["error"]["code"]); return
    for p in d.get("query",{}).get("pages",{}).values():
        i=p["imageinfo"][0];m=i["extmetadata"]
        print(p["title"],i["width"],i["height"],m.get("LicenseShortName",{}).get("value"),re.sub("<[^>]+>","",m.get("Artist",{}).get("value",""))[:40],"|",m.get("DateTimeOriginal",{}).get("value","")[:20]);print("  ",i["thumburl"])
for s in sys.argv[1:]:
    print("==",s);q(s)
