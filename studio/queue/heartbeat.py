"""워커 heartbeat (#190). 워치독이 워커 밖에서 이 파일만 보고 생사를 판정한다."""
from __future__ import annotations

import csv
import io
import os
import socket
import subprocess
import threading
from datetime import datetime
from pathlib import Path

from .model import LOCAL_DIR, fmt, parse, read_json, write_json

NAME = "heartbeat.json"
SCHEMA = "queue_heartbeat_v1"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STALE_SEC = 600
GRACE_SEC = 120


def pid_alive(pid) -> bool:
    """파이썬 프로세스로 살아 있는가 (PID 재사용으로 남의 프로세스를 워커로 보지 않는다). 확인 불가면 True."""
    if not pid:
        return False
    try:
        if os.name != "nt":
            os.kill(int(pid), 0)
            return True
        r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/FO", "CSV", "/NH"], capture_output=True,
                           timeout=15, creationflags=NOWIN)
        rows = csv.reader(io.StringIO(r.stdout.decode("mbcs", "replace")))
        return any(len(x) > 1 and x[1] == str(pid) and "python" in x[0].lower() for x in rows)
    except ProcessLookupError:
        return False
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return True


def lock_held(local_dir: Path = LOCAL_DIR) -> bool:
    """output/worker/worker.lock 을 누가 잡고 있는가 = 워커 프로세스가 살아 있는가."""
    p = Path(local_dir) / "worker.lock"
    if os.name != "nt" or not p.exists():
        return False
    import msvcrt
    try:
        with open(p, "a+") as fh:
            fh.seek(0)
            try:
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        return False
    return False


def write_heartbeat(data: dict, path: Path | None = None) -> bool:
    return write_json(path or LOCAL_DIR / NAME, data)


def read_heartbeat(path: Path | None = None) -> dict | None:
    d = read_json(path or LOCAL_DIR / NAME)
    return d if isinstance(d, dict) else None


def beat_age(hb: dict | None, now: datetime) -> float | None:
    t = parse((hb or {}).get("last_beat"))
    return None if t is None else (now - t).total_seconds()


def is_alive(hb: dict | None, now: datetime, alive=pid_alive) -> bool:
    age = beat_age(hb, now)
    if age is None or age >= STALE_SEC:
        return False
    return age < GRACE_SEC or alive(hb.get("pid"))


class Heartbeat:
    """워커 한 프로세스의 heartbeat 상태. beat() 는 매 틱, success() 는 성공 직후에만."""

    def __init__(self, path: Path | None = None, clock=datetime.now, pid: int | None = None, mirror: Path | None = None):
        self.path = Path(path or LOCAL_DIR / NAME)
        self.clock = clock
        self.pid = pid or os.getpid()
        self.mirror = mirror
        self.started_at = fmt(clock())
        self.worker_id = f"{socket.gethostname()}:{self.pid}:{self.started_at.replace(' ', 'T')}"
        self.last_success = None
        self.current: dict | None = None
        self.queue = {"pending": 0, "processing": 0}
        self.consecutive_failures = 0
        self._lock = threading.Lock()

    def data(self) -> dict:
        return {"schema": SCHEMA, "worker_id": self.worker_id, "pid": self.pid, "started_at": self.started_at,
                "last_beat": fmt(self.clock()), "last_success": self.last_success, "current": self.current,
                "queue": self.queue, "consecutive_failures": self.consecutive_failures}

    def beat(self) -> bool:
        with self._lock:
            d = self.data()
            ok = write_heartbeat(d, self.path)
            if self.mirror and self.mirror.is_dir():      # 드라이브는 best-effort
                write_json(self.mirror / NAME, d)
            return ok

    def start(self, kind: str, name: str) -> None:
        self.current = {"kind": kind, "name": name, "started_at": fmt(self.clock())}
        self.beat()

    def finish(self) -> None:
        self.current = None
        self.beat()

    def success(self) -> None:
        self.last_success = fmt(self.clock())
        self.beat()
