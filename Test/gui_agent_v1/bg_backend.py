"""백그라운드 손·눈: 눈 = UFO² UIA(uia_cli.py, 0.06초·VRAM 0), 손 = Cua Driver 0.86(UIA invoke, 포커스·마우스 비간섭).
Cua 데몬/UFO venv 가 없으면 LiteSendInputBackend(+UIA 좌표 SendInput 클릭)로 폴백. 안전선은 action_backend.safety_check 공유."""
from __future__ import annotations
import ctypes, json, subprocess, tempfile, time, os
from pathlib import Path
import action_backend as ab
from dive_ext import fallback_allowed, title_matches

GUI = ab.assets_root() / "gui_engines"
CUA_EXE = next((GUI / "cua" / "bin").glob("*/cua-driver.exe"), None)
UFO_PY = GUI / "ufo2" / "venv" / "Scripts" / "python.exe"
UIA_CLI = Path(__file__).resolve().parent / "uia_cli.py"
# 캡차·로그인 풀림·2단계 인증이 화면에 보이면 즉시 중단
STOP_UI = ("captcha", "캡차", "로그인", "sign in", "log in", "2단계", "2-step", "verification", "보안 문자", "인증 코드")
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SESSION_TOOLS = ("get_window_state", "click", "type_text", "list_windows", "set_value")
BG_OPS = ("bg_launch", "bg_read", "bg_click", "bg_type", "bg_expect")


class BgUnavailable(RuntimeError): ...


