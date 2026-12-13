"""SQLite (WAL). 우리 쪽 DB 하나만 쓴다. 원본 파일에는 절대 쓰지 않는다."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from util import fmt_ts

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots(ts TEXT, key TEXT, color TEXT, value TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS ix_snap ON snapshots(key, ts);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, ts TEXT, source TEXT, name TEXT, status TEXT, detail TEXT,
  UNIQUE(source, ts, name, status));
CREATE INDEX IF NOT EXISTS ix_ev ON events(source, ts);
CREATE TABLE IF NOT EXISTS alerts(
  key TEXT PRIMARY KEY, first_seen TEXT, last_seen TEXT, level TEXT, text TEXT, acked_at TEXT);
CREATE TABLE IF NOT EXISTS ingest_state(source TEXT PRIMARY KEY, offset INTEGER, mtime REAL, size INTEGER);
"""


def connect(path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    return conn


def open_existing(path):
    """화면용: 스키마를 건드리지 않고 연다. 없으면 FileNotFoundError."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    return sqlite3.connect(str(p), timeout=5)


def get_ingest(conn, source):
    return conn.execute("SELECT offset, size FROM ingest_state WHERE source=?", (source,)).fetchone()


def set_ingest(conn, source, offset, mtime, size):
    conn.execute("INSERT INTO ingest_state(source, offset, mtime, size) VALUES(?,?,?,?) "
                 "ON CONFLICT(source) DO UPDATE SET offset=excluded.offset, mtime=excluded.mtime, size=excluded.size",
                 (source, offset, mtime, size))


def add_event(conn, ts, source, name, status, detail=""):
    conn.execute("INSERT OR IGNORE INTO events(ts, source, name, status, detail) VALUES(?,?,?,?,?)",
                 (ts, source, name, status, detail))


def put_state(conn, ts, state: dict, rules: list):
    conn.execute("INSERT INTO snapshots(ts, key, color, value, detail) VALUES(?,?,?,?,?)",
                 (ts, "state", state.get("worst", ""), json.dumps(state, ensure_ascii=False), ""))
    for r in rules:
        conn.execute("INSERT INTO snapshots(ts, key, color, value, detail) VALUES(?,?,?,?,?)",
                     (ts, r["id"], r["color"], r["title"], r["detail"]))


def latest_state(conn):
    row = conn.execute("SELECT ts, value FROM snapshots WHERE key='state' ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
    return (row[0], json.loads(row[1])) if row else None


def update_state(conn, ts, state: dict):
    conn.execute("UPDATE snapshots SET value=?, color=? WHERE key='state' AND ts=?",
                 (json.dumps(state, ensure_ascii=False), state.get("worst", ""), ts))
    conn.commit()


def upsert_alert(conn, key, now_s, level, text) -> bool:
    """처음 보는 알림이면 True. 이미 있으면 last_seen 만 갱신."""
    row = conn.execute("SELECT 1 FROM alerts WHERE key=?", (key,)).fetchone()
    if row:
        conn.execute("UPDATE alerts SET last_seen=? WHERE key=?", (now_s, key))
        return False
    conn.execute("INSERT INTO alerts(key, first_seen, last_seen, level, text, acked_at) VALUES(?,?,?,?,?,NULL)",
                 (key, now_s, now_s, level, text))
    return True


def auto_close_missing(conn, prefix, present_keys, now_s):
    """원본 파일이 사라진 알림(재투입·정리됨)은 자동으로 닫는다."""
    rows = conn.execute("SELECT key FROM alerts WHERE key LIKE ? AND acked_at IS NULL", (prefix + "%",)).fetchall()
    for (k,) in rows:
        if k not in present_keys:
            conn.execute("UPDATE alerts SET acked_at=? WHERE key=?", (now_s + " (파일 사라짐)", k))


def unacked(conn, prefix):
    return conn.execute("SELECT key, first_seen, level, text FROM alerts WHERE key LIKE ? AND acked_at IS NULL ORDER BY first_seen, key",
                        (prefix + "%",)).fetchall()


def ack(conn, key, now: datetime):
    conn.execute("UPDATE alerts SET acked_at=? WHERE key=? AND acked_at IS NULL", (fmt_ts(now), key))
    conn.commit()


def dead_letter_counts(conn):
    rows = unacked(conn, "dead_letter:")
    return len(rows), sum(1 for r in rows if r[2] == "red")


def prune(conn, now: datetime, days: int):
    cut = fmt_ts(now - timedelta(days=days))
    conn.execute("DELETE FROM snapshots WHERE ts < ?", (cut,))
    conn.execute("DELETE FROM events WHERE ts < ?", (fmt_ts(now - timedelta(days=max(days, 30))),))
