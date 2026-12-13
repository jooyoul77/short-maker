"""4-6 알림 이력(alerts.jsonl). 한 줄이 JSON: {"at","kind","text","cause"?}. 최근 n건."""
from __future__ import annotations

import json

from util import mask_secrets, tail_lines


def read(path, n: int = 20) -> dict:
    rows, bad = [], 0
    for ln in tail_lines(path, 262144):
        ln = ln.strip()
        if not ln:
            continue
        try:
            d = json.loads(ln)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(d, dict):
            rows.append({"at": d.get("at", ""), "kind": d.get("kind", ""),
                         "text": mask_secrets(" ".join(str(d.get("text", "")).split()))[:300]})
    return {"ok": True, "items": rows[-n:][::-1], "bad_lines": bad}
