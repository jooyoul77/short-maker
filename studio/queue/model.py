"""큐 상태 상수·idempotency 키·lease 계산 (#190)."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL_DIR = ROOT / "output" / "worker"
TIME_FMT = "%Y-%m-%d %H:%M:%S"
SCHEMA = "queue_state_v1"

PENDING, PROCESSING, DONE, FAILED, DEAD, ARCHIVED = "pending", "processing", "done", "failed", "dead_letter", "archived"
LEASE_SEC = 600
MAX_ATTEMPTS = 3
MAX_LEASE_RECOVERIES = 5
RETRY_DELAYS = (60, 180)


def fmt(t: datetime) -> str:
    return t.strftime(TIME_FMT)


def parse(s) -> datetime | None:
    try:
        return datetime.strptime(s, TIME_FMT)
    except (TypeError, ValueError):
        return None


def kind_of(name: str) -> str:
    n = name.lower()
    if n.startswith("direct_run_") and n.endswith(".json"):
        return "direct"
    return "order" if n.endswith(".json") else "task"


def normalize(data: bytes) -> bytes:
    """BOM·CRLF 차이는 같은 내용으로 본다 (드라이브 CRLF / git LF 이중 투입이 한 번만 돌게)."""
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data.replace(b"\r\n", b"\n")


def idempotency_key(kind: str, data: bytes) -> str:
    return "qk_" + hashlib.sha1(kind.encode() + b"\n" + normalize(data)).hexdigest()[:16]


def lease(owner: str, pid: int, now: datetime, acquired: str | None = None) -> dict:
    return {"owner": owner, "pid": pid, "acquired_at": acquired or fmt(now),
            "expires_at": fmt(now + timedelta(seconds=LEASE_SEC)), "renewed_at": fmt(now)}


def lease_expired(ls: dict | None, now: datetime) -> bool:
    exp = parse((ls or {}).get("expires_at"))
    return exp is None or now >= exp


def read_json(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def write_json(p: Path, data) -> bool:
    """tmp -> os.replace 원자적 쓰기 (UTF-8, BOM 없음)."""
    p = Path(p)
    tmp = p.with_name(f"{p.name}.{os.getpid()}.part")
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
        os.replace(tmp, p)
        return True
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False
