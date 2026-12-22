import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diag_snapshot as d


def test_classify():
    assert d.classify(False, 3, 99, 15)[0] == "DEAD"
    assert d.classify(True, 2, 20, 15)[0] == "STALLED"
    assert d.classify(True, 0, 999, 15)[0] == "HEALTHY"   # 할 일 없으면 조용해도 정상
    assert d.classify(True, 2, 5, 15)[0] == "HEALTHY"


def test_status_and_alert_cooldown(tmp_path):
    now = datetime(2026, 12, 22, 12, 0, 0)
    old = (now - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
    logs = {"worker.log": {"exists": True, "modified": old}, "chat/worker.log": {"exists": False}}
    alive = {"studio.worker": True, "github_chat_worker": False}
    ds = d.daemon_status(alive, logs, {"studio.worker": 1, "github_chat_worker": 0}, now)
    assert ds["studio.worker"]["state"] == "STALLED" and ds["studio.worker"]["needs_escalation"]
    assert ds["github_chat_worker"]["state"] == "DEAD"
    sent = []
    sp = tmp_path / "st.json"
    f = lambda t: sent.append(t) or True
    assert len(d.maybe_alert(ds, f, sp, now)) == 2
    assert d.maybe_alert(ds, f, sp, now + timedelta(minutes=10)) == []      # 쿨다운
    assert len(d.maybe_alert(ds, f, sp, now + timedelta(minutes=61))) == 2  # 쿨다운 후
