import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
V = Path(r"D:\shorts_preview\econ_20261227_live_v4_final.mp4")
cap = ("[PREVIEW] 경제쇼츠 v4 최종 · 1080x1920 30fps · 59.2초 · 19.2MB\n"
       "오라클 CDS 0건 · 투자 권유 0건 (음성·자막·장표·티커, Whisper 전사 + index.html 검색)\n"
       "새 엔딩: 숫자로 읽는 세상 구독해 두시면 매일 최신 경제 숫자와 흐름을 가장 먼저 받아보실 수 있습니다\n"
       "VoxCPM2+clean_ref 재녹음 · Whisper 대본 대조 95.7% (차이는 STT 오인식: 애틀렌타·설명난 등, 금지어 0)\n"
       "업로드 전 검수용")
f = {"chat_id": cid, "caption": cap, "supports_streaming": "true", "width": "1080", "height": "1920"}
if tid: f["message_thread_id"] = str(tid)
body, ct = tn._multipart(f, "video", V)
r = urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendVideo"), body, {"Content-Type": ct}), timeout=300)
j=json.load(r); print("thread", tid, "ok", j.get("ok"), "message_id", j.get("result",{}).get("message_id"))
