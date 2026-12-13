"""수집기. 원본은 읽기만 하고, 결과는 control_tower_mvp\\data\\system.db 에만 쓴다.

  python collector.py --once            한 번 수집하고 종료
  python collector.py --loop 60         60초마다 반복(Ctrl+C 로 종료)
옵션: --config <파일>  --db <파일>  --now "YYYY-MM-DD HH:MM:SS"(테스트용 가짜 현재시각)
각 원본은 따로 try/except 라서 하나가 깨져도 나머지는 계속된다. 종료코드: 0=정상, 2=치명적(DB 열기 실패 등).
"""
from __future__ import annotations

import argparse
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import db  # noqa: E402
import rules  # noqa: E402
import settings  # noqa: E402
from sources import alerts_log, dead_letter, drive_root, heartbeat, queue_state, watchdog_log, worker_log  # noqa: E402
from util import fmt_ts, mask_secrets, parse_ts  # noqa: E402


def _try(name, fn, errors):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - 소스 하나의 실패가 전체를 막지 않게 한다
        errors[name] = mask_secrets(f"{type(e).__name__}: {e}")[:300]
        return None


def collect(cfg, conn, now: datetime) -> dict:
    f, thr, q = cfg["_abs"], cfg["thresholds"], cfg["_queue_dir"]
    errors: dict = {}
    data = {
        "heartbeat": _try("heartbeat", lambda: heartbeat.read(f["heartbeat"], now), errors),
        "progress": _try("progress", lambda: heartbeat.read_progress(f["progress"], now), errors),
        "queue_state": _try("queue_state", lambda: queue_state.read(f["queue_state"]), errors),
        "worker_log": _try("worker_log", lambda: worker_log.ingest(conn, f["worker_log"], thr, now), errors),
        "alerts": _try("alerts", lambda: alerts_log.read(f["alerts"]), errors),
        "watchdog": _try("watchdog", lambda: watchdog_log.read(f["watchdog_log"], now), errors),
        "root": _try("root", lambda: drive_root.read(q, now, thr), errors),
    }
    dl = _try("dead_letter", lambda: dead_letter.read(f["dead_letter_dir"]), errors)
    data["dead_letter"] = dl

    now_s = fmt_ts(now)
    dl_total = dl_new = None
    if dl is not None:
        first_run = conn.execute("SELECT COUNT(*) FROM alerts WHERE key LIKE 'dead_letter:%'").fetchone()[0] == 0
        present = set()
        for it in dl["items"]:
            key = "dead_letter:" + it["name"]
            present.add(key)
            # 처음 수집할 때 이미 있던 항목은 '확인 필요'(노랑), 그 뒤에 생긴 것은 신규(빨강)
            db.upsert_alert(conn, key, now_s, "yellow" if first_run else "red", it["error_head"] or it["name"])
        db.auto_close_missing(conn, "dead_letter:", present, now_s)
        rows = db.unacked(conn, "dead_letter:")
        dl_total, dl_new = len(rows), sum(1 for r in rows if r[2] == "red")
        data["dead_letter"]["open"] = [{"key": r[0], "name": r[0].split(":", 1)[1], "first_seen": r[1], "level": r[2], "text": r[3]} for r in rows]
    rule_rows = rules.evaluate(data, thr, now, dl_total, dl_new)
    state = {
        "collected_at": now_s,
        "worst": rules.worst(rule_rows),
        "errors": errors,
        "heartbeat": data["heartbeat"], "progress": data["progress"], "queue_state": data["queue_state"],
        "worker_log": data["worker_log"], "alerts": data["alerts"], "watchdog": data["watchdog"],
        "root": data["root"], "dead_letter": data["dead_letter"],
        "rules": rule_rows,
    }
    db.put_state(conn, now_s, state, rule_rows)
    db.prune(conn, now, int(thr.get("retention_days", 14)))
    conn.commit()
    return state


def run_once(cfg, db_path=None, now=None) -> dict:
    conn = db.connect(db_path or cfg["_db"])
    try:
        return collect(cfg, conn, now or datetime.now())
    finally:
        conn.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--once", action="store_true")
    g.add_argument("--loop", type=int, metavar="SEC")
    ap.add_argument("--config")
    ap.add_argument("--db")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    try:
        cfg = settings.load(a.config)
        cfg["_logs"].mkdir(parents=True, exist_ok=True)
    except Exception as e:  # noqa: BLE001
        print("설정 읽기 실패:", mask_secrets(e), file=sys.stderr)
        return 2
    fake = parse_ts(a.now) if a.now else None
    loop = a.loop if a.loop and a.loop > 0 else None
    while True:
        t0 = time.time()
        try:
            st = run_once(cfg, a.db, fake)
            bad = ",".join(st["errors"]) or "없음"
            print(f"[{st['collected_at']}] 수집 완료 worst={st['worst']} 실패한 원본={bad} ({time.time() - t0:.1f}s)", flush=True)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            print("수집 치명 오류:", mask_secrets(e), file=sys.stderr, flush=True)
            if not loop:
                return 2
        if not loop:
            return 0
        time.sleep(max(1, loop - (time.time() - t0)))


if __name__ == "__main__":
    sys.exit(main())
