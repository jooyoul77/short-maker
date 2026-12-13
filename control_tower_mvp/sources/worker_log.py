"""4-3 워커 로그(worker.log) 증분 읽기. 읽은 위치는 DB(ingest_state)에만 저장한다.

알려진 줄 형식:
  [2026-12-13 23:44:39] === 클로드 task 시작: <이름> ===
  [2026-12-13 23:45:47] === 클로드 task 완료: <이름> (68s) -> done\\<파일>_result.log ===
  [2026-12-13 22:49:34] 워커 시작. 큐: ...
실패 줄의 정확한 문구는 아직 모른다. 위 세 형식이 아닌 줄 중 '실패/failed/Traceback/오류'가 들어간 줄은
status=failed_candidate 로 저장하고 원문(비밀값 가림)을 그대로 보여 준다. 문구를 추측해서 분류하지 않는다.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import db
from util import fmt_ts, mask_secrets, parse_ts, tail_lines

TS = r"\[(?P<ts>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\]"
RE_START = re.compile(r"^" + TS + r"\s*=== 클로드 task 시작: (?P<name>\S+) ===")
RE_DONE = re.compile(r"^" + TS + r"\s*=== 클로드 task 완료: (?P<name>\S+) \((?P<sec>\d+)s\)")
RE_WSTART = re.compile(r"^" + TS + r"\s*워커 시작")
RE_TS = re.compile(r"^" + TS)
FAIL_WORDS = ("실패", "failed", "traceback", "오류")


def ingest(conn, path, thr, now: datetime) -> dict:
    p = Path(path)
    st = p.stat()
    size = st.st_size
    row = db.get_ingest(conn, "worker.log")
    first = row is None
    if first:
        start = max(0, size - int(thr.get("worker_log_first_read_bytes", 1048576)))
    else:
        start = row[0] if size >= row[0] else 0  # 줄어들었으면 로테이션 → 처음부터
    with open(p, "rb") as f:
        f.seek(start)
        data = f.read()
    cut = data.rfind(b"\n")
    if cut < 0:
        consumed, new_off = b"", start  # 아직 한 줄도 끝나지 않음
    else:
        consumed, new_off = data[: cut + 1], start + cut + 1
    lines = consumed.decode("utf-8", errors="replace").splitlines()
    if first and start > 0 and lines:
        lines = lines[1:]  # 처음 읽을 때 잘린 첫 줄 버림
    last_ts = fmt_ts(now)
    n_new = 0
    for ln in lines:
        m = RE_START.match(ln)
        if m:
            db.add_event(conn, m["ts"], "worker.log", m["name"], "started")
            last_ts = m["ts"]
            n_new += 1
            continue
        m = RE_DONE.match(ln)
        if m:
            db.add_event(conn, m["ts"], "worker.log", m["name"], "done", f"{m['sec']}s")
            last_ts = m["ts"]
            n_new += 1
            continue
        m = RE_WSTART.match(ln)
        if m:
            db.add_event(conn, m["ts"], "worker.log", "worker", "worker_start")
            last_ts = m["ts"]
            n_new += 1
            continue
        m = RE_TS.match(ln)
        if m:
            last_ts = m["ts"]
        low = ln.lower()
        # 워커가 직접 쓴 시각 접두 줄만 본다(git 이 찍는 'create mode ... traceback.py' 같은 이어지는 줄은 제외)
        if m and any(w in low for w in FAIL_WORDS):
            db.add_event(conn, last_ts, "worker.log", mask_secrets(ln.strip())[:200], "failed_candidate")
            n_new += 1
    db.set_ingest(conn, "worker.log", new_off, st.st_mtime, size)
    conn.commit()

    today = now.strftime("%Y-%m-%d")
    counts = dict(conn.execute(
        "SELECT status, COUNT(*) FROM events WHERE source='worker.log' AND ts >= ? GROUP BY status", (today,)).fetchall())
    fails = [r[0] for r in conn.execute(
        "SELECT ts || '  ' || name FROM events WHERE source='worker.log' AND status='failed_candidate' AND ts >= ? ORDER BY ts DESC LIMIT 10",
        (today,)).fetchall()]
    last_start = conn.execute(
        "SELECT ts FROM events WHERE source='worker.log' AND status='worker_start' ORDER BY ts DESC LIMIT 1").fetchone()
    tail = [mask_secrets(x)[:300] for x in tail_lines(p, 32768)[-20:]]
    return {
        "ok": True,
        "first_read": first,
        "new_events": n_new,
        "today_started": counts.get("started", 0),
        "today_done": counts.get("done", 0),
        "today_failed_candidates": counts.get("failed_candidate", 0),
        "today_restarts": counts.get("worker_start", 0),
        "last_worker_start": last_start[0] if last_start else None,
        "failed_samples": fails,
        "tail": tail,
        "size": size,
    }
