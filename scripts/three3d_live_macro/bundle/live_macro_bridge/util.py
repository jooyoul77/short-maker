"""Small helpers shared by the bridge and host-side tools (stdlib only)."""
from __future__ import annotations

import json
import os
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

KST = timezone(timedelta(hours=9))
BRIDGE_VERSION = "0.1.0"
PROTOCOL_VERSION = 1
MACRO_ID_RE = r"^[a-z0-9_]{1,40}$"
CMD_ID_RE = r"^[A-Za-z0-9_.-]{4,64}$"


class BridgeError(Exception):
    """Structured error carried into the result JSON."""

    def __init__(self, code, message, path=None, extra=None):
        super().__init__(message)
        self.code = code
        self.message = str(message)
        self.path = path
        self.extra = extra or {}

    def to_dict(self):
        d = {"code": self.code, "message": self.message}
        if self.path:
            d["path"] = self.path
        if self.extra:
            d.update(self.extra)
        return d


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def now_kst_iso():
    return datetime.now(KST).isoformat(timespec="seconds")


def stamp_compact():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def new_id():
    return uuid.uuid4().hex


def jsonable(obj):
    """Convert common Blender/mathutils values to plain JSON types."""
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, Path):
        return str(obj)
    for attr in ("to_list", "to_tuple"):
        fn = getattr(obj, attr, None)
        if callable(fn):
            try:
                return jsonable(fn())
            except Exception:
                pass
    try:
        return [jsonable(v) for v in obj]
    except Exception:
        return str(obj)


def _sleep_backoff(attempt):
    time.sleep(min(0.05 * (attempt + 1), 0.25))


def os_replace_retry(src, dst, retries=12, delay=0.05):
    """os.replace with retries for Windows file locks (WinError 32 / PermissionError)."""
    src, dst = str(src), str(dst)
    last = None
    for i in range(retries):
        try:
            os.replace(src, dst)
            return True
        except (PermissionError, OSError) as e:
            last = e
            time.sleep(delay)
    raise last


def atomic_write_text(path, text, retries=12, delay=0.05):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        try:
            os.fsync(f.fileno())
        except Exception:
            pass
    os_replace_retry(tmp, path, retries=retries, delay=delay)


def atomic_write_json(path, data, retries=12, delay=0.05):
    atomic_write_text(path, json.dumps(jsonable(data), ensure_ascii=False, indent=2), retries, delay)


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def pid_alive(pid) -> bool:
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            k32 = ctypes.windll.kernel32
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not h:
                return False
            try:
                code = wintypes.DWORD()
                ok = k32.GetExitCodeProcess(h, ctypes.byref(code))
                return bool(ok) and code.value == STILL_ACTIVE
            finally:
                k32.CloseHandle(h)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except Exception:
        return False


def append_jsonl(path, entry):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(jsonable(entry), ensure_ascii=False)
    for i in range(8):
        try:
            with open(path, "a", encoding="utf-8", newline="\n") as f:
                f.write(line + "\n")
            return
        except (PermissionError, OSError):
            time.sleep(0.05)


def log(msg):
    """ASCII-safe console log line."""
    try:
        text = "[LM %s] %s" % (datetime.now().strftime("%H:%M:%S"), msg)
        print(text, flush=True)
    except Exception:
        pass


def log_exception(exc, where="bridge"):
    try:
        log("EXCEPTION in %s: %s: %s" % (where, type(exc).__name__, str(exc)[:400]))
        traceback.print_exc()
    except Exception:
        pass


def tail_text(s, n=4000):
    s = s or ""
    return s[-n:]
