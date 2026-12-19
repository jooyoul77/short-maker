"""로컬 수집기(외부 호출 없음): 주문서 JSON 로드."""
from __future__ import annotations

import json
from pathlib import Path


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_order(path: Path) -> dict:
    d = load_json(path)
    for k in ("title", "lines"):
        if k not in d:
            raise ValueError(f"주문서에 {k} 없음")
    return d
