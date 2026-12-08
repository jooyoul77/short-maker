"""#127 유튜브 3채널 원본 수치 수집 (0토큰 · 표준 라이브러리만).

`오늘의 리빙픽` / `숫자로 읽는 세상` / `코지 블록 로파이` 의 구독자·영상별 조회수를
해석 없이 숫자 그대로 `data/raw/YYYY-MM-DD_youtube.json` 에 적는다.
렌더·업로드·다운로드·GPU 작업은 하지 않는다(영상 파일을 받지 않는다).

  python scripts/youtube_raw.py                 # 오늘 날짜
  python scripts/youtube_raw.py --date 2026-12-09
  python scripts/youtube_raw.py --deep 50       # yt-dlp 가 있으면 채널 영상 목록을 50개까지 (기본 0=끔)
  python scripts/youtube_raw.py --dry-run       # 파일 안 쓰고 결과만 출력

수집 경로
  1) 공개 RSS  https://www.youtube.com/feeds/videos.xml?channel_id=...  (최근 15편 조회수·좋아요)
  2) 채널 페이지 HTML  구독자·총 조회수·영상 수 (로그인 불필요)
  3) (선택) yt-dlp --flat-playlist --dump-single-json  채널 영상 전체 조회수 (설치돼 있을 때만)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"

TIMEOUT = 20
DEEP_TIMEOUT = 180

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
CHANNEL_URL = "https://www.youtube.com/channel/{cid}/about"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}

# 채널 ID 는 2026-12-03 개설 시 확인한 값. 채널 이름이 바뀌어도 ID 는 그대로 쓴다.
CHANNELS = [
    {"key": "livingpick", "name": "오늘의 리빙픽", "handle": "@livingpick26",
     "channel_id": "UC3FirbtQjab49o2IB7sF5DQ"},
    {"key": "stats", "name": "숫자로 읽는 세상", "handle": "@숫자로_읽는_세상",
     "channel_id": "UCcOqtzY0wzztS-EkhWFoeUw"},
    {"key": "cozy", "name": "코지 블록 로파이", "handle": "@CozyBlockLofi",
     "channel_id": "UCRaYT7OFnk_NmguqaiYMqTQ"},
]

SUB_RE = re.compile(r'"subscriberCountText":"([^"]+)"')
SUB_FALLBACK_RE = re.compile(r'"content":"([^"]*?(?:구독자|subscribers?)[^"]*?)"')
VIEW_RE = re.compile(r'"viewCountText":"([^"]+)"')
VIDCOUNT_RE = re.compile(r'"content":"(?:동영상|영상)\s*([\d,]+)\s*개"')
VIDCOUNT_ALT_RE = re.compile(r'"videoCountText":"(?:동영상|영상|videos?)?\s*([\d,]+)')
JOINED_RE = re.compile(r'"joinedDateText":\{"content":"([^"]+)"')


def log(msg: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def num(text) -> int | None:
    """'1,206' · '구독자 2명' · '1.2천명' · '3.4만' → 정수. 못 읽으면 None."""
    if text is None:
        return None
    s = str(text)
    m = re.search(r"([\d][\d,\.]*)\s*(억|만|천)?", s)
    if not m:
        return None
    raw = m.group(1).replace(",", "")
    try:
        val = float(raw)
    except ValueError:
        return None
    unit = m.group(2)
    if unit == "천":
        val *= 1000
    elif unit == "만":
        val *= 10000
    elif unit == "억":
        val *= 100000000
    return int(round(val))


def http_get(url: str, lang: str = "ko-KR,ko;q=0.9,en;q=0.8") -> tuple[bytes, str | None]:
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": lang,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            return res.read(), None
    except urllib.error.HTTPError as e:
        return b"", f"HTTP {e.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return b"", f"{type(e).__name__}: {e}"


def parse_rss(cid: str) -> tuple[list[dict], str | None]:
    body, err = http_get(RSS_URL.format(cid=cid), lang="en-US,en;q=0.9")
    if err:
        return [], f"RSS {err}"
    if not body:
        return [], "RSS 빈 응답"
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        return [], f"RSS XML 해석 실패: {e}"
    videos: list[dict] = []
    for entry in root.findall("a:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS)
        if not vid:
            continue
        link_el = entry.find("a:link", NS)
        href = (link_el.get("href") if link_el is not None else "") or ""
        views_txt = None
        likes_txt = None
        # media:community 안에 starRating·statistics 가 들어 있다(2026-12 확인)
        for el in entry.iter():
            if el.tag.endswith("}statistics"):
                views_txt = el.get("views")
            elif el.tag.endswith("}starRating"):
                likes_txt = el.get("count")
        videos.append({
            "video_id": vid,
            "title": entry.findtext("a:title", default="", namespaces=NS),
            "published": entry.findtext("a:published", default="", namespaces=NS),
            "views": num(views_txt),
            "likes": num(likes_txt),
            "kind": "short" if "/shorts/" in href else "video",
            "url": f"https://www.youtube.com/shorts/{vid}" if "/shorts/" in href
                   else f"https://www.youtube.com/watch?v={vid}",
            "source": "rss",
        })
    return videos, None


def parse_channel(cid: str) -> tuple[dict, str | None]:
    body, err = http_get(CHANNEL_URL.format(cid=cid))
    if err:
        return {}, f"채널 페이지 {err}"
    if not body:
        return {}, "채널 페이지 빈 응답"
    html = body.decode("utf-8", "replace")
    out: dict = {}
    m = SUB_RE.search(html) or SUB_FALLBACK_RE.search(html)
    if m:
        out["subscriber_text"] = m.group(1)
        out["subscribers"] = num(m.group(1))
    m = VIEW_RE.search(html)
    if m:
        out["total_view_text"] = m.group(1)
        out["total_views"] = num(m.group(1))
    m = VIDCOUNT_RE.search(html) or VIDCOUNT_ALT_RE.search(html)
    if m:
        out["video_count"] = num(m.group(1))
    m = JOINED_RE.search(html)
    if m:
        out["joined"] = m.group(1)
    if not out.get("subscribers"):
        return out, "구독자 수를 찾지 못함(페이지 구조 변경 의심)"
    return out, None


def ytdlp_path() -> str | None:
    return shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")


def deep_videos(cid: str, limit: int) -> tuple[list[dict], str | None]:
    """yt-dlp 가 설치돼 있을 때만. 없으면 조용히 건너뛴다(설치 금지)."""
    exe = ytdlp_path()
    if not exe:
        return [], "yt-dlp 없음(선택 사항 — RSS 15편만 기록)"
    cmd = [exe, "--flat-playlist", "--dump-single-json", "--playlist-end", str(limit),
           "--no-warnings", "--ignore-errors", f"https://www.youtube.com/channel/{cid}/videos"]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=DEEP_TIMEOUT)
    except subprocess.TimeoutExpired:
        return [], f"yt-dlp {DEEP_TIMEOUT}초 초과"
    except Exception as e:  # noqa: BLE001
        return [], f"yt-dlp 실행 실패: {type(e).__name__}: {e}"
    raw = r.stdout or b""
    for enc in ("utf-8", "cp949"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", "replace")
    try:
        data = json.loads(text)
    except ValueError:
        err = (r.stderr or b"").decode("utf-8", "replace")[:200]
        return [], f"yt-dlp JSON 해석 실패: {err or '출력 없음'}"
    out = []
    for e in data.get("entries") or []:
        vid = e.get("id")
        if not vid:
            continue
        out.append({
            "video_id": vid,
            "title": e.get("title") or "",
            "published": "",
            "views": e.get("view_count"),
            "likes": None,
            "kind": "short" if (e.get("url") or "").find("shorts") >= 0 else "video",
            "url": f"https://www.youtube.com/watch?v={vid}",
            "source": "yt-dlp",
        })
    return out, None


def load_prev(day: date) -> tuple[dict | None, str | None]:
    """가장 최근의 이전 *_youtube.json (최대 7일 전까지). 조회수 증감 계산용."""
    for back in range(1, 8):
        d = date.fromordinal(day.toordinal() - back)
        p = RAW_DIR / f"{d.isoformat()}_youtube.json"
        if p.is_file():
            try:
                return json.loads(p.read_text(encoding="utf-8")), d.isoformat()
            except (OSError, ValueError):
                continue
    return None, None


def add_deltas(channels: list[dict], prev: dict | None, prev_day: str | None) -> None:
    if not prev:
        return
    before: dict[str, int] = {}
    for ch in prev.get("channels") or []:
        for v in ch.get("videos") or []:
            if v.get("views") is not None:
                before[v.get("video_id")] = v["views"]
    for ch in channels:
        for v in ch.get("videos") or []:
            old = before.get(v.get("video_id"))
            if old is not None and v.get("views") is not None:
                v["views_delta"] = v["views"] - old
                v["views_delta_from"] = prev_day


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="유튜브 3채널 원본 수치 수집 (#127)")
    ap.add_argument("--date", default=date.today().isoformat(), help="YYYY-MM-DD (기본 오늘)")
    ap.add_argument("--deep", type=int, default=0, help="yt-dlp 로 채널 영상 목록 N개까지 (0=끔)")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 결과만 출력")
    a = ap.parse_args()
    try:
        day = date.fromisoformat(a.date)
    except ValueError:
        print(f"날짜 형식 오류: {a.date} (YYYY-MM-DD)", file=sys.stderr)
        return 2

    log(f"유튜브 수집 시작: {day} · 채널 {len(CHANNELS)}개 · deep {a.deep}")
    errors: list[str] = []
    if a.deep > 0 and not ytdlp_path():
        errors.append("yt-dlp 없음 — --deep 무시하고 RSS 15편만 기록")
        log("yt-dlp 없음: --deep 무시(RSS 만 기록)")
        a.deep = 0
    channels: list[dict] = []
    for ch in CHANNELS:
        info: dict = dict(ch)
        info["rss_ok"] = True
        videos, err = parse_rss(ch["channel_id"])
        if err:
            info["rss_ok"] = False
            errors.append(f"{ch['name']}: {err}")
        info["rss_error"] = err
        page, perr = parse_channel(ch["channel_id"])
        info.update(page)
        if perr:
            errors.append(f"{ch['name']}: {perr}")
        info["page_error"] = perr
        if a.deep > 0:
            more, derr = deep_videos(ch["channel_id"], a.deep)
            info["deep_ok"] = bool(more)
            info["deep_error"] = derr
            if derr and more == []:
                errors.append(f"{ch['name']}: {derr}")
            seen = {v["video_id"] for v in videos}
            for v in more:
                if v["video_id"] not in seen:
                    videos.append(v)
        videos.sort(key=lambda v: (v.get("published") or "", v.get("views") or 0), reverse=True)
        info["videos"] = videos
        info["videos_count"] = len(videos)
        info["videos_today"] = sum(1 for v in videos if (v.get("published") or "")[:10] == day.isoformat())
        channels.append(info)
        log(f"  {ch['name']}: 구독자 {info.get('subscribers') if info.get('subscribers') is not None else '?'}"
            f" ({info.get('subscriber_text') or '?'}) · 영상 {len(videos)}편"
            + (f" · RSS 실패({err})" if err else ""))

    prev, prev_day = load_prev(day)
    add_deltas(channels, prev, prev_day)

    payload = {
        "schema": 1,
        "date": day.isoformat(),
        "collected_at": datetime.now().isoformat(timespec="seconds"),
        "host": os.environ.get("COMPUTERNAME") or os.environ.get("HOSTNAME") or "",
        "source": {
            "rss": True,
            "channel_page": True,
            "deep": a.deep,
            "deep_note": "yt-dlp --flat-playlist (설치된 경우에만)",
        },
        "delta_from": prev_day,
        "channels": channels,
        "errors": errors,
        "note": "조회수·구독자 원본 수치만. 해석·추정 없음. 영상 파일은 받지 않는다.",
    }

    out_path = RAW_DIR / f"{day.isoformat()}_youtube.json"
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if a.dry_run:
        log("dry-run: 파일을 쓰지 않습니다")
        print(text[:2000])
        return 0
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = out_path.with_name(out_path.name + ".part")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, out_path)
    except OSError as e:
        print(f"저장 실패: {e}", file=sys.stderr)
        return 1
    log(f"저장: {out_path}")
    if errors:
        log(f"경고 {len(errors)}건: " + " / ".join(errors[:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
