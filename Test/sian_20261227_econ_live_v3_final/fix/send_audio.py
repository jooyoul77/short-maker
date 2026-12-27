import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
A = Path(r"D:\shorts_preview\econ_20261227_voice_solved.mp3")
cap = "[PREVIEW/Test] 경제쇼츠 v3 음성 · 숨소리 근본해결본 · 54.14초(원본 길이 동일)\n원본 VoxCPM2 컷 기준 mute-only · 전/후 Whisper 일치 게이트 PASS\n직접 청취 후 영상 합성 여부 결정"
f = {"chat_id": cid, "caption": cap, "title": "econ_v3_voice_solved"}
if tid: f["message_thread_id"] = str(tid)
body, ct = tn._multipart(f, "audio", A)
r = json.load(urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendAudio"), body, {"Content-Type": ct}), timeout=300))
print("thread", tid, "ok", r.get("ok"), "message_id", r.get("result", {}).get("message_id"))
