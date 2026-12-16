"""#373 레퍼런스 3축 저장소 — JSON 정본 + SQLite 색인.

- JSON 정본: data/reference_db/youtube/<video_id>.json  (스키마 reference_db_v1)
- SQLite 색인: data/ref_pipeline.db (WAL, foreign_keys=ON)
- 쓰기 순서: JSON 원자적 쓰기 → sha256 계산 → DB upsert(한 트랜잭션)
- video_id 중복은 기본 건너뛴다(overwrite=True 일 때만 갱신).
- 스키마 키는 docs/guides/hypit_reference_workflow.md §3-3 을 따른다(duration_sec 등).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "ref_pipeline.db"
DEFAULT_DB_DIR = ROOT / "data" / "reference_db"
SCHEMA = "reference_db_v1"
KST = timezone(timedelta(hours=9))
REQUIRED_KEYS = ("source", "hook", "video_and_effects", "voice_delivery", "borrowed_sources",
                 "remotion_mapping", "quality")

DDL = """
CREATE TABLE IF NOT EXISTS schema_version(id INTEGER PRIMARY KEY CHECK(id=1), version TEXT NOT NULL, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ref_videos(video_id TEXT PRIMARY KEY, platform TEXT NOT NULL, channel TEXT, title TEXT,
  views INTEGER, duration_sec REAL, uploaded TEXT, collected_at TEXT NOT NULL, viral_score REAL);
CREATE TABLE IF NOT EXISTS ref_records(video_id TEXT NOT NULL REFERENCES ref_videos(video_id), record_path TEXT NOT NULL,
  sha256 TEXT NOT NULL, analyzed_by TEXT, confidence REAL, created_at TEXT NOT NULL, PRIMARY KEY(video_id, record_path));
CREATE TABLE IF NOT EXISTS ref_cuts(video_id TEXT NOT NULL REFERENCES ref_videos(video_id), idx INTEGER NOT NULL,
  role TEXT, sec REAL, chars INTEGER, shot TEXT, PRIMARY KEY(video_id, idx));
CREATE TABLE IF NOT EXISTS voice_utterances(video_id TEXT NOT NULL REFERENCES ref_videos(video_id), idx INTEGER NOT NULL,
  start_ms INTEGER, end_ms INTEGER, stress_json TEXT, PRIMARY KEY(video_id, idx));
CREATE TABLE IF NOT EXISTS borrowed_sources(id INTEGER PRIMARY KEY AUTOINCREMENT, video_id TEXT REFERENCES ref_videos(video_id),
  kind TEXT, provenance TEXT, license_pattern TEXT, asset_path TEXT, asset_sha256 TEXT NOT NULL, credit_text TEXT);
CREATE INDEX IF NOT EXISTS ix_borrowed_asset ON borrowed_sources(asset_sha256);
CREATE INDEX IF NOT EXISTS ix_borrowed_video ON borrowed_sources(video_id);
"""
CONFIDENCE = {"high": 0.9, "mid": 0.6, "low": 0.3}


def now_iso() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def connect(db_path=None) -> sqlite3.Connection:
    p = Path(db_path) if db_path else DEFAULT_DB
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(DDL)
    if not con.execute("SELECT 1 FROM schema_version WHERE id=1").fetchone():
        con.execute("INSERT INTO schema_version(id, version, applied_at) VALUES(1, ?, ?)", (SCHEMA, now_iso()))
    con.commit()
    return con


def record_path(video_id: str, db_dir=None, platform: str = "youtube") -> Path:
    base = Path(db_dir) if db_dir else DEFAULT_DB_DIR
    return base / platform / f"{video_id}.json"


def record_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_record(record: dict) -> None:
    if not isinstance(record, dict):
        raise ValueError("레코드는 dict 여야 한다")
    if record.get("schema") != SCHEMA:
        raise ValueError(f"schema 가 {SCHEMA} 가 아니다: {record.get('schema')!r}")
    missing = [k for k in REQUIRED_KEYS if k not in record]
    if missing:
        raise ValueError("필수 키 누락: " + ", ".join(missing))
    src = record.get("source")
    if not isinstance(src, dict) or not src.get("video_id"):
        raise ValueError("source.video_id 가 없다")
    if not isinstance(record["video_and_effects"], dict):
        raise ValueError("video_and_effects 는 dict 여야 한다")
    if not isinstance(record["voice_delivery"], dict):
        raise ValueError("voice_delivery 는 dict 여야 한다")
    if not isinstance(record["borrowed_sources"], list):
        raise ValueError("borrowed_sources 는 list 여야 한다")


def _int(v):
    try:
        return int(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _float(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _confidence(v):
    if isinstance(v, (int, float)):
        return float(v)
    return CONFIDENCE.get(str(v or "").lower())


def _asset_hash(b: dict) -> str:
    given = b.get("asset_sha256")
    if given:
        return str(given)
    key = "|".join(str(b.get(k) or "") for k in ("kind", "provenance", "at"))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def record_exists(video_id: str, *, db_path=None, db_dir=None) -> bool:
    if record_path(video_id, db_dir).exists():
        return True
    p = Path(db_path) if db_path else DEFAULT_DB
    if not p.exists():
        return False
    con = connect(p)
    try:
        return con.execute("SELECT 1 FROM ref_records WHERE video_id=?", (video_id,)).fetchone() is not None
    finally:
        con.close()


def save_record(record: dict, *, db_path=None, db_dir=None, overwrite: bool = False) -> dict:
    """JSON 정본 저장 → sha256 → DB 색인 upsert. 이미 있으면 기본 건너뛴다."""
    validate_record(record)
    src = record["source"]
    vid = str(src["video_id"])
    path = record_path(vid, db_dir)
    if not overwrite and record_exists(vid, db_path=db_path, db_dir=db_dir):
        return {"saved": False, "duplicate": True, "video_id": vid, "path": str(path)}
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    data = text.encode("utf-8")
    sha = hashlib.sha256(data).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)

    base = Path(db_dir) if db_dir else DEFAULT_DB_DIR
    rel = path.relative_to(base).as_posix()
    ved = record.get("video_and_effects") or {}
    vd = record.get("voice_delivery") or {}
    qual = record.get("quality") or {}
    con = connect(db_path)
    try:
        with con:
            con.execute(
                "INSERT INTO ref_videos(video_id, platform, channel, title, views, duration_sec, uploaded, collected_at, viral_score)"
                " VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(video_id) DO UPDATE SET platform=excluded.platform,"
                " channel=excluded.channel, title=excluded.title, views=excluded.views, duration_sec=excluded.duration_sec,"
                " uploaded=excluded.uploaded, collected_at=excluded.collected_at, viral_score=excluded.viral_score",
                (vid, src.get("platform") or "youtube", src.get("channel") or src.get("channel_title"),
                 src.get("title"), _int(src.get("views")), _float(src.get("duration_sec")), src.get("uploaded"),
                 src.get("collected_at") or now_iso(), _float(src.get("viral_score"))))
            con.execute(
                "INSERT OR REPLACE INTO ref_records(video_id, record_path, sha256, analyzed_by, confidence, created_at)"
                " VALUES(?,?,?,?,?,?)",
                (vid, rel, sha, qual.get("analyzed_by"), _confidence(qual.get("confidence")),
                 record.get("created_at") or now_iso()))
            con.execute("DELETE FROM ref_cuts WHERE video_id=?", (vid,))
            con.execute("DELETE FROM voice_utterances WHERE video_id=?", (vid,))
            con.execute("DELETE FROM borrowed_sources WHERE video_id=?", (vid,))
            for i, c in enumerate(ved.get("cuts") or []):
                if not isinstance(c, dict):
                    continue
                con.execute("INSERT OR REPLACE INTO ref_cuts(video_id, idx, role, sec, chars, shot) VALUES(?,?,?,?,?,?)",
                            (vid, _int(c.get("idx")) or i + 1, c.get("role"), _float(c.get("dur")),
                             _int(c.get("chars")), c.get("shot")))
            for i, u in enumerate(vd.get("utterances") or []):
                if not isinstance(u, dict):
                    continue
                st, en = _float(u.get("start")), _float(u.get("end"))
                con.execute("INSERT OR REPLACE INTO voice_utterances(video_id, idx, start_ms, end_ms, stress_json)"
                            " VALUES(?,?,?,?,?)",
                            (vid, _int(u.get("idx")) or i + 1, round(st * 1000) if st is not None else None,
                             round(en * 1000) if en is not None else None,
                             json.dumps(u.get("stress") or [], ensure_ascii=False)))
            for b in record.get("borrowed_sources") or []:
                if not isinstance(b, dict):
                    continue
                con.execute("INSERT INTO borrowed_sources(video_id, kind, provenance, license_pattern, asset_path,"
                            " asset_sha256, credit_text) VALUES(?,?,?,?,?,?,?)",
                            (vid, b.get("kind"), b.get("provenance"), b.get("license_pattern"), b.get("asset_path"),
                             _asset_hash(b), b.get("credit_text")))
    finally:
        con.close()
    return {"saved": True, "duplicate": False, "video_id": vid, "path": str(path), "sha256": sha}


def load_record(video_id: str, *, db_dir=None) -> dict | None:
    p = record_path(video_id, db_dir)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def verify_record(video_id: str, *, db_path=None, db_dir=None) -> bool:
    p = record_path(video_id, db_dir)
    if not p.exists():
        return False
    dbp = Path(db_path) if db_path else DEFAULT_DB
    if not dbp.exists():
        return False
    con = connect(dbp)
    try:
        row = con.execute("SELECT sha256 FROM ref_records WHERE video_id=? ORDER BY created_at DESC LIMIT 1",
                          (video_id,)).fetchone()
    finally:
        con.close()
    return bool(row) and row["sha256"] == record_sha256(p)


def list_records(*, db_path=None) -> list[dict]:
    dbp = Path(db_path) if db_path else DEFAULT_DB
    if not dbp.exists():
        return []
    con = connect(dbp)
    try:
        rows = con.execute(
            "SELECT v.video_id, v.platform, v.channel, v.title, v.views, v.duration_sec, v.uploaded,"
            " v.collected_at, r.record_path, r.sha256, r.analyzed_by FROM ref_videos v"
            " LEFT JOIN ref_records r ON r.video_id=v.video_id ORDER BY v.collected_at DESC").fetchall()
    finally:
        con.close()
    return [dict(r) for r in rows]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m studio.ref_db", description="#373 레퍼런스 3축 저장소 조회")
    ap.add_argument("video_id", nargs="?")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--db", default=None)
    ap.add_argument("--db-dir", default=None)
    a = ap.parse_args(argv)
    if a.list:
        print(json.dumps(list_records(db_path=a.db), ensure_ascii=False, indent=2))
        return 0
    if not a.video_id:
        ap.print_help()
        return 2
    rec = load_record(a.video_id, db_dir=a.db_dir)
    if rec is None:
        print(f"없음: {a.video_id}", file=sys.stderr)
        return 1
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
