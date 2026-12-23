import json,urllib.request,urllib.parse,time
T={"wafer":"File:Silicon wafer researcher.jpg","cont":"File:Container moved during port operations (9551819).jpg","house":"File:A session in the House of Representatives LCCN99471577.jpg","yard":"File:Moscow, Nagatino, new shipyard construction, Sept 2026 25.jpg","navy":"File:US Navy 080717-N-7032B-042 The aircraft carrier USS Ronald Reagan (CVN 76) is moored during a scheduled port visit to Pusan, Republic of Korea.jpg"}
for k,t in T.items():
    for _ in range(6):
        try:
            u="https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","titles":t,"prop":"imageinfo","iiprop":"url","iiurlwidth":1600,"format":"json"})
            d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"research-bot/1.0"})))
            url=list(d["query"]["pages"].values())[0]["imageinfo"][0]["thumburl"]
            open(k+".jpg","wb").write(urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"research-bot/1.0"})).read());print(k,"ok");break
        except Exception as e: print(k,e);time.sleep(10)
