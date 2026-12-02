"""떡상 레이더 SQLite DB (data/viral_radar.db) + 백업 유틸. 07·08 이 이 파일의 함수 이름을 그대로 쓴다.

  python -m studio.radar_db init | stats | backup | --selftest
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from studio.core.paths import ROOT

STATE = ROOT / "studio" / "state"
BACKUP_KEEP = 20

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos(
  video_id TEXT PRIMARY KEY, channel_id TEXT, title TEXT, views INTEGER, subscribers INTEGER,
  viral_score REAL, duration INTEGER, published_at TEXT, transcript TEXT, hook_text TEXT,
  cut_tempo_json TEXT, ai_summary TEXT, raw_json TEXT, collected_at TEXT);
CREATE TABLE IF NOT EXISTS channels(
  channel_id TEXT PRIMARY KEY, handle TEXT, title TEXT, subscriber_count INTEGER,
  formula_summary TEXT, analyzed_at TEXT);
CREATE TABLE IF NOT EXISTS searches(
  id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT, result_count INTEGER, searched_at TEXT);
CREATE INDEX IF NOT EXISTS ix_videos_score ON videos(viral_score);
CREATE INDEX IF NOT EXISTS ix_videos_channel ON videos(channel_id);
CREATE INDEX IF NOT EXISTS ix_videos_collected ON videos(collected_at);
CREATE INDEX IF NOT EXISTS ix_searches_keyword ON searches(keyword);
"""


def db_path() -> Path:
    return Path(os.environ["RADAR_DB"]) if os.environ.get("RADAR_DB") else ROOT / "data" / "viral_radar.db"


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p), timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def init_db() -> None:
    con = connect()
    try:
        con.executescript(SCHEMA)
        con.commit()
    finally:
        con.close()


def _ensure(con) -> None:
    con.executescript(SCHEMA)


def _d(row) -> dict | None:
    return dict(row) if row is not None else None


_VIDEO_COLS = ["video_id", "channel_id", "title", "views", "subscribers", "viral_score", "duration", "published_at",
               "transcript", "hook_text", "cut_tempo_json", "ai_summary", "raw_json", "collected_at"]


def upsert_video(rec: dict) -> None:
    r = {c: rec.get(c) for c in _VIDEO_COLS}
    if not r["video_id"]:
        raise ValueError("video_id 가 필요합니다")
    r["collected_at"] = r["collected_at"] or now()
    for k in ("raw_json", "cut_tempo_json"):
        if isinstance(r[k], (dict, list)):
            r[k] = json.dumps(r[k], ensure_ascii=False)
    con = connect()
    try:
        _ensure(con)
        con.execute(
            """INSERT INTO videos(video_id,channel_id,title,views,subscribers,viral_score,duration,published_at,
                 transcript,hook_text,cut_tempo_json,ai_summary,raw_json,collected_at)
               VALUES(:video_id,:channel_id,:title,:views,:subscribers,:viral_score,:duration,:published_at,
                 :transcript,:hook_text,:cut_tempo_json,:ai_summary,:raw_json,:collected_at)
               ON CONFLICT(video_id) DO UPDATE SET
                 channel_id=COALESCE(NULLIF(excluded.channel_id,''),videos.channel_id),
                 title=COALESCE(NULLIF(excluded.title,''),videos.title),
                 views=excluded.views, subscribers=excluded.subscribers, viral_score=excluded.viral_score,
                 collected_at=excluded.collected_at,
                 duration=COALESCE(excluded.duration,videos.duration),
                 published_at=COALESCE(NULLIF(excluded.published_at,''),videos.published_at),
                 transcript=COALESCE(NULLIF(excluded.transcript,''),videos.transcript),
                 hook_text=COALESCE(NULLIF(excluded.hook_text,''),videos.hook_text),
                 cut_tempo_json=COALESCE(NULLIF(excluded.cut_tempo_json,''),videos.cut_tempo_json),
                 ai_summary=COALESCE(NULLIF(excluded.ai_summary,''),videos.ai_summary),
                 raw_json=COALESCE(NULLIF(excluded.raw_json,''),videos.raw_json)""", r)
        con.commit()
    finally:
        con.close()


