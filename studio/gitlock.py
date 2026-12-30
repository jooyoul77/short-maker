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
def push_lock(root=None, timeout: float = 180.0, path=None):
    global _HELD
    path = Path(path) if path else lock_path(root)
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


@contextmanager
def snapshot_lock(root=None, timeout: float = 120.0):
    """스냅샷 커밋(add/commit) 구간 전용 짧은 락. push 락과 파일이 달라 claude 본 실행·push 와 무관."""
    with push_lock(root, timeout, path=lock_path(root).with_name("git_snapshot.lock")) as p:
        yield p


# ── .git/index.lock 안전 정리 + 1회 재시도 (poll·스냅샷 커밋 충돌 방지) ──
STALE_LOCK_SEC = 60


def git_running() -> bool:
    """git.exe 프로세스가 하나라도 살아 있으면 True. 확인 불가면 True(삭제 쪽을 막는 안전 방향)."""
    import subprocess
    try:
        if os.name == "nt":
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq git.exe", "/NH", "/FO", "CSV"],
                                 capture_output=True, text=True, timeout=10).stdout
            return "git.exe" in out.lower()
        return subprocess.run(["pgrep", "-x", "git"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return True


def clear_stale_index_lock(repo, max_age: float = STALE_LOCK_SEC, running=None, now=None) -> str:
    """git.exe 가 없고 max_age 초 넘은 .git/index.lock 만 삭제. 반환: 'none'|'young'|'git_running'|'removed'|'error:<사유>'."""
    lock = Path(repo) / ".git" / "index.lock"
    if not lock.exists():
        return "none"
    try:
        age = (time.time() if now is None else now) - lock.stat().st_mtime
        if age < max_age:
            return "young"
        if (running or git_running)():
            return "git_running"
        lock.unlink()
        return "removed"
    except OSError as e:
        return f"error:{lock}: {type(e).__name__}: {e}"


def run_git_retry(args, repo, timeout: int = 90, runner=None):
    """(rc, 출력) 쌍을 돌려준다. 이름 충돌 수정: 예전엔 아래 run_git(CompletedProcess)에 가려져 호출 불가였다.
    git 을 실행하되 index.lock 오류면 죽은 락을 정리한 뒤 1회만 재시도. 반환 (rc, 출력)."""
    import subprocess
    run = runner or (lambda a: subprocess.run(["git", *a], cwd=str(repo), capture_output=True, timeout=timeout))
    for attempt in (0, 1):
        r = run(list(args))
        out = (r.stdout + r.stderr).decode("utf-8", "replace") if isinstance(r.stdout, bytes) else f"{r.stdout}{r.stderr}"
        if r.returncode == 0 or attempt == 1 or "index.lock" not in out:
            return r.returncode, out
        if clear_stale_index_lock(repo) != "removed":
            return r.returncode, out


# ── git 호출 타임아웃: 초과 시 프로세스 트리 종료 + stale index.lock 정리 ──
GIT_TIMEOUT_SEC = 120


def run_git(args, cwd, timeout: float = GIT_TIMEOUT_SEC, **kw):
    """git 실행. 시간 초과면 프로세스 트리를 종료하고 clear_stale_index_lock 호출 후 rc=124 CompletedProcess 반환."""
    import subprocess
    cap = kw.pop("capture_output", False)
    if cap:
        kw["stdout"] = kw["stderr"] = subprocess.PIPE
    p = subprocess.Popen(["git", *args], cwd=str(cwd), **kw)
    try:
        out, err = p.communicate(timeout=timeout)
        return subprocess.CompletedProcess(p.args, p.returncode, out, err)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        else:
            p.kill()
        try:
            out, err = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out = err = None
        clear_stale_index_lock(cwd, max_age=0)
        msg = f"git {' '.join(args)} timeout {timeout}s"
        if isinstance(err, bytes):
            err = err + msg.encode()
        else:
            err = (err or "") + msg
        return subprocess.CompletedProcess(p.args, 124, out, err)
