import sys, json, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import telegram_notify as t

key, cid = t._creds()
D = Path(__file__).parent
items = [
    ("edge_InJoonNeural.mp3", "InJoon (남, rate -4%)"),
    ("edge_SunHiNeural.mp3", "SunHi (여, rate -4%)"),
    ("edge_HyunsuMultilingualNeural.mp3", "HyunsuMultilingual (남, rate -4%)"),
]
for f, name in items:
    body, ct = t._multipart(
        {"chat_id": cid, "caption": f"Edge TTS ko-KR-{name}", "title": name, "performer": "Edge TTS"},
        "audio", D / f)
    req = urllib.request.Request(t.API.format(token=key, method="sendAudio"), data=body,
                                 headers={"Content-Type": ct})
    print(f, json.loads(urllib.request.urlopen(req, timeout=120).read()).get("ok"))
