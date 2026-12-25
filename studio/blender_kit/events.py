"""logs/process_events.jsonl 에 domain=blender 이벤트 1줄 기록(실패해도 무영향)."""
from __future__ import annotations
import json, time
from pathlib import Path

LOG = Path(__file__).resolve().parents[2] / "logs" / "process_events.jsonl"

def log_event(stage: str, result: str, task_id: str = "", reason_code: str = "", log: Path = LOG, **extra) -> dict:
    ev = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S+09:00"), "task_id": task_id, "track": "infra",
          "stage": stage, "result": result, "reason_code": reason_code, "est_cost_usd": 0.0,
          "domain": "blender", "status": "ok" if result == "pass" else "blocked", **extra}
    try:
        with open(log, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")
    except Exception:
        pass
    return ev
