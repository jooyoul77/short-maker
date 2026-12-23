"""침묵 실패 단일 헬스체크: 상태 파일이 N시간 넘게 안 바뀌면 1줄 경보(텔레그램 + GitHub 채팅방).

  python tools/freshness_check.py            # 점검 + 경보 전송
  python tools/freshness_check.py --dry-run  # 표만 출력, 전송·상태 기록 없음
종료코드: 0 전부 신선 / 1 stale 있음. 같은 항목은 REALERT_H 시간에 1회만 경보한다.
읽기 전용(대상 파일은 건드리지 않음). 토큰 값은 출력하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "output" / "worker" / "freshness_alert.json"
REALERT_H = 12.0

# (이름, 상대경로, 최대 허용 시간)
TARGETS = [
    ("worker_status", "output/worker/status.json", 1.0),
    ("blog_auto_heartbeat", "blog_auto/state/heartbeat.json", 26.0),
    ("blog_auto_runs", "blog_auto/state/runs.jsonl", 26.0),
    ("blog_auto_status", "blog_auto/state/status.json", 30.0),
    ("blog_inventory", "blog_auto/state/inventory.json", 48.0),
    ("blogger_indexed", "blog_auto/state/blogger_indexed.json", 36.0),
    ("ref_summary", "out/ref_summary_latest.md", 30.0),
    ("longform_latest", "out/longform_latest.md", 48.0),
]


def check(targets=TARGETS, root: Path = ROOT, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now()
    rows = []
    for name, rel, limit in targets:
        p = root / rel
        try:
            age = (now - datetime.fromtimestamp(p.stat().st_mtime)).total_seconds() / 3600
            status = "STALE" if age > limit else "OK"
        except OSError:
            age, status = None, "MISSING"
        rows.append({"name": name, "path": rel, "limit_h": limit, "age_h": age, "status": status})
    return rows


def pick_alerts(rows: list[dict], sent: dict, now: datetime, realert_h: float = REALERT_H) -> list[dict]:
    """경보 대상: 문제 항목 중 최근 realert_h 안에 경보 안 한 것."""
    out = []
    for r in rows:
        if r["status"] == "OK":
            continue
        last = sent.get(r["name"])
        if last and (now - datetime.fromisoformat(last)).total_seconds() / 3600 < realert_h:
            continue
        out.append(r)
    return out


def line(rows: list[dict]) -> str:
    parts = [f"{r['name']} " + ("없음" if r["age_h"] is None else f"{r['age_h']:.0f}h 정지(기준 {r['limit_h']:g}h)") for r in rows]
    return "⚠️ 침묵 실패 의심: " + " / ".join(parts)


def notify(text: str) -> list[str]:
    res = []
    try:
        sys.path.insert(0, str(ROOT))
        from studio.queue.notify import send
        res.append("telegram=" + send("freshness", text))
    except Exception as e:
        res.append("telegram=fail:" + type(e).__name__)
    try:
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "github_chat_worker.py"), "--say", text,
                            "--who", "freshness_check"], timeout=60, capture_output=True)
        res.append(f"github={'ok' if r.returncode == 0 else 'fail:%d' % r.returncode}")
    except Exception as e:
        res.append("github=fail:" + type(e).__name__)
    return res


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    now = datetime.now()
    rows = check(now=now)
    for r in rows:
        age = "-" if r["age_h"] is None else f"{r['age_h']:.1f}h"
        print(f"{r['status']:7} {r['name']:20} {age:>8} / {r['limit_h']:g}h  {r['path']}")
    bad = [r for r in rows if r["status"] != "OK"]
    if bad and not a.dry_run:
        try:
            sent = json.loads(STATE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sent = {}
        todo = pick_alerts(bad, sent, now)
        if todo:
            print(" ".join(notify(line(todo))))
            sent.update({r["name"]: now.isoformat() for r in todo})
            STATE.parent.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps(sent, ensure_ascii=False), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