def uia_snapshot(title: str, timeout=20) -> dict:
    if not UFO_PY.exists():
        raise BgUnavailable("ufo2 venv missing")
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "u.json"
        r = subprocess.run([str(UFO_PY), str(UIA_CLI), title, str(out)], capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace", creationflags=NOWIN)
        if r.returncode != 0 or not out.exists():
            raise BgUnavailable(f"uia failed rc={r.returncode}: {r.stderr[-200:]}")
        return json.loads(out.read_text(encoding="utf-8"))


def find_el(snap: dict, name=None, id=None, type=None):
    for e in snap["elements"]:
        if id and e["id"] != id: continue
        if name and name.lower() not in e["name"].lower(): continue
        if type and e["type"] != type: continue
        if id or name:
            return e
    return None


def check_stop_ui(snap: dict):
    for e in snap["elements"][:400]:
        low = (e["name"] or "").lower()
        if low and any(w in low for w in STOP_UI) and e["type"] in ("TextControl", "WindowControl", "ButtonControl", "EditControl"):
            raise ab.SafetyStop(f"blocked UI detected: {e['name']!r}")


class CuaClient:
    def call(self, tool: str, args: dict | None = None, timeout=30) -> dict:
        if CUA_EXE is None or not Path(CUA_EXE).exists():
            raise BgUnavailable("cua-driver.exe missing")
        args = dict(args or {})
        if tool in SESSION_TOOLS:
            args.setdefault("session", "gui_agent_bg")  # 토큰은 세션 귀속 → 같은 라벨 공유
        r = subprocess.run([str(CUA_EXE), "call", tool, json.dumps(args)], capture_output=True, text=True,
                           timeout=timeout, encoding="utf-8", errors="replace", creationflags=NOWIN)
        if r.returncode != 0:
            raise BgUnavailable(f"cua {tool} rc={r.returncode}: {(r.stdout + r.stderr)[-200:]}")
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            return {"raw": r.stdout}

    def ensure_daemon(self):
        r = subprocess.run([str(CUA_EXE), "status"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=NOWIN) if CUA_EXE else None
        if r is None or "not running" in (r.stdout + r.stderr).lower():
            if CUA_EXE is None:
                raise BgUnavailable("cua-driver.exe missing")
            log = open(Path(CUA_EXE).parents[2] / "serve.log", "ab")
            subprocess.Popen([str(CUA_EXE), "serve"], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                             creationflags=0x00000008 | 0x00000200 | NOWIN)  # DETACHED|NEW_PROCESS_GROUP
            time.sleep(2.5)


class BgBackend(ab.ActionBackend):
    """bg_* op 는 Cua 백그라운드로, 그 외 op 는 lite 로 위임. Cua 실패 시 bg_click 은 UIA 좌표 SendInput 폴백."""
    name = "bg"

    def __init__(self):
        self.cua = CuaClient()
        self.cua.ensure_daemon()
        self.lite = None
        self.pid = self.wid = None
        self.fallbacks = 0

    def _lite(self):
        if self.lite is None:
            self.lite = ab.LiteSendInputBackend()
        return self.lite

    def execute(self, act: dict) -> dict:
        op = act.get("op")
        if op not in BG_OPS:
            return self._lite().execute(act)
        ab.safety_check({k: v for k, v in act.items() if k != "note"})
        res = getattr(self, "_" + op)(act) or {}
        if op in ("bg_read", "bg_expect"):  # tally op 용: 직전 읽기 결과 보관
            self._lite()._m()["last_read"] = json.dumps(res, ensure_ascii=False)
        return res

    def _win(self, s) -> dict:
        wins = self.cua.call("list_windows", {})
        wins = wins.get("windows", wins) if isinstance(wins, dict) else wins
        cands = [w for w in wins if title_matches(w.get("title") or "", s["title"])]
        # 제목이 정확히 같은 창을 먼저 고른다('피클' 앱 창 vs '피클↔클로 (1849)' 텔레그램 창 오인 방지)
        exact = [w for w in cands if (w.get("title") or "").strip().lower() == str(s["title"]).strip().lower()]
        for w in (exact or cands)[:1]:
            self.pid, self.wid = w["pid"], w["window_id"]
            return w
        raise ab.StepFailed(f"window not found: {s['title']!r}")

    def _tree(self, s) -> str:
        self._win(s)
        st = self.cua.call("get_window_state", {"pid": self.pid, "window_id": self.wid, "include_screenshot": False, "max_elements": 2000})
        return st

    def _token(self, st: dict, s) -> str | None:
        import re
        tok = None
        for line in st.get("tree_markdown", "").splitlines():
            m = re.search(r"\[(\d+)\] (\w+)(?: \"([^\"]*)\")?(?: \[(.*)\])?", line)
            if not m: continue
            idx, role, nm, meta = m.groups()
            if s.get("id") and f"id={s['id']}" not in (meta or ""): continue
            if s.get("name") and s.get("exact"):  # 정확 일치+역할+rect 면적>0 (말풍선 ListItem 오매칭 방지)
                if (nm or "").strip().lower() != s["name"].lower(): continue
                if s.get("role") and s["role"].lower() not in role.lower(): continue
                r = re.search(r"rect\W*(-?\d+)\D+(-?\d+)\D+(-?\d+)\D+(-?\d+)", meta or "")
                if r:
                    l, t, rr, b = map(int, r.groups())
                    if rr <= l or b <= t: continue
            elif s.get("name") and s["name"].lower() not in (nm or "").lower(): continue
            if not (s.get("id") or s.get("name")): continue
            return f"{st['snapshot_id']}:{idx}"
        return tok

    def _bg_launch(self, s):
        arg = {k: s[k] for k in ("aumid", "path", "name") if k in s}
        r = self.cua.call("launch_app", arg)
        w = (r.get("windows") or [{}])[0]
        self.pid, self.wid = r.get("pid"), w.get("window_id")
        return {"pid": self.pid, "title": w.get("title")}

    def _bg_read(self, s):
        """UFO² UIA 눈으로 읽기. name/id 지정 시 그 요소 이름, 아니면 상위 요소 이름 목록."""
        snap = uia_snapshot(s["title"])
        if not snap["found"]:
            raise ab.StepFailed(f"window not found: {s['title']!r}")
        check_stop_ui(snap)
        if s.get("name") or s.get("id"):
            e = find_el(snap, s.get("name"), s.get("id"))
            if not e: raise ab.StepFailed(f"element not found: {s}")
            return {"name": e["name"], "walk_s": snap["walk_s"]}
        return {"names": [e["name"] for e in snap["elements"] if e["name"]][:60], "walk_s": snap["walk_s"]}

    def _bg_expect(self, s):
        if s.get("name") or s.get("id"):
            r = self._bg_read(s)
            blob = r.get("name", "")
        else:
            snap = uia_snapshot(s["title"])
            if not snap["found"]:
                raise ab.StepFailed(f"window not found: {s['title']!r}")
            check_stop_ui(snap)
            blob = " ".join([e["name"] for e in snap["elements"] if e["name"]])
            r = {"names": [e["name"] for e in snap["elements"] if e["name"]][:60], "walk_s": snap["walk_s"]}
        if not any(k.lower() in blob.lower() for k in s["any"]):
            raise ab.StepFailed(f"expected {s['any']} not in UI")
        return r

    def _bg_click(self, s):
        if s.get("physical"):
            if not fallback_allowed(s, os.environ):
                raise ab.StepFailed("physical click disabled (allow_physical=true 필요)")
            self._lite().execute({"op": "focus", "title": s["title"]})
            time.sleep(0.8)
            self._lite().execute({"op": "require_focus", "title": s["title"]})
            snap1 = uia_snapshot(s["title"]); check_stop_ui(snap1)
            e1 = find_el(snap1, s.get("name"), s.get("id"))
            if e1 is None: raise ab.StepFailed(f"element not found: {s}")
            rect1 = e1["rect"]
            time.sleep(0.3)
            snap2 = uia_snapshot(s["title"]); check_stop_ui(snap2)
            e2 = find_el(snap2, s.get("name"), s.get("id"))
            if e2 is None or e2["rect"] != rect1: raise ab.StepFailed("target moving or missing")
            ab.safety_check({"name": e2["name"]})
            l, t, r_, b = e2["rect"]
            self._lite().execute({"op": "click", "x": (l + r_) // 2, "y": (t + b) // 2})
            time.sleep(0.5)
            return {"via": "physical", "target": e2["name"]}

        snap = uia_snapshot(s["title"]); check_stop_ui(snap)
        e = find_el(snap, s.get("name"), s.get("id"))
        if e is None: raise ab.StepFailed(f"element not found: {s}")
        ab.safety_check({"name": e["name"]})  # 대상 요소 이름도 안전선 검사
        try:
            st = self._tree(s)
            tok = self._token(st, s)
            if not tok: raise BgUnavailable("no token")
            self.cua.call("click", {"pid": self.pid, "window_id": self.wid, "element_token": tok})
            return {"via": "cua", "target": e["name"]}
        except BgUnavailable:
            if not fallback_allowed(s, os.environ):
                raise ab.StepFailed("cua click failed; physical fallback disabled (allow_physical=true 로 허용)")
            self.fallbacks += 1
            l, t, r_, b = e["rect"]
            self._lite().execute({"op": "click", "x": (l + r_) // 2, "y": (t + b) // 2})
            return {"via": "lite_sendinput", "target": e["name"]}

    def _bg_type(self, s):
        ab.safety_check({"text": s["text"]})
        st = self._tree(s)
        tok = self._token(st, s)
        if not tok: raise ab.StepFailed(f"element not found: {s}")
        args = {"pid": self.pid, "window_id": self.wid, "element_token": tok, "text": s["text"]}
        if s.get("delivery_mode"):
            args["delivery_mode"] = s["delivery_mode"]
        self.cua.call("type_text", args)
        return {"via": "cua"}
