from __future__ import annotations

import json
from pathlib import Path
from studio.core.paths import ROOT

PUBLISH_STATUS = ROOT / "state" / "publish_status.json"

def _line(ch, c):
    return f"{ch} {'OK' if c.get('ok') else 'NG'} {c.get('state', '')} 대기{c.get('pending', 0)}"

def read_publish_status(path=None) -> dict:
    if path is None:
        path = PUBLISH_STATUS
    try:
        with Path(path).open(encoding='utf-8') as f:
            data = json.load(f)
        if "generated_at" not in data or "channels" not in data:
            return {"ok": False, "at": "", "lines": [], "error": "파일 형식이 잘못되었습니다."}
        return {
            "ok": True,
            "at": data["generated_at"],
            "lines": [_line(ch, data["channels"].get(ch, {})) for ch in ("youtube", "naver", "blogger", "littly")],
            "error": ""
        }
    except Exception as e:
        return {"ok": False, "at": "", "lines": [], "error": str(e)}

def publish_summary(path=None, max_lines: int = 5) -> str:
    r = read_publish_status(path)
    if not r["ok"]:
        return f"배포 현황 없음: {r["error"]}"
    lines = [f"배포 현황 {r["at"]}"] + r["lines"]
    return '\n'.join(lines[:max_lines])