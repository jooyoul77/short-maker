import sys, json, urllib.request
from pathlib import Path
R = Path(r"D:/shorts-maker"); sys.path.insert(0, str(R / "tools"))
import telegram_notify as tn
tok, cid = tn._creds()
import os
tid = os.environ.get("TG_TOPIC_LAB")
if not tid:
    for l in open(R/"studio/.env", encoding="utf-8"):
        if l.startswith("TG_TOPIC_LAB="): tid = l.split("=",1)[1].strip()
D = Path(r"D:/shorts_preview/gh_hot5_voice_sample_20261227")
def send(method, field, path, cap):
    f = {"chat_id": cid, "caption": cap, "message_thread_id": str(tid)}
    body, ct = tn._multipart(f, field, Path(path))
    r = urllib.request.urlopen(urllib.request.Request(tn.API.format(token=tok, method=method), body, {"Content-Type": ct}), timeout=120)
    return json.load(r).get("ok")
print("thread", tid)
print("audio", send("sendAudio","audio",D/"voice_gh_hot5_sample.mp3","[LAB] 깃허브 핫 5선 음성 샘플 · VoxCPM2+clean_ref · 숨소리 무음 정리\n툴 5개(리버스API엔지니어·옵스큐라·데모랩·코드투비디오·ECC) 소개, 마지막은 블로그 안내"))
