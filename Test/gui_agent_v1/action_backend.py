"""3층 손: ActionBackend 인터페이스 + 기본 구현(LiteSendInputBackend = deskdive/lite_agent).
Cua / UFO² 는 ActionBackend 를 상속해 BACKENDS 에 등록하면 교체된다(planner·skill_runner 무수정)."""
from __future__ import annotations
import ctypes, json, os, subprocess, sys, time
from abc import ABC, abstractmethod
from pathlib import Path

def assets_root() -> Path:
    return Path(os.environ["DIVE_ASSETS_ROOT"]) if "DIVE_ASSETS_ROOT" in os.environ else Path(__file__).resolve().parents[1]


sys.path.insert(0, str(assets_root() / "deskdive" / "lite_agent"))

import dive_ext as dx

# 최소 안전선: 이 단어가 입력 텍스트·URL·창 제목에 있으면 거부(결제·계정삭제·공개 발행·캡차 우회)
FORBIDDEN = ("결제", "구매하기", "주문하기", "payment", "checkout", "계정 삭제", "회원탈퇴", "탈퇴",
             "delete account", "발행", "publish", "공개로 게시", "captcha", "캡차")
OPS = ("open_url", "focus", "wait_title", "require_focus", "hotkey", "press", "paste", "type",
       "click", "scroll", "sleep", "expect_title", "backup_existing", "wait_file",
       "bg_launch", "bg_read", "bg_click", "bg_type", "bg_expect",
       "write_flag", "wait_pid_exit", "run_bat", "expect_new_pid", "tally")  # 시스템 op(화이트리스트 전용) / bg_* = 백그라운드 UIA(bg_backend.py)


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


class LiteSendInputBackend(ActionBackend):  # SysOps 는 아래에서 믹스인
    name = "lite"

    def __init__(self):
        import agent  # lite_agent.agent
        self.a = agent
        self.t0 = time.time()
        self.a.VK.update(dx.VK_EXTRA)
        self.baseline = None

    def reset(self):
        self.t0 = time.time()
        self.baseline = None

    def execute(self, act: dict) -> dict:
        op = act.get("op")
        if op not in OPS:
            raise StepFailed(f"unknown op {op!r}")
        safety_check({k: v for k, v in act.items() if k not in ("note",)})
        if op.startswith("bg_"):
            raise StepFailed(f"{op} needs GUI_AGENT_BACKEND=bg (lite has no background ops)")
        self.a.failsafe()
        
        is_physical = op in ("hotkey", "press", "paste", "type", "click", "scroll", "open_url")
        if is_physical and os.environ.get("GUI_AGENT_IDLE_GUARD", "1") != "0":
            try:
                dx.ensure_user_idle(dx.win_last_input_ms, dx.win_now_ms, time.sleep, getattr(self, "baseline", None), min_idle_s=3.0, timeout_s=60.0)
            except dx.UserBusy as e:
                raise StepFailed(f"user busy: {e}")
                
        res = getattr(self, "_" + op)(act) or {}
        
        if is_physical:
            self.baseline = dx.win_last_input_ms()
            
        return res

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

    def _scroll(self, s):
        u = ctypes.windll.user32
        u.SetCursorPos(int(s["x"]), int(s["y"])); time.sleep(0.1)
        delta = dx.wheel_delta(int(s["clicks"]))
        u.mouse_event(0x0800, 0, 0, delta, 0)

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


ROOT = Path(__file__).resolve().parents[2]
WORKER_DIR = ROOT / "output" / "worker"
BAT_WHITELIST = {"start_hidden.bat"}  # 강제 종료 계열 bat 은 호출 불가


def _pid_alive(pid) -> bool:
    import subprocess
    r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True)
    return str(int(pid)) in r.stdout


def _status_pid(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))["worker"]["pid"]
    except Exception:
        return None


class SysOps:
    """워커 재기동·집계용 시스템 op. 경로·bat 는 화이트리스트(강제 종료 금지)."""
    mem: dict

    def _m(self):
        if not hasattr(self, "mem"): self.mem = {}
        return self.mem

    def _write_flag(self, s):
        p = (ROOT / s["path"]).resolve()
        if p.parent != WORKER_DIR.resolve() or p.name != "restart.flag":
            raise StepFailed(f"write_flag only output/worker/restart.flag: {p}")
        old = _status_pid(WORKER_DIR / "status.json")
        self._m()["old_pid"] = old
        p.write_text(s.get("text", "restart"), encoding="utf-8")
        return {"old_pid": old}

    def _wait_pid_exit(self, s):
        """현재 task 를 끊지 않고 기존 워커가 스스로 유휴 종료할 때까지 대기."""
        old = self._m().get("old_pid")
        end = time.time() + s.get("timeout", 1800)
        while old and time.time() < end:
            if not _pid_alive(old): return {"exited": old}
            time.sleep(s.get("poll", 10))
        if old: raise StepFailed(f"old worker {old} still alive (timeout)")
        return {"exited": None}

    def _run_bat(self, s):
        import subprocess
        name = Path(s["bat"]).name
        if name not in BAT_WHITELIST or Path(s["bat"]).parent not in (Path("."), Path("")):
            raise StepFailed(f"bat not allowed: {s['bat']!r}")
        env = {**os.environ, **{k: str(v) for k, v in s.get("env", {}).items()}}
        subprocess.Popen(["cmd", "/c", str(ROOT / name), *s.get("args", [])], cwd=str(ROOT), env=env,
                         creationflags=0x00000008 | 0x00000200 | 0x08000000,  # DETACHED|NEW_GROUP|NO_WINDOW
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"started": name, "env": s.get("env", {})}

    def _expect_new_pid(self, s):
        old = self._m().get("old_pid")
        end = time.time() + s.get("timeout", 120)
        while time.time() < end:
            time.sleep(3)
            new = _status_pid(WORKER_DIR / "status.json")
            if new and new != old and _pid_alive(new): return {"old_pid": old, "new_pid": new}
        raise StepFailed(f"no new live worker pid (old={old})")

    def _tally(self, s):
        """직전 bg_read 텍스트 대신 s['text'] 에서 건수·금액 추출 → 결과로 반환(step_ok 이벤트에 기록)."""
        import re
        t = str(s.get("text") or self._m().get("last_read", ""))
        n = re.findall(s.get("count_re", r"(\d+)\s*건"), t)
        a = re.findall(s.get("amount_re", r"([\d,]+)\s*(?:원|P|포인트)"), t)
        return {"count": sum(int(x) for x in n), "amount": sum(int(x.replace(",", "") or 0) for x in a)}


for _n in dir(SysOps):
    if _n.startswith("_") and not _n.startswith("__"):
        setattr(LiteSendInputBackend, _n, getattr(SysOps, _n))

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