def upsert_channel(rec: dict) -> None:
    if not rec.get("channel_id"):
        raise ValueError("channel_id 가 필요합니다")
    r = {c: rec.get(c) for c in ("channel_id", "handle", "title", "subscriber_count", "formula_summary", "analyzed_at")}
    r["analyzed_at"] = r["analyzed_at"] or now()
    con = connect()
    try:
        _ensure(con)
        con.execute(
            """INSERT INTO channels(channel_id,handle,title,subscriber_count,formula_summary,analyzed_at)
               VALUES(:channel_id,:handle,:title,:subscriber_count,:formula_summary,:analyzed_at)
               ON CONFLICT(channel_id) DO UPDATE SET
                 handle=COALESCE(NULLIF(excluded.handle,''),channels.handle),
                 title=COALESCE(NULLIF(excluded.title,''),channels.title),
                 subscriber_count=COALESCE(excluded.subscriber_count,channels.subscriber_count),
                 formula_summary=COALESCE(NULLIF(excluded.formula_summary,''),channels.formula_summary),
                 analyzed_at=CASE WHEN NULLIF(excluded.formula_summary,'') IS NOT NULL
                                  THEN excluded.analyzed_at ELSE channels.analyzed_at END""", r)
        con.commit()
    finally:
        con.close()


def log_search(keyword: str, result_count: int) -> None:
    con = connect()
    try:
        _ensure(con)
        con.execute("INSERT INTO searches(keyword,result_count,searched_at) VALUES(?,?,?)", (keyword, int(result_count), now()))
        con.commit()
    finally:
        con.close()


def get_video(video_id: str) -> dict | None:
    con = connect()
    try:
        _ensure(con)
        return _d(con.execute("SELECT * FROM videos WHERE video_id=?", (video_id,)).fetchone())
    finally:
        con.close()


def top_videos(keyword: str | None = None, limit: int = 50, days: int | None = None) -> list[dict]:
    q, a = "SELECT * FROM videos WHERE 1=1", []
    if keyword:
        # raw_json 에 저장한 {"keyword": ...} 태그 기준 (upsert 시 raw_json 에 keyword 를 넣는다)
        q += " AND raw_json LIKE ?"
        a.append('%"keyword": ' + json.dumps(keyword, ensure_ascii=False) + '%')
    if days:
        q += " AND collected_at >= ?"
        a.append((datetime.now() - timedelta(days=int(days))).strftime("%Y-%m-%d %H:%M:%S"))
    q += " ORDER BY viral_score DESC, views DESC LIMIT ?"
    a.append(int(limit))
    con = connect()
    try:
        _ensure(con)
        return [dict(r) for r in con.execute(q, a).fetchall()]   # video_id 가 PK 라 항상 최신 1건
    finally:
        con.close()


def channel_detail(channel_id: str) -> dict | None:
    con = connect()
    try:
        _ensure(con)
        return _d(con.execute("SELECT * FROM channels WHERE channel_id=?", (channel_id,)).fetchone())
    finally:
        con.close()


def channel_videos(channel_id: str, limit: int = 30) -> list[dict]:
    con = connect()
    try:
        _ensure(con)
        return [dict(r) for r in con.execute(
            "SELECT * FROM videos WHERE channel_id=? ORDER BY viral_score DESC LIMIT ?", (channel_id, int(limit))).fetchall()]
    finally:
        con.close()


