import sys, json, urllib.request
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn, event_router as er
tok, cid = tn._creds(); tid = er.topic_thread_id({"topic": "preview"}, tn)
cap = ("[시안] 뮤즈 대본×OSS CNN 9:16 7컷\n"
"C1 I01(CNN 레드바·motionforge)+M01 / C2 M04 게이지 / C3 M03 라인 / C4 I01+M01 링 / C5 M02 대결막대 / C6 플로우 / C7 I02 질문\n"
"유지: 0.8%(GDPNow 추정치 명시)·85%(조건부) · 교정: 5.03%→12/23 기준 표기 · 제외: 1.25%p→1.00%p(상단)\n"
"DemoLab 린트 PASS · 음성 미생성")
f = {"chat_id": cid, "caption": cap}
if tid: f["message_thread_id"] = str(tid)
body, ct = tn._multipart(f, "photo", Path(__file__).parent / "contact_sheet.jpg")
r = urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method="sendPhoto"), body, {"Content-Type": ct}), timeout=120)
print("thread", tid, "ok", json.load(r).get("ok"))
