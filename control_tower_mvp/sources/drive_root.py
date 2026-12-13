"""4-8 큐 폴더 루트의 대기 후보(claude_task_*.txt). 목록 조회만 한다(파일 생성·이동·삭제 금지).

실제로 있는 문제: 이미 실행이 끝난 작업의 복사본이 루트에 남아서 워치독이 '정체'로 오판한다.
done 폴더에는 'YYYYMMDD-HHMMSS_<원래이름>' 으로 들어 있다.
판정: 루트 파일 X 가 done/processing/failed 에 있으면 '처리됨(루트 잔여 복사본)', 어디에도 없을 때만 '진짜 대기'.
진짜 대기라도 orphan_hours 보다 오래됐으면 '오래된 미처리(잔여 의심)' 으로 따로 센다(과거에 정리되지 않은 파일이 영구 빨강이 되는 것을 막음).
"""
from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path

PREFIX = re.compile(r"^\d{8}-\d{6}_(.+)$")


def _names(d: Path) -> set:
    out = set()
    if d.is_dir():
        for n in os.listdir(d):
            out.add(n)
            m = PREFIX.match(n)
            if m:
                out.add(m.group(1))
    return out


def read(queue_dir, now: datetime, thr: dict) -> dict:
    q = Path(queue_dir)
    if not q.is_dir():
        raise FileNotFoundError(f"큐 폴더를 찾을 수 없음: {q}")
    done, processing, failed = _names(q / "done"), _names(q / "processing"), _names(q / "failed")
    handled = done | processing | failed
    orphan_min = float(thr.get("orphan_hours", 72)) * 60
    pending, leftovers, orphans = [], [], []
    for f in sorted(q.glob("claude_task_*.txt")):
        if not f.is_file():
            continue
        age_min = max(0.0, (now - datetime.fromtimestamp(f.stat().st_mtime)).total_seconds() / 60)
        row = {"name": f.name, "age_min": round(age_min, 1)}
        if f.name in handled:
            leftovers.append(row)
        elif age_min >= orphan_min:
            orphans.append(row)
        else:
            pending.append(row)
    return {"ok": True, "pending": pending, "leftovers": leftovers, "orphans": orphans,
            "done_count": len(done), "root_total": len(pending) + len(leftovers) + len(orphans)}
