"""설정 읽기. config.json 의 경로(루트 기준 상대경로)를 절대경로로 풀어 준다."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def load(path=None) -> dict:
    import os
    p = Path(path or os.environ.get("CT_CONFIG") or BASE / "config.json")
    cfg = json.loads(p.read_text(encoding="utf-8-sig"))
    root = Path(cfg["paths"]["root"])
    cfg["_abs"] = {k: root / v for k, v in cfg["files"].items()}
    cfg["_queue_dir"] = Path(cfg["paths"]["queue_dir"])
    cfg["_db"] = Path(cfg["paths"].get("db") or BASE / "data" / "system.db")
    cfg["_logs"] = BASE / "logs"
    return cfg
