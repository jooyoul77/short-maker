import json,urllib.request,urllib.parse
def get(t,k,w=1600):
    u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","titles":t,"prop":"imageinfo","iiprop":"url","iiurlwidth":w,"format":"json"})
    d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"research-bot/1.0"})))
    url=list(d["query"]["pages"].values())[0]["imageinfo"][0]["thumburl"]
    open(k+".png" if "svg" in t else k+".jpg","wb").write(urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"research-bot/1.0"})).read());print(k,"ok")
import sys
for a in sys.argv[1:]:
    k,t=a.split("=",1)
    try:get(t,k)
    except Exception as e:print(k,e)
