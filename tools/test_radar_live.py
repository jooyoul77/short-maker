"""Phase 9 라이브 테스트: 서버를 스레드로 8100 에 잠깐 띄우고 실 API 를 딱 1회씩 호출한 뒤 서버를 내린다 (포트 정리 포함)."""
from __future__ import annotations

import json
import sys
import threading
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import socket


def _free(port):
    with socket.socket() as k:
        return k.connect_ex(("127.0.0.1", port)) != 0


PORT = 8100 if _free(8100) else 8101   # 8100 을 이미 누가 쓰고 있으면 건드리지 않고 8101 로
BASE = f"http://127.0.0.1:{PORT}"


def call(method, path, body=None, timeout=200):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def js(b):
    try:
        return json.loads(b)
    except Exception:
        return None


def main():
    import uvicorn
    from studio.server.api import create_app
    srv = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=PORT, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    print("test port:", PORT)
    th.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.2)
    try:
        s, b = call("GET", "/api/radar/status"); print("status", s, b.decode()[:300])
        s, b = call("GET", "/api/radar/history"); j = js(b); print("history(전)", s, "results", len((j or {}).get("results", [])))
        s, b = call("GET", "/static/radar.js"); print("static/radar.js", s, len(b))
        s, b = call("GET", "/"); print("/ ", s, "떡상 검색" in b.decode("utf-8", "replace"))
        # 실 API: 검색 1회
        s, b = call("POST", "/api/radar/search", {"keyword": "주방 정리", "refresh": True}); j = js(b)
        if s == 200:
            print("search", s, "cached", j["cached"], "results", len(j["results"]), "warning", j["warning"])
            print("  summary keys:", list((j.get("summary") or {}).keys()))
            for r in j["results"][:3]:
                print(f"  {r['viral_score']}점 {r['views']:,}뷰 / {r['subscribers']:,}구독 {r['duration']}s {r['title'][:30]}")
        else:
            print("search 실패", s, b.decode()[:600])
        # 실 API: 채널 1회
        s, b = call("POST", "/api/radar/channel", {"url": "https://www.youtube.com/@MrBeast"}); j = js(b)
        if s == 200:
            print("channel", s, j["channel"]["title"], "구독", j["channel"]["subscriber_count"], "영상", len(j["videos"]),
                  "자막", sum(1 for v in j["videos"] if v["has_transcript"]), "warning", j["warning"])
            print("  formula keys:", list((j.get("summary") or {}).keys()))
            cid = j["channel"]["channel_id"]
            s2, b2 = call("GET", f"/api/radar/channel/{cid}"); print("channel(저장)", s2, len((js(b2) or {}).get("videos", [])))
        else:
            print("channel 실패", s, b.decode()[:600])
        s, b = call("GET", "/api/radar/history"); j = js(b)
        print("history(후)", s, "results", len((j or {}).get("results", [])), "searches", len((j or {}).get("searches", [])))
        if j and j["results"]:
            s, b = call("GET", "/api/radar/video/" + j["results"][0]["video_id"]); print("video/{id}", s)
        s, b = call("GET", "/api/radar/status"); print("status(후)", s, b.decode()[:300])
    finally:
        srv.should_exit = True
        th.join(timeout=10)
        print("서버 종료:", not th.is_alive())


if __name__ == "__main__":
    main()
