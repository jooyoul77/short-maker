import sys, time, json
sys.stdout.reconfigure(encoding="utf-8")
from muse_adb_bridge import MuseBridge, live_runner, reply_texts
run = live_runner("192.168.219.119:5555")
br = MuseBridge(run, sleep=time.sleep)
pages = []
for i in range(25):
    t = reply_texts(br._dump())
    pages.append(t)
    run(["shell", "input", "swipe", "600", "900", "600", "2000", "400"])  # 위로 스크롤
    time.sleep(1.2)
    if i and pages[-1] == pages[-2]:
        break
# pages[0]=맨 아래 … 마지막=맨 위. 위→아래 순서로 이어 붙이기
pages.reverse()
out = []
for p in pages:
    # 직전까지 모은 끝부분과 겹치는 만큼 제거
    k = 0
    for n in range(min(len(p), len(out)), 0, -1):
        if out[-n:] == p[:n]:
            k = n; break
    out.extend(p[k:])
json.dump(out, open("collect.json", "w", encoding="utf-8"), ensure_ascii=False)
print(len(pages), len(out))
