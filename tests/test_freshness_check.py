import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import freshness_check as fc


def _touch(p: Path, hours_ago: float, now: datetime):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x")
    t = (now - timedelta(hours=hours_ago)).timestamp()
    os.utime(p, (t, t))


def test_check_ok_stale_missing(tmp_path):
    now = datetime(2026, 12, 23, 12, 0)
    _touch(tmp_path / "a", 1, now)
    _touch(tmp_path / "b", 50, now)
    rows = fc.check([("a", "a", 2), ("b", "b", 48), ("c", "c", 1)], tmp_path, now)
    assert [r["status"] for r in rows] == ["OK", "STALE", "MISSING"]


def test_realert_dedupe():
    now = datetime(2026, 12, 23, 12, 0)
    rows = [{"name": "x", "status": "STALE", "age_h": 50, "limit_h": 48, "path": "x"}]
    assert fc.pick_alerts(rows, {}, now) == rows
    assert fc.pick_alerts(rows, {"x": (now - timedelta(hours=1)).isoformat()}, now) == []
    assert fc.pick_alerts(rows, {"x": (now - timedelta(hours=13)).isoformat()}, now) == rows


def test_line_one_line():
    r = [{"name": "inv", "status": "STALE", "age_h": 216, "limit_h": 48, "path": "p"}]
    assert "\n" not in fc.line(r) and "inv" in fc.line(r)
