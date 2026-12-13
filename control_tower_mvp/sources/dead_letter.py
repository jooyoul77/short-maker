"""4-5 dead_letter 폴더 목록. 건수는 '*.json'(오류 파일 '*.json.error.json' 제외) 기준. 목록 조회와 앞부분 읽기만 한다."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from util import fmt_ts, mask_secrets


def read(dir_path) -> dict:
    p = Path(dir_path)
    if not p.is_dir():
        raise FileNotFoundError(f"dead_letter 폴더 없음: {p}")
    items = []
    for f in sorted(p.iterdir(), key=lambda x: x.name):
        if not f.is_file() or not f.name.endswith(".json") or f.name.endswith(".error.json"):
            continue
        head = ""
        err = p / (f.name + ".error.json")
        if err.is_file():
            try:
                raw = err.read_text(encoding="utf-8", errors="replace")[:600]
                head = " ".join(mask_secrets(raw).split())[:200]  # 가린 뒤에 자른다
            except OSError:
                head = "(오류 파일을 읽지 못함)"
        items.append({"name": f.name, "mtime": fmt_ts(datetime.fromtimestamp(f.stat().st_mtime)), "error_head": head})
    return {"ok": True, "items": items, "count": len(items)}
