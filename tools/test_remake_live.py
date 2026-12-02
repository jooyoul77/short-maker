"""Phase 10 점검(GPU 없음): 서버를 스레드로 잠깐 띄워 /api/radar/remake* 응답 코드를 확인하고, analyze_short 경로를 1회 실측한다."""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")


def free(p):
    with socket.socket() as k:
        return k.connect_ex(("127.0.0.1", p)) != 0


PORT = 8100 if free(8100) else 8101
BASE = f"http://127.0.0.1:{PORT}"


def call(m, path, body=None):
    req = urllib.request.Request(BASE + path, method=m, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def main():
    import uvicorn
    from studio import radar_db, remake
    from studio.server.api import create_app
    srv = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=PORT, log_level="warning"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    for _ in range(50):
        if srv.started:
            break
        time.sleep(0.2)
    print("test port:", PORT)
    try:
        print("GET remake/없는킷 ->", call("GET", "/api/radar/remake/nokit_zz")[0], "(기대 404)")
        print("POST remake 필수값 누락(price) ->", call("POST", "/api/radar/remake", {"video_id": "x", "product": {"name": "a"}})[0], "(기대 400)")
        print("POST remake video_id 누락 ->", call("POST", "/api/radar/remake", {"product": {"name": "a", "price": "1원"}})[0], "(기대 400)")
        print("POST remake/없는킷/images ->", call("POST", "/api/radar/remake/nokit_zz/images", {})[0], "(기대 404, GPU 미사용)")
        print("GET /static/radar.js ->", call("GET", "/static/radar.js")[0], "| radar.js 에 btn-remake:", "btn-remake" in call("GET", "/static/radar.js")[1])
    finally:
        srv.should_exit = True
        th.join(timeout=10)
        print("서버 종료:", not th.is_alive())
    rows = radar_db.top_videos(limit=1)
    if not rows:
        print("analyze: 건너뜀(DB 에 영상 없음)")
        return
    v = rows[0]
    print("analyze 대상:", v["video_id"], (v["title"] or "")[:30])
    t = remake.analyze_benchmark({"video_id": v["video_id"], "url": f"https://youtu.be/{v['video_id']}", "views": v["views"],
                                  "subscribers": v["subscribers"], "viral_score": v["viral_score"]})
    print("analyze 결과:", json.dumps(t, ensure_ascii=False))
    got = radar_db.get_video(v["video_id"])
    print("DB cut_tempo_json 저장:", bool(got and got.get("cut_tempo_json")))


if __name__ == "__main__":
    main()
