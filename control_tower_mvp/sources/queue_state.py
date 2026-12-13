"""4-4 큐 상태(queue/state.json). items[*].state 값별 개수를 센다. 값의 종류는 추측하지 않고 그대로 보여 준다."""
from __future__ import annotations

from collections import Counter

from util import read_json

EXPECTED_SCHEMA = "queue_state_v1"


def read(path) -> dict:
    d = read_json(path)
    if not isinstance(d, dict) or d.get("schema") != EXPECTED_SCHEMA:
        raise ValueError(f"형식 불일치(schema={d.get('schema') if isinstance(d, dict) else type(d).__name__!r}, 기대값 {EXPECTED_SCHEMA})")
    items = d.get("items") if isinstance(d.get("items"), dict) else {}
    by_state = Counter(str((v or {}).get("state")) for v in items.values() if isinstance(v, dict))
    counters = d.get("counters") if isinstance(d.get("counters"), dict) else {}
    archive = d.get("archive") if isinstance(d.get("archive"), list) else []
    return {
        "ok": True,
        "by_state": dict(by_state),
        "total": sum(by_state.values()),
        "consecutive_failures": counters.get("consecutive_failures"),
        "last_success_at": counters.get("last_success_at"),
        "archive_count": len(archive),
    }
