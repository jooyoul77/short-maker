from __future__ import annotations

import json
import os
import datetime
from pathlib import Path
from studio.publish_schedule import SCHEMA, RUNS_MAX, STATUS_FILE

def write_status_atomic(data: dict, path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)

def _read(path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except:
        pass
    return {}

def record_status(entry: dict, *, path=None) -> None:
    if path is None:
        path = STATUS_FILE
    d = _read(path)
    runs = list(d.get("runs", [])) + [entry]
    runs = runs[-RUNS_MAX:]
    d["schema"] = SCHEMA
    d["runs"] = runs
    d.setdefault("channels", {})
    d.setdefault("generated_at", datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
    write_status_atomic(d, path)

def status(*, root=None, now=None, write=True) -> dict:
    if root is None:
        from studio.core.paths import ROOT
        root = ROOT
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    from studio.publish_channels import channel_status
    from studio.publish_schedule import CHANNELS
    path = Path(root) / "state" / "publish_status.json"
    runs = _read(path).get("runs", [])
    result = {
        "schema": SCHEMA,
        "generated_at": now.isoformat(timespec="seconds"),
        "channels": {c: channel_status(c, root=root, now=now) for c in CHANNELS},
        "runs": runs
    }
    if write:
        write_status_atomic(result, path)
    return result