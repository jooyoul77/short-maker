"""생존 신호등(관제탑) 트레이 런처. 창 없이 collector·streamlit 을 띄우고 트레이 메뉴로 다룬다.

import 만으로는 아무 일도 일어나지 않는다(프로세스·포트·아이콘·락 전부).
  python tray.py          트레이 상주
  python tray.py --stop   떠 있는 트레이를 정상 종료
"""
import logging
import logging.handlers
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

HOST = "127.0.0.1"
PORT = 8501
DASH_URL = f"http://{HOST}:{PORT}"
HEALTH_URL = DASH_URL + "/_stcore/health"
COLLECTOR_SEC = 60
LOCK = BASE / "data" / "tray.lock"
STOP = BASE / "data" / "tray.stop"
LOGDIR = BASE / "logs"
MENU_LABELS = ["대시보드 열기", "지금 즉시 수집", "재시작", "종료"]


def _pick_python() -> str:
    for name in ("pythonw.exe", "python.exe"):
        p = BASE / ".venv" / "Scripts" / name
        if p.exists():
            return str(p)
    return sys.executable


VENV_PY = _pick_python()

_log = logging.getLogger("control_tower_tray")
_children: dict = {}
_lock_children = threading.RLock()


# ---- 순수 함수 ------------------------------------------------------------------------------------------
def child_commands(py, base=None) -> dict:
    return {
        "collector": [str(py), "collector.py", "--loop", str(COLLECTOR_SEC)],
        "dashboard": [str(py), "-m", "streamlit", "run", "app.py",
                      "--server.address", HOST, "--server.port", str(PORT),
                      "--server.headless", "true",
                      "--server.fileWatcherType", "none",
                      "--browser.gatherUsageStats", "false"],
    }


def is_port_open(host=HOST, port=PORT, timeout=0.3) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_health(url=HEALTH_URL, timeout_sec=30, interval=1.0) -> bool:
    end = time.monotonic() + timeout_sec
    while True:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        if time.monotonic() + interval > end:
            return False
        time.sleep(interval)


def read_lock(path):
    try:
        return int(Path(path).read_text(encoding="utf-8").strip())
    except Exception:
        return None


def write_lock(path, pid) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(str(pid), encoding="utf-8")


def pid_alive(pid) -> bool:
    try:
        import psutil
        p = psutil.Process(int(pid))
        return p.is_running() and p.status() != psutil.STATUS_ZOMBIE
    except Exception:
        return False


def acquire_single_instance(path, pid, alive=pid_alive) -> bool:
    old = read_lock(path)
    if old is not None and old != pid and alive(old):
        return False
    write_lock(path, pid)
    return True


def stray_collectors(procs, base=BASE) -> list:
    me = os.getpid()
    base_s = str(base).lower().replace("/", "\\").rstrip("\\")
    out = []
    for pid, cmd in procs:
        if pid == me or not cmd:
            continue
        args = [str(a) for a in cmd]
        if "--loop" not in args:
            continue
        for a in args:
            low = a.lower().replace("/", "\\")
            if low.endswith("collector.py") and (
                    low == "collector.py" or low.startswith(base_s + "\\")):
                out.append(pid)
                break
    return out


def _running_procs():
    import psutil
    base_s = str(BASE).lower()
    for p in psutil.process_iter(["pid", "cmdline", "cwd"]):
        try:
            cmd = p.info.get("cmdline") or []
            cwd = (p.info.get("cwd") or "").lower()
            # 상대경로 collector.py 는 cwd 가 이 폴더일 때만 같은 collector 로 본다.
            if cmd and any(str(a).lower().endswith("collector.py") for a in cmd):
                if "collector.py" in [str(a).lower() for a in cmd] and cwd != base_s:
                    continue
                yield p.info["pid"], cmd
        except Exception:
            continue


def request_stop(path=STOP) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")


def stop_requested(path=STOP) -> bool:
    return Path(path).exists()


def make_icon_image(color="green", size=64):
    from PIL import Image, ImageDraw
    on = {"green": (46, 204, 113), "yellow": (241, 196, 15), "red": (231, 76, 60)}.get(
        color, (46, 204, 113))
    off = (70, 70, 70)
    img = Image.new("RGBA", (size, size), (30, 30, 30, 255))
    d = ImageDraw.Draw(img)
    r = size // 6
    cx = size // 2
    for i, name in enumerate(("red", "yellow", "green")):
        cy = size * (2 * i + 1) // 6
        c = on if name == color else off
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c)
    return img


