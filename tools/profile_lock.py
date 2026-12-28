"""로그인 Chrome 프로필 공용 락 — 발행 실행기들이 동시에 브라우저를 잡아 TargetClosedError 나는 것을 막는다.

락 파일에 pid·시각을 적고 O_EXCL 로 만든다. 주인 pid 가 죽었거나 max_age 초과면 좀비 락으로 보고 회수한다.
사용: with profile_lock(): ...  (타임아웃이면 TimeoutError, 블록 종료·예외 시 반드시 해제)
"""
from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "state" / "approved_publish" / "chrome_profile.lock"


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _stale(path: Path, max_age: float) -> bool:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        pid, at = int(d.get("pid", 0)), float(d.get("at", 0))
    except (OSError, ValueError):
        try:  # 쓰는 중이거나 깨진 파일: 수정 시각으로만 판단
            return time.time() - path.stat().st_mtime > max_age
        except OSError:
            return False
    return not _pid_alive(pid) or time.time() - at > max_age


@contextlib.contextmanager
def profile_lock(path: Path | None = None, *, timeout: float = 3600, max_age: float = 2700,
                 poll: float = 2.0, sleep=time.sleep):
    p = Path(path) if path else LOCK_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "at": time.time()}, f)
            break
        except FileExistsError:
            if _stale(p, max_age):
                with contextlib.suppress(OSError):
                    p.unlink()
                continue
            if time.time() >= deadline:
                raise TimeoutError(f"chrome profile lock 대기 초과: {p}")
            sleep(poll)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            p.unlink()
