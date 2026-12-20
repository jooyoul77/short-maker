"""떡상 레이더: 유튜브 쇼츠 수집(YouTube Data API v3) + 경쟁 채널 분석 + Gemini 요약. 표준 라이브러리(urllib)만 사용.

  python -m studio.radar search "주방 정리" [--refresh]
  python -m studio.radar channel @채널핸들
키는 studio/.env (YOUTUBE_API_KEY, GEMINI_API_KEY). 로그/응답에 키 원문을 절대 내보내지 않는다.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio import radar_db
from studio.core.paths import ROOT
from studio.env import get, load_env, mask

YT = "https://www.googleapis.com/youtube/v3"
GEMINI_MODEL = "gemini-3.5-flash-lite"   # 이 모델 하나만 쓴다 (오류 나도 다른 모델로 대체하지 않는다)
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
TIMEOUT = 20
CACHE_HOURS = 6
CH_TTL = 24 * 3600
STATE = ROOT / "studio" / "state"
CH_CACHE = STATE / "radar_channel_cache.json"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class RadarError(RuntimeError):
    def __init__(self, msg: str, quota: bool = False):
        super().__init__(msg)
        self.quota = quota


# ------------------------------------------------------------------ 공통
def _key(name: str, label: str) -> str:
    load_env()
    v = get(name)
    if not v:
        raise RadarError(f"{label} 없음 - studio\\.env 확인")
    return v


def _http(url: str, data: dict | None = None, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, method="POST" if data is not None else "GET",
                                 data=json.dumps(data).encode("utf-8") if data is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        msg, reason = body[:300], ""
        try:
            j = json.loads(body)
            err = j.get("error", {})
            msg = err.get("message") or msg
            reason = (err.get("errors") or [{}])[0].get("reason", "") or err.get("status", "")
        except (json.JSONDecodeError, AttributeError, IndexError):
            pass
        quota = e.code in (403, 429) and ("quota" in (reason + msg).lower() or "RESOURCE_EXHAUSTED" in reason)
        raise RadarError(f"HTTP {e.code} {reason}: {msg}".strip(), quota=quota) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RadarError(f"네트워크 오류: {e}") from None


def yt_get(path: str, **params) -> dict:
    params = {k: v for k, v in params.items() if v is not None}
    params["key"] = _key("YOUTUBE_API_KEY", "YOUTUBE_API_KEY")
    return _http(f"{YT}/{path}?{urllib.parse.urlencode(params)}")


def parse_duration(s: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", s or "")
    if not m:
        return 0
    d, h, mi, sec = (float(x) if x else 0 for x in m.groups())
    return int(d * 86400 + h * 3600 + mi * 60 + sec)


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _ch_cache() -> dict:
    try:
        return json.loads(CH_CACHE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _ch_cache_save(c: dict) -> None:
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        CH_CACHE.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def hook_from_title(title: str) -> str:
    t = re.sub(r"#\S+", "", title or "").strip()
    first = re.split(r"[\.!??!|\-–—:·]", t, maxsplit=1)[0].strip()
    h = first if 4 <= len(first) <= 24 else t[:20]
    return h.strip()


def title_keywords(title: str, n: int = 5) -> list[str]:
    words = re.findall(r"[가-힣A-Za-z0-9]{2,}", re.sub(r"#", " ", title or ""))
    seen, out = set(), []
    for w in sorted(words, key=len, reverse=True):
        if w.lower() not in seen:
            seen.add(w.lower())
            out.append(w)
    return out[:n]


def _item_from_row(r: dict) -> dict:
    raw = {}
    try:
        raw = json.loads(r.get("raw_json") or "{}")
    except json.JSONDecodeError:
        pass
    vid = r["video_id"]
    subs = r.get("subscribers") or 0
    return {"video_id": vid, "channel_id": r.get("channel_id"), "title": r.get("title"), "views": r.get("views"),
            "subscribers": subs, "viral_score": r.get("viral_score"), "outlier_score": r.get("outlier_score"),
            "duration": r.get("duration"),
            "published_at": r.get("published_at"), "url": raw.get("url") or f"https://youtu.be/{vid}",
            "thumbnail": raw.get("thumbnail") or f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg",
            "channel_title": raw.get("channel_title", ""), "hook_text": r.get("hook_text") or hook_from_title(r.get("title") or ""),
            "tags": raw.get("tags") or title_keywords(r.get("title") or ""), "keyword": raw.get("keyword"),
            "ai_summary": r.get("ai_summary"), "has_transcript": bool(r.get("transcript")),
            "multiple": round((r.get("views") or 0) / max(subs, 100), 1)}


# ------------------------------------------------------------------ Gemini
def gemini_json(prompt: str, schema: dict) -> dict:
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema, "temperature": 0.4}}
    j = _http(GEMINI_URL, body, {"x-goog-api-key": _key("GEMINI_API_KEY", "GEMINI_API_KEY")})
    try:
        txt = j["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(txt)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise RadarError(f"Gemini 응답 해석 실패: {e} / {str(j)[:200]}") from None


def _arr(desc=""):
    return {"type": "ARRAY", "items": {"type": "STRING"}, "description": desc}


def summarize_viral(keyword: str, results: list[dict]) -> dict:
    lines = [f"- {r['title']} | 조회 {r['views']:,} | 구독자 {r['subscribers']:,} | {r['viral_score']}배 | {r['duration']}초" for r in results[:20]]
    prompt = (f"유튜브 쇼츠에서 키워드 '{keyword}' 로 최근 급상승한 영상들이다(조회수÷구독자 배수가 높은 순).\n" + "\n".join(lines) +
              "\n\n이 영상들이 왜 떡상했는지 분석해 한국어로 JSON 만 답하라. 상품 판매 쇼츠를 만드는 사람에게 쓸모 있게 구체적으로.")
    schema = {"type": "OBJECT", "properties": {
        "why_trending": _arr("떡상 이유 3~5개"), "hook_formulas": _arr("훅 공식 3개"),
        "common_patterns": {"type": "STRING", "description": "공통 패턴 2~3문장"},
        "ideas_for_my_product": _arr("내 상품 쇼츠에 적용할 아이디어 3개"), "keywords": _arr("관련 키워드 5개")},
        "required": ["why_trending", "hook_formulas", "common_patterns", "ideas_for_my_product", "keywords"]}
    return gemini_json(prompt, schema)


def summarize_channel(channel_title: str, videos: list[dict], transcripts: dict) -> dict:
    lines = [f"- {v['title']} | 조회 {v['views']:,} | {v['duration']}초" for v in videos[:15]]
    tr = "\n".join(f"[{vid}] {t[:700]}" for vid, t in list(transcripts.items())[:5])
    prompt = (f"유튜브 채널 '{channel_title}' 의 조회수 상위 영상이다.\n" + "\n".join(lines) +
              ("\n\n상위 영상 자막 일부:\n" + tr if tr else "") +
              "\n\n이 채널이 잘 되는 공식을 정확히 3가지(제목/첫 3초 훅/대본 전개)로 정리해 한국어 JSON 만 답하라.")
    schema = {"type": "OBJECT", "properties": {
        "formula_title": {"type": "STRING", "description": "제목 공식 (예시 3개 포함)"},
        "formula_hook": {"type": "STRING", "description": "첫 3초 후킹 공식"},
        "formula_script": {"type": "STRING", "description": "대본 전개 공식(문제→해결→가격 등)"},
        "structure": _arr("도입/전개/마무리"), "do": _arr("따라할 것 3개"), "dont": _arr("피할 것 2개"),
        "sample_hook_lines": _arr("바로 쓸 수 있는 훅 문장 5개")},
        "required": ["formula_title", "formula_hook", "formula_script", "structure", "do", "dont", "sample_hook_lines"]}
    return gemini_json(prompt, schema)


# ------------------------------------------------------------------ 키워드 떡상 검색
def _recent_search(keyword: str) -> bool:
    cut = (datetime.now() - timedelta(hours=CACHE_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    return any(s["keyword"] == keyword and s["searched_at"] >= cut for s in radar_db.recent_searches(200))


def _channel_stats(ids: list[str]) -> dict:
    cache, out, need = _ch_cache(), {}, []
    for cid in ids:
        c = cache.get(cid)
        if c and time.time() - c.get("ts", 0) < CH_TTL:
            out[cid] = c
        else:
            need.append(cid)
    for i in range(0, len(need), 50):
        j = yt_get("channels", part="snippet,statistics", id=",".join(need[i:i + 50]), maxResults=50)
        for it in j.get("items", []):
            st = it.get("statistics", {})
            subs = 0 if st.get("hiddenSubscriberCount") else _int(st.get("subscriberCount"))
            out[it["id"]] = cache[it["id"]] = {"subs": subs, "title": it["snippet"].get("title", ""),
                                               "handle": it["snippet"].get("customUrl", ""), "ts": time.time()}
            radar_db.upsert_channel({"channel_id": it["id"], "handle": it["snippet"].get("customUrl", ""),
                                     "title": it["snippet"].get("title", ""), "subscriber_count": subs})
    if need:
        _ch_cache_save(cache)
    return out


def _channel_recent_views(cids: list[str], n: int = 12) -> dict[str, list[int]]:
    """채널별 최근 업로드 n개 조회수. 업로드 재생목록(UC→UU) + videos.list(1유닛씩). 실패한 채널은 빈 목록."""
    out: dict[str, list[int]] = {}
    for cid in cids:
        out[cid] = []
        if not cid.startswith("UC"):
            continue
        try:
            pl = yt_get("playlistItems", part="contentDetails", playlistId="UU" + cid[2:], maxResults=n)
            ids = [it["contentDetails"]["videoId"] for it in pl.get("items", []) if it.get("contentDetails", {}).get("videoId")]
            if ids:
                vs = yt_get("videos", part="statistics", id=",".join(ids[:n]), maxResults=n).get("items", [])
                out[cid] = [_int(v.get("statistics", {}).get("viewCount")) for v in vs]
        except Exception:
            out[cid] = []
    return out


def apply_outlier_scores(results: list[dict], recent: dict[str, list[int]]) -> None:
    """각 결과에 outlier_score(채널 최근 12개 중앙값 대비 배수) 를 추가한다. viral_score(구독자 배수)는 그대로 둔다."""
    for r in results:
        r["outlier_score"] = radar_db.outlier_multiple(r.get("views"), recent.get(r.get("channel_id"), []))


def search_viral(keyword: str, max_results: int = 50, published_days: int = 30, refresh: bool = False,
                 region: str | None = None, lang: str | None = None) -> dict:
    keyword = (keyword or "").strip()
    if not keyword:
        raise RadarError("키워드를 입력하세요.")
    if not refresh and _recent_search(keyword):
        rows = radar_db.top_videos(keyword=keyword, days=7, limit=max_results)
        if rows:
            res = [_item_from_row(r) for r in rows]
            return {"keyword": keyword, "cached": True, "results": res, "summary": _summary_from_rows(rows),
                    "searched_at": radar_db.now(), "warning": None}
    after = (datetime.now(timezone.utc) - timedelta(days=published_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    s = yt_get("search", part="snippet", type="video", videoDuration="short", maxResults=min(50, max_results),
               q=keyword, order="viewCount", publishedAfter=after, regionCode=region or "KR", relevanceLanguage=lang or "ko")
    ids = [it["id"]["videoId"] for it in s.get("items", []) if it.get("id", {}).get("videoId")]
    vids = []
    if ids:
        vids = yt_get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[:50]), maxResults=50).get("items", [])
    vids = [v for v in vids if 0 < parse_duration(v["contentDetails"].get("duration", "")) <= 60]
    chs = _channel_stats(sorted({v["snippet"]["channelId"] for v in vids})) if vids else {}
    results = []
    for v in vids:
        sn, st = v["snippet"], v.get("statistics", {})
        cid = sn["channelId"]
        views, subs = _int(st.get("viewCount")), chs.get(cid, {}).get("subs", 0)
        thumbs = sn.get("thumbnails", {})
        thumb = (thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")
        results.append({"video_id": v["id"], "channel_id": cid, "title": sn.get("title", ""), "views": views,
                        "subscribers": subs, "viral_score": round(views / max(subs, 100), 2),
                        "duration": parse_duration(v["contentDetails"]["duration"]), "published_at": sn.get("publishedAt", ""),
                        "url": f"https://youtu.be/{v['id']}", "thumbnail": thumb, "channel_title": sn.get("channelTitle", ""),
                        "hook_text": hook_from_title(sn.get("title", "")), "tags": title_keywords(sn.get("title", "")),
                        "keyword": keyword, "multiple": round(views / max(subs, 100), 1)})
    results.sort(key=lambda r: r["viral_score"], reverse=True)
    results = results[:50]
    apply_outlier_scores(results, _channel_recent_views(sorted({r["channel_id"] for r in results})))
    summary, warning = None, None
    if results:
        try:
            summary = summarize_viral(keyword, results)
        except RadarError as e:
            warning = f"AI 요약 실패({GEMINI_MODEL}): {e}"
    one = (summary or {}).get("common_patterns", "")
    for i, r in enumerate(results):
        raw = {"keyword": keyword, "search": True, "url": r["url"], "thumbnail": r["thumbnail"],
               "channel_title": r["channel_title"], "tags": r["tags"]}
        if i < 20 and one:
            r["ai_summary"] = one.split(". ")[0][:160]
        radar_db.upsert_video({**{k: r.get(k) for k in ("video_id", "channel_id", "title", "views", "subscribers",
                                                        "viral_score", "duration", "published_at", "hook_text", "ai_summary",
                                                        "outlier_score")},
                               "raw_json": raw})
    if summary:
        _save_summary(keyword, summary)
    radar_db.log_search(keyword, len(results))
    radar_db.maybe_auto_backup()
    return {"keyword": keyword, "cached": False, "results": results, "summary": summary,
            "searched_at": radar_db.now(), "warning": warning}


def _save_summary(keyword: str, summary: dict) -> None:
    try:
        d = STATE / "radar_summaries.json"
        STATE.mkdir(parents=True, exist_ok=True)
        cur = json.loads(d.read_text(encoding="utf-8")) if d.exists() else {}
        cur[keyword] = {"summary": summary, "at": radar_db.now()}
        d.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        pass


def saved_summary(keyword: str | None) -> dict | None:
    try:
        return json.loads((STATE / "radar_summaries.json").read_text(encoding="utf-8")).get(keyword or "", {}).get("summary")
    except (OSError, json.JSONDecodeError):
        return None


def _summary_from_rows(rows) -> dict | None:
    kw = None
    for r in rows:
        try:
            kw = json.loads(r.get("raw_json") or "{}").get("keyword")
        except json.JSONDecodeError:
            kw = None
        if kw:
            break
    return saved_summary(kw)


def history(keyword: str | None = None, limit: int = 50) -> dict:
    rows = radar_db.top_videos(keyword=keyword or None, limit=limit)
    return {"results": [_item_from_row(r) for r in rows], "searches": radar_db.recent_searches(20),
            "summary": saved_summary(keyword) if keyword else None}


# ------------------------------------------------------------------ 채널 분석
def resolve_channel(s: str) -> dict:
    s = (s or "").strip()
    if not s:
        raise RadarError("채널 URL/핸들을 입력하세요.")
    m = re.search(r"(UC[\w-]{20,})", s)
    if m:
        j = yt_get("channels", part="snippet,statistics", id=m.group(1))
    else:
        h = re.search(r"youtube\.com/@([^/?#\s]+)", s) or re.fullmatch(r"@?([^/?#\s]+)", s)
        handle = "@" + urllib.parse.unquote(h.group(1)).lstrip("@") if h else s
        j = yt_get("channels", part="snippet,statistics", forHandle=handle)
        if not j.get("items"):
            q = yt_get("search", part="snippet", type="channel", q=handle.lstrip("@"), maxResults=1)
            cid = (q.get("items") or [{}])[0].get("snippet", {}).get("channelId") or (q.get("items") or [{}])[0].get("id", {}).get("channelId")
            if cid:
                j = yt_get("channels", part="snippet,statistics", id=cid)
    if not j.get("items"):
        raise RadarError(f"채널을 찾지 못했습니다: {s}")
    it = j["items"][0]
    st = it.get("statistics", {})
    return {"channel_id": it["id"], "title": it["snippet"].get("title", ""), "handle": it["snippet"].get("customUrl", ""),
            "subscriber_count": 0 if st.get("hiddenSubscriberCount") else _int(st.get("subscriberCount")),
            "video_count": _int(st.get("videoCount")), "view_count": _int(st.get("viewCount"))}


def _upload_ids(cid: str, limit: int) -> list[str]:
    try:
        j = yt_get("playlistItems", part="snippet,contentDetails", maxResults=min(50, limit), playlistId="UU" + cid[2:])
        ids = [i["contentDetails"]["videoId"] for i in j.get("items", [])]
        if ids:
            return ids
    except RadarError:
        pass
    j = yt_get("search", part="snippet", channelId=cid, order="date", type="video", maxResults=min(50, limit))
    return [i["id"]["videoId"] for i in j.get("items", []) if i.get("id", {}).get("videoId")]


def vtt_to_text(vtt: str, limit: int = 2000) -> str:
    out, last = [], ""
    for ln in vtt.splitlines():
        ln = ln.strip()
        if not ln or ln.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or "-->" in ln or re.fullmatch(r"\d+", ln):
            continue
        ln = re.sub(r"<[^>]+>", "", ln).strip()
        if ln and ln != last:
            out.append(ln)
            last = ln
    return " ".join(out)[:limit]


def fetch_transcript(video_id: str) -> str:
    cmd = [sys.executable, "-m", "yt_dlp"]
    if not _has_ytdlp():
        exe = shutil.which("yt-dlp")
        if not exe:
            return ""
        cmd = [exe]
    with tempfile.TemporaryDirectory() as td:
        try:
            subprocess.run(cmd + ["--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "ko.*,en.*",
                                  "--sub-format", "vtt", "-o", str(Path(td) / "%(id)s.%(ext)s"),
                                  f"https://www.youtube.com/watch?v={video_id}"],
                           capture_output=True, timeout=90, creationflags=NOWIN)
        except Exception:
            return ""
        fs = sorted(Path(td).glob(f"{video_id}*.vtt"), key=lambda f: (".ko" not in f.name, f.name))
        return vtt_to_text(fs[0].read_text(encoding="utf-8", errors="replace")) if fs else ""


def _has_ytdlp() -> bool:
    try:
        import yt_dlp  # noqa: F401
        return True
    except ImportError:
        return False


def analyze_channel(url_or_handle: str, limit: int = 30) -> dict:
    ch = resolve_channel(url_or_handle)
    ids = _upload_ids(ch["channel_id"], limit)
    items = yt_get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[:50]), maxResults=50).get("items", []) if ids else []
    videos = []
    for v in items:
        sn, st = v["snippet"], v.get("statistics", {})
        dur = parse_duration(v["contentDetails"].get("duration", ""))
        thumbs = sn.get("thumbnails", {})
        videos.append({"video_id": v["id"], "channel_id": ch["channel_id"], "title": sn.get("title", ""),
                       "views": _int(st.get("viewCount")), "likes": _int(st.get("likeCount")),
                       "comments": _int(st.get("commentCount")), "duration": dur, "is_short": 0 < dur <= 60,
                       "published_at": sn.get("publishedAt", ""), "url": f"https://youtu.be/{v['id']}",
                       "thumbnail": (thumbs.get("medium") or thumbs.get("default") or {}).get("url", ""),
                       "hook_text": hook_from_title(sn.get("title", "")), "has_transcript": False})
    videos.sort(key=lambda v: v["views"], reverse=True)
    videos = videos[:limit]
    transcripts = {}
    for v in videos[:5]:
        t = fetch_transcript(v["video_id"])
        if t:
            transcripts[v["video_id"]] = t
            v["has_transcript"] = True
    summary, warning = None, None
    try:
        summary = summarize_channel(ch["title"], videos, transcripts)
    except RadarError as e:
        warning = f"AI 요약 실패({GEMINI_MODEL}): {e}"
    radar_db.upsert_channel({"channel_id": ch["channel_id"], "handle": ch["handle"], "title": ch["title"],
                             "subscriber_count": ch["subscriber_count"],
                             "formula_summary": json.dumps(summary, ensure_ascii=False) if summary else None})
    for v in videos:
        radar_db.upsert_video({"video_id": v["video_id"], "channel_id": v["channel_id"], "title": v["title"], "views": v["views"],
                               "subscribers": ch["subscriber_count"], "viral_score": round(v["views"] / max(ch["subscriber_count"], 100), 2),
                               "duration": v["duration"], "published_at": v["published_at"], "hook_text": v["hook_text"],
                               "transcript": transcripts.get(v["video_id"], ""),
                               "raw_json": {"channel": True, "url": v["url"], "thumbnail": v["thumbnail"], "channel_title": ch["title"],
                                            "likes": v["likes"], "comments": v["comments"], "is_short": v["is_short"]}})
    radar_db.maybe_auto_backup()
    return {"channel": ch, "videos": videos, "summary": summary, "warning": warning}


def channel_saved(channel_id: str) -> dict | None:
    d = radar_db.channel_detail(channel_id)
    if not d:
        return None
    try:
        summary = json.loads(d.get("formula_summary") or "null")
    except json.JSONDecodeError:
        summary = None
    vids = []
    for r in radar_db.channel_videos(channel_id, 30):
        it = _item_from_row(r)
        try:
            raw = json.loads(r.get("raw_json") or "{}")
        except json.JSONDecodeError:
            raw = {}
        it.update({"likes": raw.get("likes"), "comments": raw.get("comments"), "is_short": 0 < (r.get("duration") or 0) <= 60})
        vids.append(it)
    ch = {"channel_id": channel_id, "title": d.get("title"), "handle": d.get("handle"), "subscriber_count": d.get("subscriber_count")}
    return {"channel": ch, "videos": vids, "summary": summary, "analyzed_at": d.get("analyzed_at")}


def status() -> dict:
    load_env()
    return {"youtube_key": bool(get("YOUTUBE_API_KEY")), "gemini_key": bool(get("GEMINI_API_KEY")),
            "gemini_model": GEMINI_MODEL, **radar_db.stats()}


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    a = argv if argv is not None else sys.argv[1:]
    if len(a) < 2 or a[0] not in ("search", "channel"):
        print("사용법: python -m studio.radar search <키워드> [--refresh] | channel <URL|@핸들>")
        return 2
    load_env()
    print(f"YT {mask(get('YOUTUBE_API_KEY'))} / GEMINI {mask(get('GEMINI_API_KEY'))} / model {GEMINI_MODEL}")
    try:
        if a[0] == "search":
            r = search_viral(a[1], refresh="--refresh" in a)
            print(f"검색 '{r['keyword']}' cached={r['cached']} 결과 {len(r['results'])}건 warning={r['warning']}")
            for x in r["results"][:5]:
                print(f"  {x['viral_score']:>7} 배 | 조회 {x['views']:,} | 구독 {x['subscribers']:,} | {x['title'][:40]}")
            print("요약:", json.dumps(r["summary"], ensure_ascii=False)[:300] if r["summary"] else None)
        else:
            r = analyze_channel(a[1])
            print(f"채널 {r['channel']['title']} 구독자 {r['channel']['subscriber_count']:,} 영상 {len(r['videos'])}건 "
                  f"자막 {sum(v['has_transcript'] for v in r['videos'])}건 warning={r['warning']}")
            print("공식:", json.dumps(r["summary"], ensure_ascii=False)[:300] if r["summary"] else None)
    except RadarError as e:
        print("[오류]", e)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
