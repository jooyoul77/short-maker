"""로그인 Chrome 프로필 단일 사용 잠금.

원인(2026-12-29): 같은 프로필을 여러 클로드 작업·워커가 동시에 열어 `TargetClosedError` 가 나고,
한쪽의 테스트 클립이 다른 쪽 정리 작업에 먼저 지워졌다. 프로세스 간 O_EXCL 잠금 파일로 한 번에 하나만 연다.
오래된 잠금(소유 프로세스 종료·40분 초과)은 자동 회수한다. 같은 프로세스 안의 중복 획득은 통과(재진입).
"""
from __future__ import annotations

import ctypes
import os
import time
from pathlib import Path

LOCK = Path(__file__).resolve().parents[1] / "state" / "chrome_profile.lock"
STALE_S = 40 * 60
_held = 0
_inherited = False


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    h = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION (os.kill 은 Windows 에서 프로세스를 죽이므로 쓰지 않는다)
    if not h:
        return False
    code = ctypes.c_ulong()
    ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(h)
    return bool(ok) and code.value == 259   # STILL_ACTIVE


def _owner(path: Path) -> tuple[int, float]:
    try:
        pid = int(path.read_text(encoding="utf-8").split()[0])
    except (OSError, ValueError, IndexError):
        pid = 0
    try:
        return pid, path.stat().st_mtime
    except OSError:
        return pid, 0.0


def acquire(timeout_s: float = 600.0, *, path: Path = LOCK, poll_s: float = 2.0) -> None:
    global _held, _inherited
    if _held:
        _held += 1
        return
    holder = os.environ.get("PROFILE_LOCK_HOLDER", "")
    if holder.isdigit() and path.exists() and _owner(path)[0] == int(holder) and _alive(int(holder)):
        _held, _inherited = 1, True    # 부모(승인 큐 실행기)가 이미 잡은 잠금 — 자식 프로세스는 같은 소유로 통과, 해제하지 않는다
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    end = time.time() + timeout_s
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, f"{os.getpid()} {int(time.time())}".encode())
            os.close(fd)
            _held = 1
            os.environ["PROFILE_LOCK_HOLDER"] = str(os.getpid())   # 자식 프로세스(CLI 서브프로세스)가 상속해 교착을 피한다
            return
        except FileExistsError:
            pid, mtime = _owner(path)
            if pid == os.getpid() or not _alive(pid) or (mtime and time.time() - mtime > STALE_S):
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            if time.time() > end:
                raise TimeoutError(f"Chrome 프로필 사용 중(pid {pid}) — {int(timeout_s)}초 대기 초과")
            time.sleep(poll_s)


def release(*, path: Path = LOCK) -> None:
    global _held, _inherited
    if not _held:
        return
    _held -= 1
    if _held == 0:
        if _inherited:
            _inherited = False
            return
        os.environ.pop("PROFILE_LOCK_HOLDER", None)
        try:
            path.unlink()
        except OSError:
            pass


from contextlib import contextmanager  # noqa: E402


@contextmanager
def profile_lock(timeout_s: float = 600.0):
    """with profile_lock(): ... — 승인 큐 실행(exec_entry)이 같은 Chrome 프로필을 동시에 쓰지 않게 감싼다(재진입 가능)."""
    acquire(timeout_s)
    try:
        yield
    finally:
        release()
