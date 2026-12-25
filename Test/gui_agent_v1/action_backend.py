"""3층 손: ActionBackend 인터페이스 + 기본 구현(LiteSendInputBackend = deskdive/lite_agent).
Cua / UFO² 는 ActionBackend 를 상속해 BACKENDS 에 등록하면 교체된다(planner·skill_runner 무수정)."""
from __future__ import annotations
import ctypes, os, subprocess, sys, time
from abc import ABC, abstractmethod
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deskdive" / "lite_agent"))

# 최소 안전선: 이 단어가 입력 텍스트·URL·창 제목에 있으면 거부(결제·계정삭제·공개 발행·캡차 우회)
FORBIDDEN = ("결제", "구매하기", "주문하기", "payment", "checkout", "계정 삭제", "회원탈퇴", "탈퇴",
             "delete account", "발행", "publish", "공개로 게시", "captcha", "캡차")
OPS = ("open_url", "focus", "wait_title", "require_focus", "hotkey", "press", "paste", "type",
       "click", "sleep", "expect_title", "backup_existing", "wait_file",
       "bg_launch", "bg_read", "bg_click", "bg_type", "bg_expect")  # bg_* = 백그라운드 UIA(bg_backend.py)


class SafetyStop(RuntimeError): ...
class StepFailed(RuntimeError): ...


def safety_check(action: dict):
    blob = " ".join(str(v) for v in action.values()).lower()
    for w in FORBIDDEN:
        if w.lower() in blob:
            raise SafetyStop(f"forbidden word {w!r} in action {action.get('op')}")


class ActionBackend(ABC):
    name = "base"

    @abstractmethod
    def execute(self, action: dict) -> dict:
        """action = {"op": ..., ...} 1개 실행. 실패 시 예외, 성공 시 결과 dict."""

    def reset(self): ...


class LiteSendInputBackend(ActionBackend):
    name = "lite"

    def __init__(self):
        import agent  # lite_agent.agent
        self.a = agent
        self.t0 = time.time()

    def reset(self):
        self.t0 = time.time()

    def execute(self, act: dict) -> dict:
        op = act.get("op")
        if op not in OPS:
            raise StepFailed(f"unknown op {op!r}")
        safety_check({k: v for k, v in act.items() if k not in ("note",)})
        if op.startswith("bg_"):
            raise StepFailed(f"{op} needs GUI_AGENT_BACKEND=bg (lite has no background ops)")
        self.a.failsafe()
        return getattr(self, "_" + op)(act) or {}

    # ── ops ──
    def _open_url(self, s):
        chrome = s.get("chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe")
        subprocess.Popen([chrome, "--new-tab", s["url"]])

    def _focus(self, s):
        if not self.a.focus_window(s["title"], s.get("timeout", 10)):
            raise StepFailed(f"cannot focus {s['title']!r}")

    def _wait_title(self, s):
        """any 중 하나 포함 + none 미포함 제목이 될 때까지. 차단 신호면 Blocked."""
        end = time.time() + s.get("timeout", 40)
        t = ""
        while time.time() < end:
            time.sleep(1); self.a.failsafe()
            t = self.a.fg_title(); self.a.check_blocked(t)
            low = t.lower()
            if any(k.lower() in low for k in s["any"]) and not any(k.lower() in low for k in s.get("none", [])):
                time.sleep(s.get("settle", 0))
                return {"title": t}
        raise StepFailed(f"title wait timeout, last={t!r}")

    def _require_focus(self, s):
        return {"title": self.a.require_focus(s["title"])}

    def _hotkey(self, s): self.a.hotkey(*s["keys"])
    def _press(self, s): self.a.press(s["key"])
    def _paste(self, s): self.a.paste_text(s["text"])
    def _type(self, s): self.a.type_text(s["text"])
    def _sleep(self, s): time.sleep(float(s["sec"]))

    def _expect_title(self, s):
        t = self.a.fg_title(); self.a.check_blocked(t)
        if not any(k.lower() in t.lower() for k in s["any"]):
            raise StepFailed(f"expected title {s['any']} got {t!r}")
        return {"title": t}

    def _click(self, s):
        """절대 화면 좌표 클릭(좌표는 반드시 perception 의 모니터 가상좌표)."""
        u = ctypes.windll.user32
        u.SetCursorPos(int(s["x"]), int(s["y"])); time.sleep(0.1)
        u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0)

    def _backup_existing(self, s):
        p = Path(s["path"])
        if p.exists():
            dst = p.with_name(p.stem + f".prev{int(time.time())}" + p.suffix)
            p.rename(dst)
            return {"moved_to": str(dst)}

    def _wait_file(self, s):
        p = Path(s["path"]); end = time.time() + s.get("timeout", 20)
        while time.time() < end:
            time.sleep(1)
            if p.exists() and p.stat().st_size >= s.get("min_size", 1000) and p.stat().st_mtime >= self.t0 - 1:
                return {"path": str(p), "size": p.stat().st_size}
            t = self.a.fg_title()
            if "바꾸" in t or "Confirm" in t:
                raise StepFailed("overwrite prompt")
        raise StepFailed(f"file not saved: {p}")


BACKENDS = {"lite": LiteSendInputBackend}


def _bg_factory():
    """1순위 bg(UFO² UIA 눈 + Cua 손). 못 쓰면 lite(OmniParser+SendInput 폴백)."""
    try:
        import bg_backend
        return bg_backend.BgBackend()
    except Exception as e:  # BgUnavailable·import 오류 → 폴백
        print(f"[gui_agent] bg backend unavailable ({e}); fallback lite", file=sys.stderr)
        return LiteSendInputBackend()


BACKENDS["bg"] = _bg_factory
BACKENDS["auto"] = _bg_factory


def make_backend(name: str | None = None) -> ActionBackend:
    return BACKENDS[name or os.environ.get("GUI_AGENT_BACKEND", "auto")]()
