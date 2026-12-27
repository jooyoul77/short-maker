import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
V = Path(r"D:\shorts_preview\econ_20261227_live_v3_clean498.mp4")
cap = ("[PREVIEW] 경제쇼츠 clean498 · 1080x1920 30fps · 57.9초\n"
       "진짜 원본 음성(msg 498, 57.92초) 기준 렌더. 업로드 전 검수용\n"
       "주의: 음성·자막에 '투자 권유는 아닙니다'와 '오라클 CDS'(팩트감사 FAIL)가 원본 그대로 남아 있음")
f = {"chat_id": cid, "caption": cap, "supports_streaming": "true", "width": "1080", "height": "1920"}
if tid: f["message_thread_id"] = str(tid)
body, ct = tn._multipart(f, "video", V)
r = json.load(urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendVideo"), body, {"Content-Type": ct}), timeout=300))
print("thread", tid, "ok", r.get("ok"), "message_id", r.get("result", {}).get("message_id"))
