"""해외경제 롱폼 레이더(8~30분): `config/radar_targets.json` 의 `longform` 블록을 읽어
YouTube Data API v3 로 8~30분 롱폼만 수집하고, 별도 DB 에 쌓은 뒤 md 리포트를 쓴다.

  python -m studio.longform_radar --list                 # 계획·예상 units
  python -m studio.longform_radar --dry-run              # API·DB 쓰기 0회
  python -m studio.longform_radar                        # 수집 + 리포트
  python -m studio.longform_radar --only "엔저 환율 전망" --force
  python -m studio.longform_radar --report               # DB 만으로 리포트 재생성(네트워크 0)
  python -m studio.longform_radar --selftest             # 네트워크 0 자체 테스트

쇼츠 레이더(`studio/radar_batch.py`, `videoDuration="short"`)와 완전히 분리한다.
  - 검색: `videoDuration=medium`(4~20분) + `long`(20분+) 2회 -> 키워드당 200 units
  - 필터: 8~30분(`min_seconds`~`max_seconds`) 밖은 버린다(#384 리포 보고 6장)
  - DB: `data/longform_radar.db` (쇼츠 `data/viral_radar.db` 는 건드리지 않는다)
  - 쿼터: `studio/state/radar_quota.json` 을 쇼츠 레이더와 공유(하루 10,000 units 안전선)
  - 리포트: `out/longform_latest.md` + `data/longform/latest.json`
종료코드: 0=성공/건너뜀, 1=일부 실패, 2=설정·인자 오류.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from studio import radar, radar_batch
from studio.core.paths import ROOT

TARGETS = ROOT / "config" / "radar_targets.json"
CATEGORIES = ROOT / "config" / "ref_categories.json"
OUT = ROOT / "out" / "longform_latest.md"
JSON_OUT = ROOT / "data" / "longform" / "latest.json"
LOG = ROOT / "output" / "longform" / "radar.log"
STATE = ROOT / "studio" / "state"
DAILY = STATE / "longform_daily.json"
CH_CACHE = STATE / "longform_channel_cache.json"
DB = ROOT / "data" / "longform_radar.db"
CH_TTL = 24 * 3600

DEFAULTS = {
    "published_days": 190,
    "min_seconds": 480,
    "max_seconds": 1800,
    "durations": ["medium", "long"],
    "per_keyword": 25,
    "per_channel": 20,
    "max_keywords": 15,
    "min_views": 10000,
    "max_units_per_run": 3600,
    "min_interval_hours": 20,
    "top_n_report": 15,
    "channels_enabled": True,
}
LANGUAGES = {"ko": "한국어", "en": "영어", "ja": "일본어"}
CRISIS_WORDS = ("위기", "붕괴", "폭락", "몰락", "망하", "최악", "버블", "부도", "추락", "공포",
                "危機", "崩壊", "暴落", "破綻", "倒産", "急落",
                "crisis", "collaps", "crash", "bubble", "default", "meltdown", "plunge", "worst")
WHY_WORDS = ("왜", "진짜", "정체", "이유", "why", "what's wrong", "how", "なぜ", "本当")

SCHEMA = """
CREATE TABLE IF NOT EXISTS longform_videos(
  video_id TEXT PRIMARY KEY, keyword TEXT, keywords_json TEXT, region TEXT, lang TEXT,
  title TEXT, channel_id TEXT, channel_title TEXT, views INTEGER, subscribers INTEGER,
  viral_score REAL, duration INTEGER, bucket TEXT, published_at TEXT, url TEXT, thumbnail TEXT,
  source TEXT, raw_json TEXT, first_seen TEXT, last_seen TEXT);
CREATE TABLE IF NOT EXISTS longform_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, status TEXT, keywords INTEGER, channels INTEGER,
  found INTEGER, fresh INTEGER, units INTEGER, seconds INTEGER, note TEXT);
