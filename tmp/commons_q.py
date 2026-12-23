import json,sys,urllib.request,urllib.parse
def q(term,n=8):
    u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","generator":"search","gsrsearch":term+"","gsrnamespace":6,"gsrlimit":n,"prop":"imageinfo","iiprop":"url|extmetadata|size","iiurlwidth":1600,"format":"json"})
    d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"research-bot/1.0"})))
    for p in d.get("query",{}).get("pages",{}).values():
        ii=p["imageinfo"][0];m=ii["extmetadata"]
        print(p["title"],"|",ii["width"],"x",ii["height"],"|",m.get("LicenseShortName",{}).get("value"),"|",m.get("Artist",{}).get("value","")[:60].replace("\n"," "))
for t in sys.argv[1:]:
    print("==",t); q(t)
