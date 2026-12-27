import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
D = R / "Test/sian_20261227_econ_gdp_rate"
def send(method, field, path, cap):
    f = {"chat_id": cid, "caption": cap}
    if tid: f["message_thread_id"] = str(tid)
    body, ct = tn._multipart(f, field, Path(path))
    r = urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method=method), body, {"Content-Type": ct}), timeout=120)
    return json.load(r).get("ok")
print("thread", tid)
print("photo", send("sendPhoto", "photo", D / "contact_sheet.jpg", "[시안] 12-27 경제쇼츠 HTML 6컷 · 美 성장률 3.1→0.8% × 1월 인상 85% · 57.9초"))
print("audio", send("sendAudio", "audio", D / "voice_sian.mp3", "[Audio-First] VoxCPM2+clean_ref · 57.9초 · GDPNow는 공식통계 아닌 추정치"))
