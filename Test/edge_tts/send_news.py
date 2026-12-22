import sys, json, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import telegram_notify as t
key, cid = t._creds(); D = Path(__file__).parent
for n in ["InJoon","SunHi","HyunsuMultilingual"]:
    f=f"edge_news_{n}Neural.mp3"
    cap=f"[뉴스 EQ] {n} · pitch -2Hz, rate -6%, 방송 EQ+컴프\n비교 원본: edge_{n}Neural.mp3 (rate -4%, EQ 없음)"
    body,ct=t._multipart({"chat_id":cid,"caption":cap,"title":f"{n} 뉴스데스크EQ","performer":"Edge TTS"},"audio",D/f)
    req=urllib.request.Request(t.API.format(token=key,method="sendAudio"),data=body,headers={"Content-Type":ct})
    print(f,json.loads(urllib.request.urlopen(req,timeout=120).read()).get("ok"))