CREATE INDEX IF NOT EXISTS ix_lf_score ON longform_videos(viral_score);
CREATE INDEX IF NOT EXISTS ix_lf_keyword ON longform_videos(keyword);
CREATE INDEX IF NOT EXISTS ix_lf_lang ON longform_videos(lang);
"""


# ------------------------------------------------------------------ 출력 (pythonw 안전)
def _say(msg: str, fh=None) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    if sys.stdout is not None:
        try:
            print(line, flush=True)
        except Exception:
            pass
    if fh is not None:
        try:
            fh.write(line + "\n")
            fh.flush()
        except Exception:
            pass


# ------------------------------------------------------------------ 설정
def load_targets(path: Path | None = None) -> tuple[dict | None, str]:
    """config/radar_targets.json 의 longform 블록. 없거나 깨졌으면 (None, 사유) — 예외로 죽지 않는다."""
    p = Path(path) if path else TARGETS
    try:
        data = json.loads(Path(p).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, "config 없음"
    except (OSError, ValueError, TypeError) as e:
        return None, f"config 읽기 실패({type(e).__name__})"
    block = data.get("longform") if isinstance(data, dict) else None
    if not isinstance(block, dict):
        return None, "longform 블록 없음"
    keywords, seen = [], set()
    for item in block.get("keywords") or []:
        if isinstance(item, str):
            item = {"keyword": item}
        if not isinstance(item, dict):
            continue
        kw = " ".join(str(item.get("keyword") or "").split())
        if not kw or kw.lower() in seen:
            continue
        seen.add(kw.lower())
        keywords.append({"keyword": kw, "region": item.get("region") or "KR", "lang": item.get("lang") or "ko"})
    channels = []
    for item in block.get("channels") or []:
        if isinstance(item, str):
            item = {"url": item}
        if not isinstance(item, dict):
            continue
        url = " ".join(str(item.get("url") or "").split())
        if url:
            channels.append({"url": url, "label": str(item.get("label") or "")})
    opts = dict(DEFAULTS)
    for key, value in (block.get("options") or {}).items():
        if key in DEFAULTS and value is not None:
            opts[key] = value
    return {"keywords": keywords, "channels": channels, "options": opts}, ""


def _opt_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def build_plan(cfg: dict | None, *, only: str | None = None, max_keywords=None, per_keyword=None,
               days=None, no_channels=False) -> dict:
    cfg = cfg or {}
    opts = dict(DEFAULTS)
    for key, value in (cfg.get("options") or {}).items():
        if key in DEFAULTS and value is not None:
            opts[key] = value
    if max_keywords is not None:
        opts["max_keywords"] = int(max_keywords)
    if per_keyword is not None:
        opts["per_keyword"] = int(per_keyword)
    if days is not None:
        opts["published_days"] = int(days)
    kws = list(cfg.get("keywords") or [])
    if only:
        want = " ".join(only.lower().split())
        hit = [k for k in kws if " ".join(k["keyword"].lower().split()) == want]
        kws = hit or [{"keyword": " ".join(only.split()), "region": "KR", "lang": "ko"}]
    kws = kws[: max(0, _opt_int(opts["max_keywords"], 15))]
    channels = [] if (no_channels or not opts.get("channels_enabled", True)) else list(cfg.get("channels") or [])
    searches = len(kws) * max(1, len(opts["durations"] or ["medium", "long"]))
    est = searches * 100 + len(kws) * 2 + len(channels) * 3
    return {"keywords": kws, "channels": channels, "options": opts, "est_units": est}


def describe(plan: dict, note: str, q: dict, daily: dict) -> list[str]:
    o = plan["options"]
    lines = [f"롱폼 레이더: 키워드 {len(plan['keywords'])}개 · 채널 {len(plan['channels'])}개 · 예상 {plan['est_units']} units"
             + (f" · {note}" if note else "")]
    for k in plan["keywords"]:
        lines.append(f"  키워드: {k['keyword']} [{k['region']}/{k['lang']}]")
    for c in plan["channels"]:
        lines.append(f"  채널: {c['url']}" + (f"  ({c['label']})" if c["label"] else ""))
    lines.append(f"옵션: 기간 {o['published_days']}일 · 길이 {o['min_seconds']}~{o['max_seconds']}초 · "
                 f"검색 {o['durations']} · 키워드당 {o['per_keyword']}건 · 최소 조회 {_opt_int(o['min_views'], 0):,} · "
                 f"실행 상한 {o['max_units_per_run']} units · 간격 {o['min_interval_hours']}시간")
    lines.append(f"오늘 사용 units: {q.get('units', 0)} (안전선 {radar_batch.SAFE_LIMIT}) · "
                 f"마지막 실행: {daily.get('last_run', '기록 없음')} ({daily.get('status', '-')})")
    return lines


# ------------------------------------------------------------------ DB
def db_path(path=None) -> Path:
    if path:
        return Path(path)
    return Path(os.environ["LONG_RADAR_DB"]) if os.environ.get("LONG_RADAR_DB") else DB


def connect(path=None) -> sqlite3.Connection:
    p = db_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=30)
    con.row_factory = sqlite3.Row
    return con


def init_db(path=None) -> None:
    con = connect(path)
    try:
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()


def upsert_video(rec: dict, path=None) -> bool:
    """저장하고 '처음 본 영상'이면 True. first_seen 은 최초 수집 시각을 유지한다."""
    vid = str(rec.get("video_id") or "")
    if not vid:
        raise ValueError("video_id 가 필요합니다")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    row = {c: rec.get(c) for c in ("video_id", "keyword", "region", "lang", "title", "channel_id", "channel_title",
                                   "views", "subscribers", "viral_score", "duration", "bucket", "published_at",
                                   "url", "thumbnail", "source")}
    row["keywords_json"] = json.dumps(rec.get("keywords") or ([rec["keyword"]] if rec.get("keyword") else []),
                                      ensure_ascii=False)
    row["raw_json"] = json.dumps(rec.get("raw") or {}, ensure_ascii=False)
    con = connect(path)
    try:
        con.executescript(SCHEMA)
        exists = con.execute("SELECT 1 FROM longform_videos WHERE video_id=?", (vid,)).fetchone()
        if exists:
            con.execute(
                """UPDATE longform_videos SET views=:views, subscribers=:subscribers, viral_score=:viral_score,
                     title=:title, keywords_json=:keywords_json, last_seen=:last_seen WHERE video_id=:video_id""",
                {**row, "last_seen": now})
        else:
            con.execute(
                """INSERT INTO longform_videos(video_id,keyword,keywords_json,region,lang,title,channel_id,channel_title,
                     views,subscribers,viral_score,duration,bucket,published_at,url,thumbnail,source,raw_json,first_seen,last_seen)
                   VALUES(:video_id,:keyword,:keywords_json,:region,:lang,:title,:channel_id,:channel_title,
                     :views,:subscribers,:viral_score,:duration,:bucket,:published_at,:url,:thumbnail,:source,:raw_json,:first_seen,:last_seen)""",
                {**row, "first_seen": now, "last_seen": now})
        con.commit()
        return not bool(exists)
    finally:
        con.close()


def top_videos(limit: int = 50, days=None, lang=None, keyword=None, path=None) -> list[dict]:
    sql, args = "SELECT * FROM longform_videos WHERE 1=1", []
    if lang:
        sql += " AND lang=?"
        args.append(lang)
    if keyword:
        sql += " AND keyword=?"
        args.append(keyword)
    if days:
        sql += " AND last_seen >= ?"
        args.append((datetime.now() - timedelta(days=int(days))).strftime("%Y-%m-%d %H:%M:%S"))
    sql += " ORDER BY viral_score DESC, views DESC LIMIT ?"
    args.append(int(limit))
    con = connect(path)
    try:
        con.executescript(SCHEMA)
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def stats(path=None) -> dict:
    p = db_path(path)
    con = connect(path)
    try:
        con.executescript(SCHEMA)
        total = con.execute("SELECT COUNT(*) FROM longform_videos").fetchone()[0]
        fresh = con.execute("SELECT COUNT(*) FROM longform_videos WHERE first_seen >= ?",
                            ((datetime.now() - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S"),)).fetchone()[0]
        runs = con.execute("SELECT COUNT(*) FROM longform_runs").fetchone()[0]
        by_lang = {r[0]: r[1] for r in con.execute("SELECT lang, COUNT(*) FROM longform_videos GROUP BY lang")}
    finally:
        con.close()
    return {"videos": total, "fresh_24h": fresh, "runs": runs, "by_lang": by_lang,
            "db": str(p), "size_kb": round(p.stat().st_size / 1024, 1) if p.exists() else 0}


def log_run(rec: dict, path=None) -> None:
    con = connect(path)
    try:
        con.executescript(SCHEMA)
        con.execute(
            """INSERT INTO longform_runs(at,status,keywords,channels,found,fresh,units,seconds,note)
               VALUES(:at,:status,:keywords,:channels,:found,:fresh,:units,:seconds,:note)""", rec)
        con.commit()
    finally:
        con.close()


# ------------------------------------------------------------------ 수집
def _after(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=max(1, int(days)))).strftime("%Y-%m-%dT%H:%M:%SZ")


def in_window(seconds: int, opts: dict) -> bool:
    lo, hi = _opt_int(opts.get("min_seconds"), DEFAULTS["min_seconds"]), _opt_int(opts.get("max_seconds"), DEFAULTS["max_seconds"])
    return bool(seconds) and lo <= seconds <= hi


def bucket_of(seconds: int) -> str:
    if seconds < 780:
        return "8~13분"
    if seconds < 1200:
        return "13~20분"
    return "20~30분"


def _channel_subs(ids: list[str], cache_path: Path | None = None) -> dict:
    """구독자 수(1 unit/50개). 24시간 캐시. 실패해도 0 으로 두고 계속한다."""
    path = cache_path or CH_CACHE
    try:
        cache = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        cache = {}
    out, need = {}, []
    for cid in ids:
        entry = cache.get(cid)
        if isinstance(entry, dict) and time.time() - entry.get("ts", 0) < CH_TTL:
            out[cid] = entry.get("subs") or 0
        else:
            need.append(cid)
    for i in range(0, len(need), 50):
        try:
            res = radar.yt_get("channels", part="statistics", id=",".join(need[i:i + 50]), maxResults=50)
        except radar.RadarError as e:
            _say(f"  구독자 조회 실패: {e}")
            continue
        for item in res.get("items", []):
            stats_ = item.get("statistics") or {}
            subs = 0 if stats_.get("hiddenSubscriberCount") else radar._int(stats_.get("subscriberCount"))
            out[item["id"]] = subs
            cache[item["id"]] = {"subs": subs, "ts": time.time()}
    if need:
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return out


def _videos(ids: list[str]) -> list[dict]:
    items = []
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        res = radar.yt_get("videos", part="snippet,statistics,contentDetails", id=",".join(chunk), maxResults=50)
        items.extend(res.get("items", []))
    return items


def normalize(v: dict, entry: dict, opts: dict, source: str = "search") -> dict | None:
    """videos.list 항목 -> 저장용 dict. 8~30분·최소 조회 밖이면 None."""
    sn = v.get("snippet") or {}
    cd = v.get("contentDetails") or {}
    st = v.get("statistics") or {}
    dur = radar.parse_duration(cd.get("duration", ""))
    if not in_window(dur, opts):
        return None
    views = radar._int(st.get("viewCount"))
    if views < _opt_int(opts.get("min_views"), 0):
        return None
    thumbs = sn.get("thumbnails") or {}
    thumb = (thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")
    return {"video_id": v["id"], "keyword": entry["keyword"], "keywords": [entry["keyword"]],
            "region": entry.get("region"), "lang": entry.get("lang"), "title": sn.get("title", ""),
            "channel_id": sn.get("channelId"), "channel_title": sn.get("channelTitle", ""), "views": views,
            "subscribers": 0, "viral_score": 0.0, "duration": dur, "bucket": bucket_of(dur),
            "published_at": sn.get("publishedAt", ""), "url": f"https://youtu.be/{v['id']}", "thumbnail": thumb,
            "source": source, "raw": {"keyword": entry["keyword"], "region": entry.get("region"),
                                      "lang": entry.get("lang"), "source": source}}


def search_keyword(entry: dict, opts: dict) -> list[dict]:
    """videoDuration=medium + long 2회 검색 -> 8~30분만. 키워드당 200 units."""
    after = _after(_opt_int(opts.get("published_days"), DEFAULTS["published_days"]))
    per = max(1, min(50, _opt_int(opts.get("per_keyword"), DEFAULTS["per_keyword"])))
    ids, seen = [], set()
    for window in opts.get("durations") or DEFAULTS["durations"]:
        res = radar.yt_get("search", part="snippet", type="video", videoDuration=window, maxResults=per,
                           q=entry["keyword"], order="viewCount", publishedAfter=after,
                           regionCode=entry.get("region") or "KR", relevanceLanguage=entry.get("lang") or "ko")
        for item in res.get("items", []):
            vid = (item.get("id") or {}).get("videoId")
            if vid and vid not in seen:
                seen.add(vid)
                ids.append(vid)
    if not ids:
        return []
    out = []
    for v in _videos(ids):
        rec = normalize(v, entry, opts, "search")
        if rec:
            out.append(rec)
    return out


def channel_handle(url: str) -> str:
    text = (url or "").strip()
    m = re.search(r"youtube\.com/@([^/?#\s]+)", text)
    if m:
        return "@" + m.group(1)
    if text.startswith("@"):
        return text
    return "@" + text if text and "/" not in text else ""


def latest_channel_videos(channel: dict, opts: dict) -> list[dict]:
    """채널 업로드 최신 영상 -> 8~30분만. 핸들 확인 실패는 예외(상위에서 로그만 남긴다)."""
    handle = channel_handle(channel.get("url", ""))
    if not handle:
        raise radar.RadarError(f"채널 표기 해석 실패: {channel.get('url')}")
    res = radar.yt_get("channels", part="snippet,contentDetails", forHandle=handle)
    items = res.get("items") or []
    if not items:
        raise radar.RadarError(f"채널 없음: {handle}")
    item = items[0]
    uploads = (((item.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")) or ""
    if not uploads:
        raise radar.RadarError(f"업로드 목록 없음: {handle}")
    per = max(1, min(50, _opt_int(opts.get("per_channel"), DEFAULTS["per_channel"])))
    listed = radar.yt_get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=per)
    ids = [(i.get("contentDetails") or {}).get("videoId") for i in listed.get("items", [])]
    ids = [i for i in ids if i]
    if not ids:
        return []
    entry = {"keyword": channel.get("label") or handle, "region": None, "lang": None}
    out = []
    for v in _videos(ids):
        rec = normalize(v, entry, opts, "channel")
        if rec:
            out.append(rec)
    return out


def score(items: list[dict]) -> list[dict]:
    """구독자 수를 붙여 viral_score(조회÷구독) 를 계산한다."""
    ids = sorted({i["channel_id"] for i in items if i.get("channel_id")})
    subs = _channel_subs(ids) if ids else {}
    for item in items:
        item["subscribers"] = subs.get(item.get("channel_id"), 0)
        item["viral_score"] = round(item["views"] / max(item["subscribers"], 100), 2)
    return items


# ------------------------------------------------------------------ 리포트
def title_stats(rows: list[dict]) -> dict:
    total = len(rows)
    if not total:
        return {"total": 0, "digit": 0, "question": 0, "crisis": 0, "why": 0}
    digit = sum(1 for r in rows if re.search(r"\d", r.get("title") or ""))
    question = sum(1 for r in rows if "?" in (r.get("title") or ""))
    crisis = sum(1 for r in rows if any(w in (r.get("title") or "").lower() for w in CRISIS_WORDS))
    why = sum(1 for r in rows if any(w in (r.get("title") or "").lower() for w in WHY_WORDS))
    return {"total": total, "digit": digit, "question": question, "crisis": crisis, "why": why}


def _pct(n: int, d: int) -> str:
    return f"{round(100 * n / d)}%" if d else "-"


def _clip(text, n: int = 60) -> str:
    s = " ".join(str(text if text is not None else "").replace("|", "/").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _mins(seconds) -> str:
    try:
        return f"{int(seconds) / 60:.1f}분"
    except (TypeError, ValueError):
        return "-"


def render_report(rows: list[dict], *, top_n: int = 15, now=None, run_note: str = "", stats_line: str = "") -> str:
    rows = [r for r in rows if isinstance(r, dict)]
    top_n = max(1, int(top_n))
    stamp = now or datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = ["# 🌏 해외경제 롱폼 레이더 (8~30분)", "",
             f"- 생성: {stamp}",
             f"- 수집 {len(rows)}건 (DB 누적 기준 · 리포트 상위 {min(len(rows), top_n)}건)",
             "- 출처: 유튜브 검색(medium+long) + 해외 다큐 채널 최신 업로드 · `python -m studio.longform_radar`",
             ""]
    if run_note:
        lines.extend([f"- {run_note}", ""])
    if not rows:
        lines.append("> 아직 수집된 롱폼이 없습니다. 첫 실행(`python -m studio.longform_radar`)이 끝나면 채워집니다.")
        lines.append("")
        return "\n".join(lines) + "\n"

    stat = title_stats(rows)
    lines.extend(["## 1. 상위 롱폼 (조회수÷구독자 배수)",
                  "",
                  "| # | 제목 | 채널 | 조회수 | 길이 | 업로드 | 지역/키워드 | 링크 |",
                  "|---|---|---|---|---|---|---|---|"])
    for i, r in enumerate(rows[:top_n], start=1):
        lines.append("| {n} | {title} | {ch} | {views} | {dur} | {pub} | {reg}/{kw} | {url} |".format(
            n=i, title=_clip(r.get("title"), 48), ch=_clip(r.get("channel_title"), 18),
            views=format(radar._int(r.get("views")), ","), dur=_mins(r.get("duration")),
            pub=str(r.get("published_at") or "")[:10],
            reg=r.get("region") or "-", kw=_clip(r.get("keyword"), 18), url=r.get("url") or "-"))
    lines.append("")

    keywords = []
    for r in rows:
        kw = r.get("keyword") or "-"
        if kw not in [k["keyword"] for k in keywords]:
            keywords.append({"keyword": kw, "n": 0, "best": 0.0, "durs": [], "q": 0})
        cell = [k for k in keywords if k["keyword"] == kw][0]
        cell["n"] += 1
        cell["best"] = max(cell["best"], float(r.get("viral_score") or 0))
        cell["durs"].append(radar._int(r.get("duration")))
        cell["q"] += 1 if "?" in (r.get("title") or "") else 0
    keywords.sort(key=lambda k: (k["best"], k["n"]), reverse=True)
    lines.extend(["## 2. 키워드별 성적 (수집 DB 기준)",
                  "",
                  "| 키워드 | 지역/언어 | 건수 | 최고 배수 | 중앙 길이 | 질문형 제목 |",
                  "|---|---|---|---|---|---|"])
    region_of = {}
    for r in rows:
        region_of.setdefault(r.get("keyword") or "-", f"{r.get('region') or '-'}/{r.get('lang') or '-'}")
    for cell in keywords:
        durs = sorted(d for d in cell["durs"] if d)
        median = durs[len(durs) // 2] if durs else 0
        lines.append(f"| {_clip(cell['keyword'], 24)} | {region_of.get(cell['keyword'], '-')} | {cell['n']} | "
                     f"{cell['best']:.2f} | {_mins(median) if median else '-'} | {_pct(cell['q'], cell['n'])} |")
    lines.append("")

    lines.extend(["## 3. 언어권별 상위 5", ""])
    for lang, label in LANGUAGES.items():
        sub = [r for r in rows if (r.get("lang") or "") == lang][:5]
        lines.append(f"### {label}({lang}) — {len([r for r in rows if (r.get('lang') or '') == lang])}건")
        if not sub:
            lines.append("- 없음")
        for r in sub:
            lines.append(f"- {_clip(r.get('title'), 60)} · {format(radar._int(r.get('views')), ',')}회 · "
                         f"{_mins(r.get('duration'))} · {r.get('url')}")
        lines.append("")

    lines.extend(["## 4. 제목 문법 실측",
                  "",
                  "| 요소 | 빈도 | 실례 |",
                  "|---|---|---|"])
    sample = {key: next((r.get("title") for r in rows if (
        (key == "digit" and re.search(r"\d", r.get("title") or "")) or
        (key == "question" and "?" in (r.get("title") or "")) or
        (key == "crisis" and any(w in (r.get("title") or "").lower() for w in CRISIS_WORDS)) or
        (key == "why" and any(w in (r.get("title") or "").lower() for w in WHY_WORDS)))), "") for key in
        ("digit", "question", "crisis", "why")}
    for key, label in (("digit", "숫자 포함"), ("question", "물음표(질문형)"), ("crisis", "위기·붕괴 단어"), ("why", "왜·진짜·이유")):
        lines.append(f"| {label} | {stat[key]}/{stat['total']} ({_pct(stat[key], stat['total'])}) | {_clip(sample[key], 44) or '-'} |")
    lines.append("")

    short_side = [r for r in rows if 600 <= radar._int(r.get("duration")) <= 840][:5]
    rising = sorted([r for r in rows if radar._int(r.get("subscribers")) and radar._int(r.get("subscribers")) < 500000],
                    key=lambda r: float(r.get("viral_score") or 0), reverse=True)[:3]
    lines.extend(["## 5. 다음 단계 (자동 제안)", ""])
    if short_side:
        lines.append("- AI 제작 현실 구간(10~14분) 후보: " + ", ".join(
            f"{_clip(r.get('title'), 28)} ({_mins(r.get('duration'))})" for r in short_side))
    else:
        lines.append("- 10~14분 구간 후보가 아직 없습니다. `--days` 를 늘리거나 키워드를 보강하세요.")
    if rising:
        lines.append("- 구독자 50만 미만인데 배수가 높은 영상(진입 가능 소재): " + ", ".join(
            f"{_clip(r.get('title'), 26)} ({float(r.get('viral_score') or 0):.1f}배)" for r in rising))
    top_cell = keywords[0]
    lines.append(f"- 가장 센 키워드: `{top_cell['keyword']}` (최고 {top_cell['best']:.2f}배, {top_cell['n']}건)")
    lines.append("")
    if stats_line:
        lines.extend([f"> {stats_line}", ""])
    lines.append("> 이 파일은 `python -m studio.longform_radar` 가 매번 새로 씁니다.")
    return "\n".join(lines) + "\n"


def write_report(md: str, *, out=None, json_path=None, rows=None) -> dict:
    local = Path(out) if out else OUT
    local.parent.mkdir(parents=True, exist_ok=True)
    tmp = local.with_name(local.name + ".tmp")
    tmp.write_text(md, encoding="utf-8")
    os.replace(tmp, local)
    result = {"local": str(local), "error": None}
    if json_path:
        try:
            payload = {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                       "count": len(rows or []),
                       "stats": title_stats(rows or []),
                       "videos": [{k: r.get(k) for k in ("video_id", "title", "channel_title", "views", "subscribers",
                                                        "viral_score", "duration", "bucket", "published_at", "url",
                                                        "keyword", "region", "lang")} for r in (rows or [])]}
            jp = Path(json_path)
            jp.parent.mkdir(parents=True, exist_ok=True)
            jp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
            result["json"] = str(jp)
        except OSError as e:
            result["error"] = str(e)
    return result


# ------------------------------------------------------------------ 본 실행
def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(prog="longform_radar", description="해외경제 롱폼(8~30분) 레이더")
    ap.add_argument("--list", action="store_true", help="계획·예상 units 만 출력")
    ap.add_argument("--dry-run", action="store_true", help="API·DB 쓰기 0회, 계획만")
    ap.add_argument("--report", action="store_true", help="DB 만으로 리포트 재생성(네트워크 0)")
    ap.add_argument("--only", default=None, help="이 키워드 1개만 실행")
    ap.add_argument("--force", action="store_true", help="min_interval_hours 가드 무시")
    ap.add_argument("--max-keywords", type=int, default=None)
    ap.add_argument("--max-units", type=int, default=None)
    ap.add_argument("--per-keyword", type=int, default=None)
    ap.add_argument("--days", type=int, default=None, help="published_days 덮어쓰기")
    ap.add_argument("--top", type=int, default=None, help="리포트 상위 N")
    ap.add_argument("--no-channels", action="store_true", help="해외 다큐 채널 최신 업로드 수집 생략")
    ap.add_argument("--no-report", action="store_true", help="수집만 하고 리포트는 쓰지 않는다")
    ap.add_argument("--out", default=None)
    ap.add_argument("--db", default=None)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    try:
        from studio.env import load_env, mask
        load_env()
    except Exception:
        mask = lambda v: "***"  # noqa: E731
    cfg, note = load_targets()
    plan = build_plan(cfg, only=a.only, max_keywords=a.max_keywords, per_keyword=a.per_keyword,
                      days=a.days, no_channels=a.no_channels)
    if a.max_units is not None:
        plan["options"]["max_units_per_run"] = int(a.max_units)
    q = radar_batch.load_quota()
    daily = radar_batch.load_daily(DAILY)
    if a.list:
        for line in describe(plan, note, q, daily):
            print(line)
        return 0
    if not plan["keywords"] and not plan["channels"]:
        print("[longform] 등록된 longform 키워드가 없습니다 - config\\radar_targets.json 의 longform 블록 확인")
        return 2
    top_n = a.top if a.top is not None else _opt_int(plan["options"].get("top_n_report"), 15)
    if a.report:
        rows = top_videos(limit=500, path=a.db)
        md = render_report(rows, top_n=top_n)
        res = write_report(md, out=a.out, json_path=JSON_OUT, rows=rows)
        print(f"[longform] 리포트: {res['local']} ({len(rows)}건)")
        return 0
    LOG.parent.mkdir(parents=True, exist_ok=True)
    radar_batch.rotate_log(LOG)
    with open(LOG, "a", encoding="utf-8") as fh:
        opts = plan["options"]
        if a.dry_run:
            _say("=== dry-run (API·DB 쓰기 0회)", fh)
            for line in describe(plan, note, q, daily):
                _say(line, fh)
            _say(f"리포트 경로: {Path(a.out) if a.out else OUT} · DB: {db_path(a.db)}", fh)
            _say("=== dry-run 끝", fh)
            return 0
        skip, age = radar_batch.daily_skip(daily, float(_opt_int(opts.get("min_interval_hours"), 20)))
        if skip and not a.force:
            _say(f"{opts['min_interval_hours']}시간 이내 실행됨 - 건너뜀 (마지막 {daily.get('last_run')}, {age:.1f}시간 전)", fh)
            return 0
        if q["units"] + plan["est_units"] > radar_batch.SAFE_LIMIT:
            _say(f"쿼터 가드: 오늘 {q['units']} units + 예상 {plan['est_units']} > 안전선 "
                 f"{radar_batch.SAFE_LIMIT} - 내일 다시", fh)
            return 0
        init_db(a.db)
        t0, u0 = time.time(), q["units"]
        orig_get = radar_batch.install_counter(q)
        found, fresh, fails, status = 0, 0, 0, "ok"
        try:
            stat = stats(a.db)
            _say(f"=== 롱폼 수집 시작: 키워드 {len(plan['keywords'])}개, 채널 {len(plan['channels'])}개, "
                 f"예상 {plan['est_units']} units, DB 누적 {stat['videos']}건", fh)
            for i, entry in enumerate(plan["keywords"]):
                if q["units"] + 205 > max(radar_batch.SAFE_LIMIT, _opt_int(opts.get("max_units_per_run"), 3600)):
                    _say(f"쿼터 가드 중단(오늘 {q['units']} units) - 남은 키워드 건너뜀", fh)
                    status = "quota"
                    break
                if i:
                    time.sleep(1)
                before = q["units"]
                try:
                    items = score(search_keyword(entry, opts))
                except radar.RadarError as e:
                    fails += 1
                    _say(f"키워드 '{entry['keyword']}' 실패: {e}", fh)
                    if getattr(e, "quota", False):
                        _say("유튜브 쿼터 초과 - 남은 키워드 중단", fh)
                        status = "quota"
                        break
                    continue
                new = 0
                for rec in items:
                    try:
                        new += 1 if upsert_video(rec, a.db) else 0
                    except (sqlite3.Error, ValueError) as e:
                        _say(f"  저장 건너뜀 {rec.get('video_id')}: {type(e).__name__}", fh)
                found += len(items)
                fresh += new
                _say(f"키워드 '{entry['keyword']}': {len(items)}건(신규 {new}) units +{q['units'] - before} "
                     f"(누계 {q['units']})", fh)
            if plan["channels"] and status != "quota":
                for channel in plan["channels"]:
                    if q["units"] + 10 > radar_batch.SAFE_LIMIT:
                        _say(f"쿼터 가드 중단(오늘 {q['units']} units) - 채널 단계 건너뜀", fh)
                        status = "quota"
                        break
                    label = f" ({channel['label']})" if channel.get("label") else ""
                    try:
                        items = score(latest_channel_videos(channel, opts))
                    except radar.RadarError as e:
                        _say(f"채널 '{channel.get('url')}'{label} 건너뜀: {e}", fh)
                        continue
                    new = 0
                    for rec in items:
                        new += 1 if upsert_video(rec, a.db) else 0
                    found += len(items)
                    fresh += new
                    _say(f"채널 '{channel.get('url')}'{label}: {len(items)}건(신규 {new})", fh)
            if fails and status == "ok":
                status = "partial"
            seconds = int(time.time() - t0)
            used = q["units"] - u0
            rows = top_videos(limit=500, path=a.db)
            stats_line = (f"이번 실행: {len(plan['keywords'])}키워드 · 수집 {found}건(신규 {fresh}) · "
                          f"units {used} · {seconds}초 · 상태 {status}")
            if not a.no_report:
                md = render_report(rows, top_n=top_n, run_note=stats_line.replace("이번 실행: ", "이번 실행 — "))
                res = write_report(md, out=a.out, json_path=JSON_OUT, rows=rows)
                _say(f"리포트: {res['local']} (DB {len(rows)}건)", fh)
            _say(f"=== 롱폼 수집 완료 (실패 {fails}, 상태 {status}, 이번 units {used}, 오늘 {q['units']}, "
                 f"{seconds}초, 수집 {found}건·신규 {fresh}건) ===", fh)
            log_run({"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "status": status,
                     "keywords": len(plan["keywords"]), "channels": len(plan["channels"]), "found": found,
                     "fresh": fresh, "units": used, "seconds": seconds, "note": note or ""}, a.db)
            radar_batch.save_daily({"last_run": time.strftime("%Y-%m-%d %H:%M:%S"), "status": status,
                                    "keywords": len(plan["keywords"]), "units": used, "seconds": seconds,
                                    "runs": int(daily.get("runs") or 0) + 1}, DAILY)
        finally:
            radar.yt_get = orig_get
            radar_batch.save_quota(q)
    return 1 if fails else 0


# ------------------------------------------------------------------ 자체 테스트 (네트워크 0)
def selftest() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, info: str = "") -> None:
        results.append((name, bool(ok), info))
        print(("PASS " if ok else "FAIL ") + name + (f" — {info}" if info else ""))

    cfg, note = load_targets()
    plan = build_plan(cfg)
    check("1 config longform 로드", cfg is not None and not note and len(plan["keywords"]) == 18, note)
    regs = {}
    for k in plan["keywords"]:
        regs[(k["region"], k["lang"])] = regs.get((k["region"], k["lang"]), 0) + 1
    check("1 KR/US/GB/JP 4로케일", regs == {("KR", "ko"): 9, ("US", "en"): 3, ("GB", "en"): 3, ("JP", "ja"): 3}, str(regs))
    check("1 예상 units(2회 검색 포함)", plan["est_units"] >= 3600, str(plan["est_units"]))

    try:
        raw = json.loads(TARGETS.read_text(encoding="utf-8"))
        cats = json.loads(CATEGORIES.read_text(encoding="utf-8"))
        want = {(k["keyword"], k["region"], k["lang"]) for k in raw["longform"]["keywords"]}
        have = {(k["keyword"], k["region"], k["lang"]) for k in cats["categories"]["econ"]["longform_keywords"]}
        check("2 radar_targets ↔ ref_categories 일치", want == have, f"{len(want)}/{len(have)}")
        check("2 쇼츠 키워드 15개·상한 불변", len(raw["keywords"]) == 15 and raw["options"]["max_keywords"] >= 15)
    except (OSError, ValueError, KeyError, TypeError) as e:
        check("2 radar_targets ↔ ref_categories 일치", False, f"{type(e).__name__}")

    o = dict(DEFAULTS)
    check("3 길이 창 8~30분", not in_window(479, o) and in_window(480, o) and in_window(1800, o) and not in_window(1801, o))
    check("3 길이 버킷", bucket_of(600) == "8~13분" and bucket_of(900) == "13~20분" and bucket_of(1500) == "20~30분")

    rows = [{"title": "40조 달러의 청구서, 왜 아직 안 터지나?", "views": 100, "duration": 900, "viral_score": 9.0,
             "lang": "ko", "region": "KR", "keyword": "미국 부채 이자", "channel_title": "테스트", "url": "u1"},
            {"title": "Japan's Money Is Collapsing", "views": 50, "duration": 500, "viral_score": 3.0,
             "lang": "en", "region": "US", "keyword": "japan yen crisis", "channel_title": "T2", "url": "u2"}]
    st = title_stats(rows)
    check("4 제목 문법 집계", st["total"] == 2 and st["digit"] == 1 and st["question"] == 1 and st["crisis"] == 1
          and st["why"] == 1, str(st))
    md = render_report(rows, top_n=5, now="2026-12-18 06:00")
    check("4 리포트 렌더", "## 1. 상위 롱폼" in md and "## 5. 다음 단계" in md and "u1" in md and "미국 부채 이자" in md)
    empty = render_report([], top_n=5)
    check("4 빈 리포트 안전", "아직 수집된 롱폼이 없습니다" in empty and "## 1." not in empty)

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        dbp = Path(td) / "t.db"
        init_db(dbp)
        rec = {"video_id": "v1", "keyword": "k", "region": "KR", "lang": "ko", "title": "t", "views": 100,
               "subscribers": 10, "viral_score": 10.0, "duration": 900, "published_at": "2026-12-01",
               "url": "u", "channel_id": "c1"}
        check("5 DB 첫 저장 = 신규", upsert_video(rec, dbp) is True)
        check("5 같은 영상 2회 = 신규 아님", upsert_video({**rec, "views": 200, "viral_score": 20.0}, dbp) is False)
        got = top_videos(limit=10, path=dbp)
        check("5 upsert 갱신·정렬", len(got) == 1 and got[0]["views"] == 200 and got[0]["viral_score"] == 20.0)
        check("5 stats", stats(dbp)["videos"] == 1)
        log_run({"at": "2026-12-18 06:00:00", "status": "ok", "keywords": 1, "channels": 0, "found": 1,
                 "fresh": 1, "units": 200, "seconds": 3, "note": ""}, dbp)
        check("5 runs 기록", stats(dbp)["runs"] == 1)

    check("6 드라이런은 네트워크·DB 0회", _dry_run_safe(), "")

    ok = all(r[1] for r in results)
    print("ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


def _dry_run_safe() -> bool:
    """radar.yt_get 을 폭탄으로 바꿔 --dry-run · --list 가 아무것도 부르지 않는지 본다."""
    orig = radar.yt_get
    calls: list[str] = []

    def boom(path, **kw):
        calls.append(path)
        raise AssertionError("dry-run 에서 네트워크 호출 금지")

    radar.yt_get = boom
    try:
        rc_list = main(["--list"])
        rc_dry = main(["--dry-run"])
    except (AssertionError, SystemExit):
        return False
    finally:
        radar.yt_get = orig
    return rc_list == 0 and rc_dry == 0 and not calls


if __name__ == "__main__":
    raise SystemExit(main())
