import json,urllib.request,urllib.parse,sys
def s(q,n=6):
    u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":q,"gsrnamespace":6,"gsrlimit":n,"prop":"imageinfo","iiprop":"url|extmetadata","iiurlwidth":1600,"format":"json"})
    d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"research-bot/1.0"})))
    for p in d.get("query",{}).get("pages",{}).values():
        i=p["imageinfo"][0];m=i.get("extmetadata",{})
        print(p["title"],"|",m.get("LicenseShortName",{}).get("value"),"|",i.get("thumburl"))
for q in sys.argv[1:]:
    print("##",q);s(q)
