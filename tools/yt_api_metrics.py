"""YouTube Data API v3 읽기 전용 조회수 수집기 (1단계).

채널 3개의 구독자 수와 최근 영상 조회수·좋아요·댓글 수를 읽어
downloads/yt_api_metrics_YYYYMMDD.json 으로 저장한다.

- 인증: OAuth token.json 은 YouTube 권한이 없으면 쓰지 않고, 공개 데이터는 API 키(YOUTUBE_API_KEY)로 읽는다.
- 읽기 전용(channels.list·playlistItems.list·videos.list 만). 쓰기 호출·로그인 시도 없음.
- 키·토큰 값은 출력·저장하지 않는다.
- 채널 식별: 핸들(forHandle) 또는 channel_id. 확인 못 한 채널은 "미확인"+이유를 기록한다.

실행: studio\\.venv\\Scripts\\python.exe tools\\yt_api_metrics.py [--max 15] [--out-dir downloads]
종료 코드: 0 하나 이상 수집 · 1 전부 실패 · 2 키 없음
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

API = "https://www.googleapis.com/youtube/v3"

# shortcut: 핸들·ID 하드코딩, 채널이 바뀌면 여기만 수정. 코지는 핸들 없이 seed 영상으로 해석.
CHANNELS = [
    {"name": "오늘의 리빙픽", "handle": "livingpick26"},
    {"name": "숫자로 읽는 세상", "channel_id": "UCcOqtzY0wzztS-EkhWFoeUw"},
    {"name": "코지", "seed_video": "XTvCeAiMIm0"},  # 업로드 기록(채널명 Cozy Block Lofi)의 영상 → 채널 ID 해석
]


def _get(path: str, key: str, **params) -> dict:
    q = urllib.parse.urlencode({**params, "key": key})
    try:
        with urllib.request.urlopen(f"{API}/{path}?{q}", timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        raise RuntimeError(f"HTTP {e.code} {msg}"[:200]) from None


def _num(v):
    return int(v) if v is not None and str(v).isdigit() else None


def collect_channel(ch: dict, key: str, max_videos: int) -> dict:
    out = {"name": ch["name"], "status": "미확인"}
    if ch.get("seed_video") and not ch.get("channel_id"):
        sv = _get("videos", key, part="snippet", id=ch["seed_video"]).get("items") or []
        if not sv:
            out["reason"] = "seed 영상을 API 가 찾지 못함"
            return out
        ch = {**ch, "channel_id": sv[0]["snippet"]["channelId"]}
    if ch.get("channel_id"):
        res = _get("channels", key, part="snippet,statistics,contentDetails", id=ch["channel_id"])
    elif ch.get("handle"):
        res = _get("channels", key, part="snippet,statistics,contentDetails", forHandle=ch["handle"])
    else:
        out["reason"] = "채널 핸들·ID 를 리포에서 확인하지 못함"
        return out
    items = res.get("items") or []
    if not items:
        out["reason"] = "API 가 채널을 찾지 못함(핸들/ID 확인 필요)"
        return out
    it = items[0]
    st = it.get("statistics", {})
    out.update(
        status="ok",
        channel_id=it["id"],
        title=it["snippet"].get("title"),
        subscribers=None if st.get("hiddenSubscriberCount") else _num(st.get("subscriberCount")),
        subscribers_hidden=bool(st.get("hiddenSubscriberCount")),
        total_views=_num(st.get("viewCount")),
        video_count=_num(st.get("videoCount")),
    )
    uploads = it["contentDetails"]["relatedPlaylists"]["uploads"]
    pl = _get("playlistItems", key, part="contentDetails", playlistId=uploads, maxResults=min(max_videos, 50))
    ids = [x["contentDetails"]["videoId"] for x in pl.get("items", [])]
    vids = []
    if ids:
        vr = _get("videos", key, part="snippet,statistics", id=",".join(ids))
        for v in vr.get("items", []):
            s = v.get("statistics", {})
            vids.append({
                "video_id": v["id"],
                "title": v["snippet"].get("title"),
                "published_at": v["snippet"].get("publishedAt"),
                "views": _num(s.get("viewCount")),
                "likes": _num(s.get("likeCount")),  # 숨김이면 None
                "comments": _num(s.get("commentCount")),  # 댓글 막힘이면 None
            })
    out["videos"] = vids
    return out


def oauth_scope_status() -> dict:
    """token.json 의 채널 권한만 점검(값 비출력, 갱신·재인증 안 함)."""
    p = ROOT / "secrets" / "google" / "token.json"
    if not p.exists():
        return {"token": "없음"}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"token": "읽기 실패"}
    scopes = [s.rsplit("/", 1)[-1] for s in d.get("scopes", [])]
    has_yt = any(s.startswith("youtube") for s in scopes)
    return {"token_scopes": scopes, "youtube_scope": has_yt,
            "note": "YouTube 권한 있음" if has_yt else "YouTube 권한 없음 → 비공개 지표(Analytics)는 미확인, 공개 지표만 API 키로 수집"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=15)
    ap.add_argument("--out-dir", default=str(ROOT / "downloads"))
    a = ap.parse_args(argv)

    from studio import env
    env.load_env()
    key = env.get("YOUTUBE_API_KEY")
    if not key:
        print("YOUTUBE_API_KEY 없음", file=sys.stderr)
        return 2

    now = datetime.now()
    result = {"collected_at": now.isoformat(timespec="seconds"), "source": "youtube_data_api_v3(api_key,read_only)",
              "auth": oauth_scope_status(), "channels": []}
    for ch in CHANNELS:
        try:
            result["channels"].append(collect_channel(ch, key, a.max))
        except Exception as e:  # 한 채널 실패가 전체를 막지 않게
            result["channels"].append({"name": ch["name"], "status": "미확인", "reason": str(e).replace(key, "***")})
    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"yt_api_metrics_{now:%Y%m%d}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = [c for c in result["channels"] if c["status"] == "ok"]
    for c in result["channels"]:
        print(c["name"], c["status"], c.get("subscribers"), len(c.get("videos", [])), c.get("reason", ""))
    print("saved", path)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
