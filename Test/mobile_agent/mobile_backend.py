"""안드로이드 폰 백엔드(adb). 눈=uiautomator dump(XML) / screencap, 손=input tap·swipe·text·keyevent.
gui_agent_v1 의 safety_check·FORBIDDEN 재사용. 루팅 불필요. 폰 미연결이면 연결 확인에서 즉시 중단.
이벤트는 logs/process_events.jsonl (domain=gui_infra)."""
from __future__ import annotations
import json, re, shutil, subprocess, sys, time
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gui_agent_v1"))
from action_backend import safety_check, SafetyStop, FORBIDDEN  # noqa: E402

EVENTS = HERE / "logs" / "process_events.jsonl"
# 모바일 추가 정지어: 로그인 풀림·2단계 인증·캡차
STOP_SCREEN = ("captcha", "캡차", "보안문자", "2단계", "인증번호", "인증 코드", "verification code", "로그인이 필요", "로그인해 주세요", "로그인 하세요", "sign in")
NEVER_CLICK = ("결제", "구매", "주문", "발행", "게시", "공개", "등록", "탈퇴", "삭제", "payment", "buy", "order", "publish", "post")
OPS = ("launch", "dump", "tap_text", "tap_xy", "swipe", "type", "key", "sleep", "expect_text", "screencap", "back")
KEYS = {"back": 4, "home": 3, "enter": 66, "app_switch": 187}


class NeedsLogin(RuntimeError): ...


def log_event(**kw):
    EVENTS.parent.mkdir(exist_ok=True)
    kw = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "domain": "gui_infra", "agent": "mobile", **kw}
    with EVENTS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(kw, ensure_ascii=False) + "\n")


