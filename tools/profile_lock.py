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


WAIT_NOTICE_S = 15.0
LOG = LOCK.with_name("profile_lock.log")
WAITERS = LOCK.with_name("chrome_profile_waiters")


def _label() -> str:
    lb = os.environ.get("PROFILE_LOCK_LABEL")
    if lb:
        return lb
    import sys
    return " ".join([os.path.basename(sys.argv[0] or "?")] + [a for a in sys.argv[1:3]])[:80]


def _log(msg: str, path: Path | None = None) -> None:
    try:
        lp = (path.with_name("profile_lock.log") if path else LOG)
        lp.parent.mkdir(parents=True, exist_ok=True)
        with lp.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def notify(text: str) -> None:
    """대기·오류를 텔레그램 발행 토픽으로 알린다(실패해도 작업은 계속)."""
    try:
        from tools import tg_publish_approval as tg
        tg.send_text(text)
    except Exception:  # noqa: BLE001
        pass


def _holder_text(path: Path) -> str:
    try:
        parts = path.read_text(encoding="utf-8").split(None, 2)
        age = int(time.time() - int(parts[1])) if len(parts) > 1 else 0
        return f"pid {parts[0]} · {parts[2] if len(parts) > 2 else '?'} · {age}초째 사용 중"
    except (OSError, ValueError, IndexError):
        return "알 수 없음"


def status(path: Path = LOCK) -> dict:
    """현재 보유자와 대기열(살아 있는 대기자만)."""
    holder = None
    if path.exists():
        pid, _ = _owner(path)
        holder = {"alive": _alive(pid), "text": _holder_text(path)}
    waiters = []
    wd = path.with_name("chrome_profile_waiters")
    if wd.is_dir():
        for f in sorted(wd.glob("*.txt"), key=lambda x: x.stat().st_mtime):
            try:
                pid = int(f.stem)
            except ValueError:
                continue
            if _alive(pid):
                waiters.append(f.read_text(encoding="utf-8").strip())
            else:
                f.unlink(missing_ok=True)
    return {"holder": holder, "waiters": waiters}


def acquire(timeout_s: float = 600.0, *, path: Path = LOCK, poll_s: float = 2.0, label: str = "") -> None:
    global _held, _inherited
    if _held:
        _held += 1
        return
    holder = os.environ.get("PROFILE_LOCK_HOLDER", "")
    if holder.isdigit() and path.exists() and _owner(path)[0] == int(holder) and _alive(int(holder)):
        _held, _inherited = 1, True    # 부모(승인 큐 실행기)가 이미 잡은 잠금 — 자식 프로세스는 같은 소유로 통과, 해제하지 않는다
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    label = label or _label()
    t0 = time.time()
    end = t0 + timeout_s
    noticed = False
    wfile = path.with_name("chrome_profile_waiters") / f"{os.getpid()}.txt"
    try:
        while True:
            try:
                fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {int(time.time())} {label}".encode())
                os.close(fd)
                _held = 1
                os.environ["PROFILE_LOCK_HOLDER"] = str(os.getpid())   # 자식 프로세스(CLI 서브프로세스)가 상속해 교착을 피한다
                waited = int(time.time() - t0)
                _log(f"획득 [{label}] 대기 {waited}초", path)
                if noticed:
                    notify(f"▶️ 브라우저 순서 도착: {label} (대기 {waited}초) — 지금 실행합니다")
                return
            except FileExistsError:
                pid, mtime = _owner(path)
                if pid == os.getpid() or not _alive(pid) or (mtime and time.time() - mtime > STALE_S):
                    _log(f"오래된 잠금 회수 (pid {pid})", path)
                    try:
                        path.unlink()
                    except OSError:
                        pass
                    continue
                if time.time() > end:
                    msg = f"⚠️ 브라우저 대기 시간 초과: {label} — {_holder_text(path)}. 이 작업은 실행되지 않았습니다(재요청 필요)"
                    _log(msg, path)
                    notify(msg)
                    raise TimeoutError(f"Chrome 프로필 사용 중(pid {pid}) — {int(timeout_s)}초 대기 초과")
                try:
                    wfile.parent.mkdir(parents=True, exist_ok=True)
                    wfile.write_text(f"{label} ({int(time.time() - t0)}초 대기)", encoding="utf-8")
                except OSError:
                    pass
                if not noticed and time.time() - t0 > WAIT_NOTICE_S:
                    noticed = True
                    msg = f"⏳ 브라우저 대기 중: {label} — 앞 작업 끝나면 실행 ({_holder_text(path)})"
                    _log(msg, path)
                    notify(msg)
                time.sleep(poll_s)
    finally:
        wfile.unlink(missing_ok=True)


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
def profile_lock(timeout_s: float = 600.0, label: str = ""):
    """with profile_lock(): ... — 승인 큐 실행(exec_entry)이 같은 Chrome 프로필을 동시에 쓰지 않게 감싼다(재진입 가능)."""
    acquire(timeout_s, label=label)
    try:
        yield
    finally:
        release()


if __name__ == "__main__":   # python -m tools.profile_lock  → 현재 상태 출력
    st = status()
    h = st["holder"]
    print("보유:", (h["text"] + ("" if h["alive"] else " (프로세스 죽음 — 회수 대상)")) if h else "없음(비어 있음)")
    print("대기:", ", ".join(st["waiters"]) or "없음")