# ---- 로그 -----------------------------------------------------------------------------------------------
def _setup_log() -> None:
    if _log.handlers:
        return
    LOGDIR.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(
        LOGDIR / "tray.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    _log.addHandler(h)
    _log.setLevel(logging.INFO)


def log(msg) -> None:
    from util import mask_secrets
    try:
        _setup_log()
        _log.info(mask_secrets(msg))
    except Exception:
        pass


# ---- 자식 프로세스 --------------------------------------------------------------------------------------
def _spawn(name, cmd):
    LOGDIR.mkdir(parents=True, exist_ok=True)
    out = open(LOGDIR / f"{'collector' if name == 'collector' else 'streamlit'}.log", "ab")
    flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(cmd, cwd=str(BASE), creationflags=flags, stdin=subprocess.DEVNULL,
                            stdout=out, stderr=subprocess.STDOUT)
    _children[name] = proc
    log(f"{name} 기동 pid={proc.pid} (python={VENV_PY})")
    return proc


def start_children() -> None:
    with _lock_children:
        cmds = child_commands(VENV_PY, BASE)
        started = []
        if is_port_open():
            log("기존 8501 사용(외부에서 띄운 대시보드)")
        else:
            started.append(("dashboard", _spawn("dashboard", cmds["dashboard"])))
        try:
            strays = stray_collectors(_running_procs(), BASE)
        except Exception as e:
            log(f"collector 탐색 실패: {e}")
            strays = []
        if strays:
            log(f"기존 collector 사용(pid {strays[0]})")
        else:
            started.append(("collector", _spawn("collector", cmds["collector"])))
    time.sleep(5)
    for name, proc in started:
        rc = proc.poll()
        if rc is not None:
            log(f"{name} 5초 안에 종료 rc={rc} — logs\\{'collector' if name == 'collector' else 'streamlit'}.log 확인")
        else:
            log(f"{name} 정상 기동 확인")


def stop_children() -> None:
    with _lock_children:
        items = list(_children.items())
        _children.clear()
    for name, proc in items:
        try:
            if proc.poll() is not None:
                continue
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
            # streamlit 자식 트리까지 정리(자기가 띄운 PID 만)
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            log(f"{name} 종료 pid={proc.pid}")
        except Exception as e:
            log(f"{name} 종료 실패: {e}")


# ---- 액션 -----------------------------------------------------------------------------------------------
def _bg(fn):
    def run():
        try:
            fn()
        except Exception as e:
            log(f"액션 오류: {fn.__name__}: {e}")
    threading.Thread(target=run, daemon=True).start()


def action_open_dashboard() -> None:
    if not is_port_open():
        cmds = child_commands(VENV_PY, BASE)
        with _lock_children:
            _spawn("dashboard", cmds["dashboard"])
    if wait_health(timeout_sec=30):
        webbrowser.open(DASH_URL)
    else:
        log("대시보드가 30초 안에 뜨지 않음 — logs\\streamlit.log 확인")


def action_collect_now() -> None:
    r = subprocess.run([VENV_PY, "collector.py", "--once"], cwd=str(BASE), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=60,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    lines = (r.stdout or "").strip().splitlines()
    log(f"즉시 수집 rc={r.returncode} {lines[-1] if lines else ''}")


def action_restart() -> None:
    stop_children()
    time.sleep(2)
    start_children()


_icon = None


def shutdown(icon=None) -> None:
    stop_children()
    for p in (LOCK, STOP):
        try:
            Path(p).unlink()
        except FileNotFoundError:
            pass
        except Exception as e:
            log(f"파일 삭제 실패 {p}: {e}")
    ic = icon or _icon
    if ic is not None:
        ic.stop()


def build_menu(on_open, on_collect, on_restart, on_quit):
    import pystray
    return pystray.Menu(
        pystray.MenuItem(MENU_LABELS[0], lambda i, it: on_open(), default=True),
        pystray.MenuItem(MENU_LABELS[1], lambda i, it: on_collect()),
        pystray.MenuItem(MENU_LABELS[2], lambda i, it: on_restart()),
        pystray.MenuItem(MENU_LABELS[3], lambda i, it: on_quit()),
    )


def _watch_stop(icon) -> None:
    while True:
        time.sleep(2)
        try:
            if stop_requested(STOP):
                log("--stop 요청 수신")
                shutdown(icon)
                return
        except Exception as e:
            log(f"stop 감시 오류: {e}")


def stop_running(lock=LOCK, stop=STOP, wait_sec=20, alive=pid_alive) -> int:
    pid = read_lock(lock)
    if pid is None or not alive(pid):
        return 1
    request_stop(stop)
    end = time.monotonic() + wait_sec
    while time.monotonic() < end:
        if not Path(lock).exists():
            return 0
        time.sleep(0.5)
    return 1


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--stop" in argv:
        return stop_running()
    global _icon
    pid = os.getpid()
    if not acquire_single_instance(LOCK, pid):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0, "이미 실행 중입니다. 트레이의 생존 신호등 아이콘을 확인하세요.", "생존 신호등", 0x40)
        except Exception:
            pass
        return 0
    try:
        STOP.unlink()
    except FileNotFoundError:
        pass
    except Exception:
        pass
    try:
        import pystray
        log(f"트레이 시작 pid={pid} python={VENV_PY}")
        _bg_start = threading.Thread(target=lambda: _safe(start_children), daemon=True)
        _bg_start.start()
        menu = build_menu(lambda: _bg(action_open_dashboard), lambda: _bg(action_collect_now),
                          lambda: _bg(action_restart), lambda: _bg(shutdown))
        _icon = pystray.Icon("control_tower", make_icon_image(), "생존 신호등(관제탑)", menu)
        threading.Thread(target=_watch_stop, args=(_icon,), daemon=True).start()
        _icon.run()
    except Exception as e:
        log(f"트레이 오류: {e}")
        return 1
    finally:
        stop_children()
        for p in (LOCK, STOP):
            try:
                Path(p).unlink()
            except Exception:
                pass
    return 0


def _safe(fn) -> None:
    try:
        fn()
    except Exception as e:
        log(f"{fn.__name__} 오류: {e}")


if __name__ == "__main__":
    raise SystemExit(main())