def parse_nodes(xml: str) -> list[dict]:
    """uiautomator XML → [{text,desc,id,clickable,bounds,cx,cy}]"""
    out = []
    for n in ET.fromstring(xml).iter("node"):
        m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", n.get("bounds", ""))
        if not m:
            continue
        l, t, r, b = map(int, m.groups())
        out.append({"text": n.get("text", ""), "desc": n.get("content-desc", ""), "id": n.get("resource-id", ""),
                    "clickable": n.get("clickable") == "true", "bounds": (l, t, r, b), "cx": (l + r) // 2, "cy": (t + b) // 2})
    return out


def find_node(nodes, text: str, exact=False):
    for n in nodes:
        for f in (n["text"], n["desc"]):
            if f and (f == text if exact else text in f):
                return n
    return None


def check_screen(nodes):
    blob = " ".join(n["text"] + " " + n["desc"] for n in nodes).lower()
    for w in STOP_SCREEN:
        if w.lower() in blob:
            raise NeedsLogin(f"stop screen: {w!r}")


def guard_tap(label: str, guards: dict | None = None):
    words = tuple(NEVER_CLICK) + tuple((guards or {}).get("never_click", []))
    low = label.lower()
    for w in words:
        if w.lower() in low:
            raise SafetyStop(f"never_click {w!r} in {label!r}")


class MobileBackend:
    def __init__(self, serial: str | None = None, adb: str = "adb", dry_run: bool = False):
        self.serial, self.adb, self.dry = serial, adb, dry_run
        self.guards: dict = {}

    def _run(self, *args, timeout=30) -> str:
        cmd = [self.adb] + (["-s", self.serial] if self.serial else []) + list(args)
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=timeout, check=True).stdout

    @staticmethod
    def adb_installed(adb="adb") -> bool:
        return shutil.which(adb) is not None

    def devices(self) -> list[str]:
        lines = self._run("devices").splitlines()[1:]
        return [l.split()[0] for l in lines if l.strip().endswith("device")]

    def ensure_device(self):
        if not self.adb_installed(self.adb):
            raise RuntimeError("adb 미설치: winget install Google.PlatformTools")
        d = self.devices()
        if not d:
            raise RuntimeError("연결된 폰 없음(USB 디버깅 허용 확인)")
        self.serial = self.serial or d[0]

    def dump(self) -> list[dict]:
        self._run("shell", "uiautomator", "dump", "/sdcard/ui.xml")
        nodes = parse_nodes(self._run("exec-out", "cat", "/sdcard/ui.xml"))
        check_screen(nodes)
        return nodes

    def execute(self, act: dict, nodes=None) -> dict:
        op = act.get("op")
        if op not in OPS:
            raise ValueError(f"unknown op {op}")
        safety_check({k: v for k, v in act.items() if k != "op"})
        if op == "tap_text":
            guard_tap(act["text"], self.guards)
            if nodes is None:
                if self.dry:
                    return {"ok": True, "dry": f"tap_text {act['text']}"}
                nodes = self.dump()
            n = find_node(nodes, act["text"])
            if not n:
                raise RuntimeError(f"not found: {act['text']}")
            guard_tap(n["text"] + n["desc"], self.guards)
            return self._do(["shell", "input", "tap", str(n["cx"]), str(n["cy"])], op)
        if op == "tap_xy":
            return self._do(["shell", "input", "tap", str(act["x"]), str(act["y"])], op)
        if op == "swipe":
            return self._do(["shell", "input", "swipe", *[str(act[k]) for k in ("x1", "y1", "x2", "y2")], str(act.get("ms", 300))], op)
        if op == "type":
            return self._do(["shell", "input", "text", act["text"].replace(" ", "%s")], op)
        if op in ("key", "back"):
            return self._do(["shell", "input", "keyevent", str(KEYS.get(act.get("key", "back"), act.get("key", 4)))], op)
        if op == "launch":
            return self._do(["shell", "monkey", "-p", act["package"], "-c", "android.intent.category.LAUNCHER", "1"], op)
        if op == "sleep":
            time.sleep(float(act["sec"]))
            return {"ok": True}
        if op == "screencap":
            return self._do(["shell", "screencap", "-p", act.get("path", "/sdcard/s.png")], op)
        if op == "expect_text":
            if self.dry and nodes is None:
                return {"ok": True, "dry": "expect_text"}
            if not find_node(nodes or self.dump(), act["text"]):
                raise RuntimeError(f"expect_text fail: {act['text']}")
            return {"ok": True}
        if op == "dump":
            if self.dry:
                return {"ok": True, "dry": "dump"}
            return {"ok": True, "n": len(self.dump())}

    def _do(self, args, op):
        if self.dry:
            return {"ok": True, "dry": " ".join(args)}
        self._run(*args)
        return {"ok": True}


def run_skill(path: Path, params: dict, be: MobileBackend) -> str:
    sk = json.loads(path.read_text(encoding="utf-8"))
    be.guards = sk.get("guards", {})
    p = {**{k: v for k, v in sk.get("params", {}).items() if v != "REQUIRED"}, **params}
    miss = [k for k in be.guards.get("required", []) if k not in p]
    if miss:
        raise ValueError(f"missing params {miss}")
    sub = lambda s: re.sub(r"\$\{(\w+)\}", lambda m: str(p[m.group(1)]), s) if isinstance(s, str) else s
    for i, st in enumerate(sk["steps"]):
        try:
            be.execute({k: sub(v) for k, v in st.items()})
        except NeedsLogin as e:
            log_event(skill=sk["name"], step=i, status="needs_login", err=str(e)); return "needs_login"
        except SafetyStop as e:
            log_event(skill=sk["name"], step=i, status="safety_stop", err=str(e)); return "safety_stop"
        except Exception as e:
            log_event(skill=sk["name"], step=i, status="fail", err=str(e)); return "fail"
    log_event(skill=sk["name"], status="ok", dry=be.dry)
    return "ok"


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "run"])
    ap.add_argument("skill", nargs="?")
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--dry", action="store_true", help="드라이런(폰 불필요)")
    a = ap.parse_args()
    be = MobileBackend(dry_run=a.dry)
    if a.cmd == "check":
        print("adb:", be.adb_installed()); print("devices:", be.devices() if be.adb_installed() else "-"); sys.exit(0)
    if not a.dry:
        be.ensure_device()
    print(run_skill(HERE / "skills" / f"{a.skill}.json", dict(s.split("=", 1) for s in a.set), be))
