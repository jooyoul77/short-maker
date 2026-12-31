import re
import time
import ctypes

class UserBusy(RuntimeError):
    """사용자가 PC를 조작 중일 때 발생하는 예외"""
    pass

VK_EXTRA = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "esc": 0x1B,
    "space": 0x20,
    "pgup": 0x21,
    "pgdn": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "delete": 0x2E,
    "ctrl": 0x11,
    "shift": 0x10,
    "alt": 0x12,
}

# 숫자 '0'~'9' 추가 (0x30 ~ 0x39)
for i in range(10):
    VK_EXTRA[str(i)] = 0x30 + i

# 문자 'a'~'z' 추가 (0x41 ~ 0x5A)
for c in range(ord('a'), ord('z') + 1):
    VK_EXTRA[chr(c)] = 0x41 + (c - ord('a'))

# f1~f12 추가 (0x70 ~ 0x7B)
for i in range(1, 13):
    VK_EXTRA[f"f{i}"] = 0x70 + (i - 1)


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint),
        ("dwTime", ctypes.c_ulong),
    ]


def win_last_input_ms() -> int:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0
    return int(lii.dwTime)


def win_now_ms() -> int:
    return int(ctypes.windll.kernel32.GetTickCount())


def user_active(last_input_ms: int, baseline_ms: int | None, now_ms: int, min_idle_ms: int) -> bool:
    if baseline_ms is None:
        return (now_ms - last_input_ms) < min_idle_ms
    
    if last_input_ms > baseline_ms:
        return (now_ms - last_input_ms) < min_idle_ms
    
    return False


def ensure_user_idle(get_last_input_ms, get_now_ms, sleep, baseline_ms: int | None = None, min_idle_s: float = 3.0, timeout_s: float = 60.0) -> float:
    min_idle_ms = int(min_idle_s * 1000)
    timeout_ms = int(timeout_s * 1000)
    start_time = get_now_ms()
    slept_total = 0.0

    while True:
        now = get_now_ms()
        if (now - start_time) >= timeout_ms:
            raise UserBusy("user busy timeout")
        
        last = get_last_input_ms()
        if not user_active(last, baseline_ms, now, min_idle_ms):
            return slept_total
        
        sleep(0.5)
        slept_total += 0.5


def fallback_allowed(action: dict, env: dict) -> bool:
    if action.get("allow_physical") is True:
        return True
    if env.get("GUI_AGENT_BG_PHYSICAL_FALLBACK") == "1":
        return True
    return False


def wheel_delta(clicks: int) -> int:
    if isinstance(clicks, bool) or not isinstance(clicks, (int, float)):
        raise TypeError("clicks must be an integer")
    if not isinstance(clicks, int):
        raise TypeError("clicks must be an integer")
    if clicks == 0:
        raise ValueError("clicks cannot be zero")
    return clicks * 120


def chrome_open_steps(url: str, new_window: bool = False) -> list[dict]:
    if not url:
        raise ValueError("url cannot be empty")
    key = "n" if new_window else "t"
    return [
        {"op": "hotkey", "keys": ["ctrl", key]},
        {"op": "sleep", "sec": 1},
        {"op": "type", "text": url},
        {"op": "press", "key": "enter"}
    ]


def extension_reload_steps(ext_id: str) -> list[dict]:
    if not re.fullmatch(r"[a-p]{32}", ext_id):
        raise ValueError("invalid extension id format")
    return chrome_open_steps(f"chrome-extension://{ext_id}/popup.html?run=reload")


def title_matches(title: str, query: str) -> bool:
    if not query:
        return False
    alternatives = query.split("|")
    title_lower = title.lower()
    has_valid_alt = False
    for alt in alternatives:
        alt_stripped = alt.strip()
        if not alt_stripped:
            continue
        has_valid_alt = True
        if alt_stripped.lower() in title_lower:
            return True
    if not has_valid_alt:
        return False
    return False


def click_point(rect):
    l, t, r, b = rect
    if (r - l) <= 2:
        return ((l + r) // 2 + 4, (t + b) // 2 + 4)
    return ((l + r) // 2, (t + b) // 2)
