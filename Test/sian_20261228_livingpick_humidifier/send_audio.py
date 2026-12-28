import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
f = {"chat_id": cid, "caption": "[Audio-First] 리빙픽 가습기 쇼츠 · VoxCPM2+clean_ref · 32.6초 · 시안 HTML은 곧 이어서 발송"}
if tid: f["message_thread_id"] = str(tid)
body, ct = tn._multipart(f, "audio", Path(r"D:/shorts_preview/livingpick_humidifier_20261228_voice.mp3"))
r = urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendAudio"), body, {"Content-Type": ct}), timeout=120)
print("audio ok=", json.load(r).get("ok"))
