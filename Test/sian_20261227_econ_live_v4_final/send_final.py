import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
V = Path(r"D:\shorts_preview\econ_20261227_live_v3_final.mp4")
cap = ("[PREVIEW] 경제쇼츠 v3 최종 · 1080x1920 30fps · 54.1초\n"
       "수정 4곳: 성장률 추정치는 / 오라클 CDS 삭제 / 커질 수 있는 겁니다 / 근원은 3.4%예요\n"
       "10년물 12/18~24 · GDPNow 3.1→0.8 · 1월 인상 85%(CME 12/24~25) · 韓3.25 vs 美4.00~4.25\n"
       "VoxCPM2+clean_ref 재녹음, 무음 정리. 업로드 전 검수용")
f = {"chat_id": cid, "caption": cap, "supports_streaming": "true", "width": "1080", "height": "1920"}
if tid: f["message_thread_id"] = str(tid)
body, ct = tn._multipart(f, "video", V)
r = urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendVideo"), body, {"Content-Type": ct}), timeout=300)
print("thread", tid, "ok", json.load(r).get("ok"))
