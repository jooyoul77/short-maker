"""W1: 3종 자원 락(gpu < phone < cpu_io, 고정 획득 순서·타임아웃·고아 정리)."""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from .runtime_config import HARD_CAP

ORDER = ("gpu", "phone", "cpu_io")
TTL = {"gpu": 5400, "phone": 900, "cpu_io": 3600}
DEFAULT_DIR = Path(__file__).with_name("locks")


class LockTimeout(TimeoutError):
    pass


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _try_create(p: Path, task_id: str, ttl: int) -> bool:
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"pid": os.getpid(), "task_id": task_id, "acquired_at": time.time(), "ttl": ttl}, f)
    return True


def reap_orphan(p: Path) -> bool:
    """소유 pid 사망 시에만 회수. TTL 초과여도 pid 생존이면 회수 금지(렌더 보호)."""
    try:
        info = json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, PermissionError):
        return False  # 없음 / 다른 스레드가 사용 중(Windows)
    except ValueError:
        # 생성 직후 아직 기록 전일 수 있음 → 2초 이상 묵은 깨진 파일만 고아 취급
        try:
            if time.time() - p.stat().st_mtime < 2:
                return False
        except OSError:
            return False
        info = {"pid": 0}
    if pid_alive(int(info.get("pid", 0))):
        return False
    try:
        p.unlink()
        return True
    except OSError:
        return False


class ResourceLocks:
    def __init__(self, lock_dir: Path | str = DEFAULT_DIR, caps: dict | None = None, side_limit=lambda: 4):
        self.dir = Path(lock_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        c = {"gpu": 1, "phone": 1}
        c.update(caps or {})
        self.caps = c
        self.side_limit = side_limit  # cpu_io 슬롯 수(동적)

    def _slots(self, name: str) -> list[Path]:
        n = self.side_limit() if name == "cpu_io" else self.caps[name]
        n = min(n, HARD_CAP)
        return [self.dir / f"{name}.{i}.lock" for i in range(n)]

    def _try_acquire(self, name: str, task_id: str) -> Path | None:
        for p in self._slots(name):
            if _try_create(p, task_id, TTL[name]) or (reap_orphan(p) and _try_create(p, task_id, TTL[name])):
                return p
        return None

    def acquire(self, needs, task_id: str = "t", timeout: float = 30.0, poll: float = 0.02) -> list[Path]:
        names = sorted(set(needs) or {"cpu_io"}, key=ORDER.index)  # 고정 순서
        deadline = time.monotonic() + timeout
        held: list[Path] = []
        for name in names:
            while True:
                p = self._try_acquire(name, task_id)
                if p:
                    held.append(p)
                    break
                if time.monotonic() >= deadline:
                    self.release(held)  # 쥔 채 대기 금지: 전부 놓고 실패
                    raise LockTimeout(f"{name} 획득 타임아웃")
                time.sleep(poll)
        return held

    @staticmethod
    def release(held) -> None:
        for p in reversed(list(held)):
            for _ in range(50):  # Windows: 리퍼가 읽는 중이면 잠깐 재시도
                try:
                    p.unlink()
                    break
                except FileNotFoundError:
                    break
                except PermissionError:
                    time.sleep(0.01)

    @contextmanager
    def hold(self, needs, task_id: str = "t", timeout: float = 30.0):
        held = self.acquire(needs, task_id, timeout)
        try:
            yield held
        finally:
            self.release(held)
