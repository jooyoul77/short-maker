"""git push 직렬화 락 (#333). 프로세스 안 스레드 + 프로세스 밖 파일 락을 함께 잡는다."""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = "git_push.lock"
_GUARD = threading.Lock()
_THREAD_LOCKS: dict[str, threading.Lock] = {}
_HELD = 0


def _default_root() -> Path:
    from studio.core.paths import ROOT
    return ROOT


def lock_path(root=None) -> Path:
    env = os.environ.get("GIT_PUSH_LOCK_FILE")
    if env:
        return Path(env)
    base = os.environ.get("SHORTS_MAIN_ROOT") or root or _default_root()
    return Path(base) / "output" / "worker" / LOCK_NAME


def held_count() -> int:
    return _HELD


def _try_os_lock(fh) -> bool:
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _os_unlock(fh) -> None:
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


@contextmanager
def push_lock(root=None, timeout: float = 180.0):
    global _HELD
    path = lock_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path.resolve())
    with _GUARD:
        tlock = _THREAD_LOCKS.setdefault(key, threading.Lock())
    deadline = time.monotonic() + timeout
    if not tlock.acquire(timeout=max(timeout, 0)):
        raise TimeoutError("git push 락 대기 초과")
    fh = None
    try:
        fh = open(path, "a+")
        while not _try_os_lock(fh):
            if time.monotonic() >= deadline:
                raise TimeoutError("git push 락 대기 초과")
            time.sleep(0.2)
        with _GUARD:
            _HELD += 1
        try:
            yield path
        finally:
            with _GUARD:
                _HELD -= 1
            _os_unlock(fh)
    finally:
        if fh:
            fh.close()
        tlock.release()