def recent_searches(limit: int = 20) -> list[dict]:
    con = connect()
    try:
        _ensure(con)
        return [dict(r) for r in con.execute("SELECT * FROM searches ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()]
    finally:
        con.close()


def stats() -> dict:
    p = db_path()
    con = connect()
    try:
        _ensure(con)
        n = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("videos", "channels", "searches")}
    finally:
        con.close()
    return {**n, "db": str(p), "size_kb": round(p.stat().st_size / 1024, 1) if p.exists() else 0}


# ------------------------------------------------------------------ 백업
def _backup_dir(drive_dir=None) -> Path | None:
    base = drive_dir or os.environ.get("RADAR_BACKUP_DIR")
    if base:
        return Path(base)
    try:
        from studio.worker import find_queue
        q = find_queue()
    except Exception:
        q = None
    return (Path(q) / "backup") if q else None


def backup(drive_dir: str | Path | None = None) -> str:
    try:
        d = _backup_dir(drive_dir)
        if d is None:
            return "백업 건너뜀(shorts-queue 폴더를 찾지 못함)"
        d.mkdir(parents=True, exist_ok=True)
        dst = d / f"viral_radar_{datetime.now():%Y%m%d-%H%M%S}.db"
        src = connect()
        try:
            out = sqlite3.connect(str(dst))
            try:
                src.backup(out)
            finally:
                out.close()
        finally:
            src.close()
        for old in sorted(d.glob("viral_radar_*.db"))[:-BACKUP_KEEP]:
            try:
                old.unlink()
            except OSError:
                pass
        return str(dst)
    except Exception as e:
        return f"백업 건너뜀({type(e).__name__}: {e})"


def maybe_auto_backup(min_interval_sec: int = 3600) -> str | None:
    try:
        st = STATE / "radar_backup.json"
        last = 0.0
        if st.exists():
            last = float(json.loads(st.read_text(encoding="utf-8")).get("last", 0))
        import time
        if time.time() - last < min_interval_sec:
            return None
        res = backup()
        if not res.startswith("백업 건너뜀"):
            STATE.mkdir(parents=True, exist_ok=True)
            st.write_text(json.dumps({"last": time.time(), "file": res}), encoding="utf-8")
        return res
    except Exception:
        return None


# ------------------------------------------------------------------ selftest / CLI
def selftest() -> int:
    ok = True

    def chk(name, cond, extra=""):
        nonlocal ok
        print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}".rstrip())
        ok = ok and bool(cond)

    old = os.environ.get("RADAR_DB")
    with tempfile.TemporaryDirectory() as td:
        os.environ["RADAR_DB"] = str(Path(td) / "t.db")
        try:
            init_db()
            chk("① init_db", db_path().exists())
            upsert_video({"video_id": "v1", "channel_id": "c1", "title": "A", "views": 100, "subscribers": 10,
                          "viral_score": 10.0, "transcript": "대본", "raw_json": {"keyword": "쇼츠"}})
            upsert_video({"video_id": "v1", "views": 500, "subscribers": 10, "viral_score": 50.0, "transcript": ""})
            upsert_video({"video_id": "v2", "channel_id": "c1", "title": "B", "views": 5, "subscribers": 10,
                          "viral_score": 0.5, "raw_json": {"keyword": "쇼츠"}})
            v = get_video("v1")
            chk("② upsert 2회 -> 1건·값 갱신·빈 값 유지", v and v["views"] == 500 and v["viral_score"] == 50.0 and v["transcript"] == "대본")
            t = top_videos(limit=10)
            chk("③ top_videos 정렬", [x["video_id"] for x in t] == ["v1", "v2"], str([x["video_id"] for x in t]))
            chk("③ keyword 필터", len(top_videos("쇼츠")) == 2 and len(top_videos("없는검색어")) == 0)
            upsert_channel({"channel_id": "c1", "title": "채널", "subscriber_count": 10, "formula_summary": "공식"})
            upsert_channel({"channel_id": "c1", "subscriber_count": 12, "formula_summary": ""})
            c = channel_detail("c1")
            chk("④ 채널 upsert(공식 유지)", c and c["subscriber_count"] == 12 and c["formula_summary"] == "공식")
            log_search("쇼츠", 2)
            chk("⑤ log_search", recent_searches(1)[0]["keyword"] == "쇼츠" and stats()["searches"] == 1)
            bd = Path(td) / "bk"
            r = backup(bd)
            chk("⑥ backup 복사본", Path(r).exists() and Path(r).stat().st_size > 0, Path(r).name if Path(r).exists() else r)
            chk("⑥ 폴더 없음 -> 예외 없이 문자열", isinstance(backup(Path(td) / "x" / "\0bad"), str))
        finally:
            if old is None:
                os.environ.pop("RADAR_DB", None)
            else:
                os.environ["RADAR_DB"] = old
    print("ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    a = (argv if argv is not None else sys.argv[1:]) or ["stats"]
    try:
        from studio.env import load_env
        load_env()
    except Exception:
        pass
    c = a[0]
    if c == "--selftest":
        return selftest()
    if c == "init":
        init_db(); print("DB 초기화:", db_path()); return 0
    if c == "stats":
        init_db(); print(json.dumps(stats(), ensure_ascii=False, indent=2)); return 0
    if c == "backup":
        print(backup()); return 0
    print("사용법: python -m studio.radar_db init|stats|backup|--selftest")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
