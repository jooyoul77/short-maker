"""#335 미니비서 1호기 — 로직(헤드리스). tkinter 를 import 하지 않는다.
gemini_text.generate / fallback_coder.run 은 호출만 한다(수정 금지). 실행기는 주입 가능."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE_STATE = ROOT / "queue" / "state.json"
ENGINE_AUTO, ENGINE_LOCAL = "auto", "local"
ENGINE_LABELS = {ENGINE_AUTO: "자동 5단 무료 체인", ENGINE_LOCAL: "로컬 Ollama 전용(0원)"}
ENGINE_MYCODER = "my-coder"
MYCODER_LABEL = "주열님 코딩(my-coder)"


def installed_models(*, transport=None) -> list:
    from studio import gemini_text as g
    return g.ollama_models(transport=transport)


def engine_labels(installed=None, *, transport=None) -> dict:
    """my-coder 가 설치돼 있으면 맨 앞에. 조회 실패·없음이면 기존 2개(예외 없음)."""
    try:
        names = installed if installed is not None else installed_models(transport=transport)
    except Exception:
        names = []
    out = {}
    if any(str(n).split(":")[0] == ENGINE_MYCODER for n in names or []):
        out[ENGINE_MYCODER] = MYCODER_LABEL
    out.update(ENGINE_LABELS)
    return out


def engine_values(installed=None, *, transport=None) -> list:
    return list(engine_labels(installed, transport=transport).values())
ICONS = {"pending": "🕒", "running": "⏳", "done": "✅", "failed": "❌"}
HISTORY_MAX = 200
TASK_PREFIXES = ("/작업", "/task", "/코드")
SYSTEM_PROMPT = "너는 한국어로 짧고 정확하게 답하는 로컬 비서다.\n"


def app_dir() -> Path:
    base = os.environ.get("MINI_ASSISTANT_HOME") or os.path.join(
        os.environ.get("LOCALAPPDATA") or str(Path.home()), "mini_assistant")
    return Path(base)


# ---------------------------------------------------------------- 엔진
def local_generate(prompt: str, config: dict | None = None, transport=None) -> dict:
    """로컬 Ollama 만 부른다(gemini_text 의 모델 목록·_openai_chat 재사용)."""
    from studio import gemini_text as g
    transport = transport or g.default_transport
    err = ""
    models = list(g.OLLAMA_MODELS)
    try:
        mc = next((n for n in installed_models(transport=transport) if str(n).split(":")[0] == ENGINE_MYCODER), None)
    except Exception:
        mc = None
    if mc:
        models = [mc] + models
    for model in models:
        text, e = g._openai_chat(g.OLLAMA_API, None, prompt, model, config, transport)
        if text:
            return {"text": text, "error": "", "model": model, "provider": "ollama", "calls": 1, "fallbacks": []}
        err = e or "응답이 비어 있음"
    return {"text": None, "error": f"로컬 Ollama 실패: {err}", "model": "", "provider": "ollama", "calls": 0, "fallbacks": []}


def get_generate(engine: str, auto_generate=None, local=None):
    """엔진 선택 → generate(prompt, config=None) 함수."""
    if engine == ENGINE_LOCAL:
        return local or local_generate
    if auto_generate is None:
        from studio import gemini_text
        auto_generate = gemini_text.generate
    return auto_generate


def coder_generate(engine: str, auto_generate=None, local=None):
    gen = get_generate(engine, auto_generate, local)
    return lambda prompt: gen(prompt, config={"temperature": 0.1, "maxOutputTokens": 2048})


def is_task(text: str) -> bool:
    return text.strip().startswith(TASK_PREFIXES)


def strip_task_prefix(text: str) -> str:
    t = text.strip()
    for p in TASK_PREFIXES:
        if t.startswith(p):
            return t[len(p):].strip()
    return t


# ---------------------------------------------------------------- 대화 히스토리
class History:
    def __init__(self, path: Path | None = None, maxlen: int = HISTORY_MAX):
        self.path, self.maxlen, self.items = path, maxlen, []

    def add(self, role: str, text: str) -> dict:
        m = {"role": role, "text": text, "at": time.strftime("%H:%M:%S")}
        self.items.append(m)
        if len(self.items) > self.maxlen:
            del self.items[: len(self.items) - self.maxlen]
        return m

    def prompt(self, user_text: str, turns: int = 8) -> str:
        ctx = "".join(f"{'사용자' if m['role'] == 'user' else '비서'}: {m['text']}\n"
                      for m in self.items[-turns * 2 - 1:-1])
        return f"{SYSTEM_PROMPT}{ctx}사용자: {user_text}\n비서:"

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.items, ensure_ascii=False), encoding="utf-8")

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.items = [m for m in data if isinstance(m, dict) and "text" in m][-self.maxlen:]
        except (OSError, ValueError, AttributeError, TypeError):
            self.items = []


# ---------------------------------------------------------------- 작업 리스트
class TaskList:
    def __init__(self, path: Path | None = None):
        self.path, self.tasks, self._n, self._lock = path, [], 0, threading.RLock()

    def add(self, title: str) -> dict:
        with self._lock:
            self._n += 1
            t = {"id": self._n, "title": title, "state": "pending", "checked": False,
                 "note": "", "created": time.strftime("%H:%M:%S")}
            self.tasks.append(t)
            return t

    def get(self, tid: int) -> dict | None:
        return next((t for t in self.tasks if t["id"] == tid), None)

    def set_state(self, tid: int, state: str, note: str = ""):
        with self._lock:
            t = self.get(tid)
            if t is None or state not in ICONS:
                return None
            t["state"] = state
            if note:
                t["note"] = note
            return t

    def toggle_check(self, tid: int, value: bool | None = None):
        with self._lock:
            t = self.get(tid)
            if t:
                t["checked"] = (not t["checked"]) if value is None else bool(value)
            return t

    def label(self, t: dict) -> str:
        return f"{'☑' if t['checked'] else '☐'} {ICONS[t['state']]} #{t['id']} {t['title'][:40]}"

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"n": self._n, "tasks": self.tasks}, ensure_ascii=False), encoding="utf-8")

    def load(self):
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.tasks, self._n = list(d["tasks"]), int(d["n"])
            for t in self.tasks:                      # 재시작 때 끊긴 진행 작업은 실패로 본다
                if t["state"] in ("running", "pending"):
                    t["state"], t["note"] = "failed", "앱 종료로 중단됨"
        except (OSError, ValueError, KeyError, TypeError):
            self.tasks, self._n = [], 0


# ---------------------------------------------------------------- queue/state.json (읽기 전용)
def read_queue_state(path: Path | None = None, recent: int = 5) -> dict:
    path = path or QUEUE_STATE
    out = {"ok": False, "counts": {}, "active": [], "recent": [], "error": ""}
    try:
        raw = path.read_text(encoding="utf-8")
        items = (json.loads(raw).get("items") or {}) if raw.strip() else {}
        if not isinstance(items, dict):
            raise ValueError("items 형식 오류")
    except FileNotFoundError:
        out["error"] = "state.json 없음"
        return out
    except (OSError, ValueError, AttributeError) as e:
        out["error"] = f"state.json 읽기 실패: {e}"
        return out
    rows = [i for i in items.values() if isinstance(i, dict)]
    for i in rows:
        s = str(i.get("state"))
        out["counts"][s] = out["counts"].get(s, 0) + 1
    key = lambda i: str(i.get("updated_at") or "")
    out["active"] = [i.get("name", "?") for i in rows if i.get("state") in ("processing", "pending", "queued")]
    out["recent"] = [(i.get("name", "?"), i.get("state")) for i in sorted(rows, key=key, reverse=True)[:recent]]
    out["ok"] = True
    return out


# ---------------------------------------------------------------- 어시스턴트(스레드 실행)
class Assistant:
    """submit() 은 메인 스레드에서 호출. 작업 스레드는 events 큐(thread-safe)로만 UI 에 알린다."""

    def __init__(self, history: History, tasks: TaskList, events, engine: str = ENGINE_AUTO,
                 auto_generate=None, local_gen=None, coder_run=None, spawn=None):
        self.history, self.tasks, self.events, self.engine = history, tasks, events, engine
        self.auto_generate, self.local_gen, self.coder_run = auto_generate, local_gen, coder_run
        self.spawn = spawn or self._thread

    @staticmethod
    def _thread(fn):
        t = threading.Thread(target=fn, daemon=True)
        t.start()
        return t

    def _emit(self, kind: str, **kw):
        self.events.put({"kind": kind, **kw})

    def submit(self, text: str):
        text = text.strip()
        if not text:
            return None
        self.history.add("user", text)
        if is_task(text):
            body = strip_task_prefix(text) or text
            t = self.tasks.add(body)
            return self.spawn(lambda: self._run_task(t["id"], body))
        return self.spawn(lambda: self._run_chat(text))

    def _run_chat(self, text: str):
        try:
            r = get_generate(self.engine, self.auto_generate, self.local_gen)(self.history.prompt(text)) or {}
            ans = r.get("text") or f"(응답 실패: {r.get('error') or '알 수 없음'})"
            self.history.add("assistant", ans.strip())
            self._emit("chat", text=ans.strip(), provider=r.get("provider"))
        except Exception as e:  # noqa: BLE001
            self.history.add("assistant", f"(오류: {e})")
            self._emit("chat", text=f"(오류: {e})", provider=None)

    def _run_task(self, tid: int, body: str):
        self.tasks.set_state(tid, "running")
        self._emit("task", id=tid)
        try:
            run = self.coder_run
            if run is None:
                from studio import fallback_coder
                run = fallback_coder.run
            r = run(body, generate=coder_generate(self.engine, self.auto_generate, self.local_gen),
                    log=lambda m: self._emit("log", id=tid, text=m)) or {}
            if r.get("ok"):
                note = f"{r.get('label', '')} {r.get('turns', 0)}턴 {r.get('diff', '')}".strip()
                self.tasks.set_state(tid, "done", note)
                msg = f"✅ 작업 #{tid} 완료 {note}"
            else:
                err = r.get("error") or "알 수 없는 실패"
                self.tasks.set_state(tid, "failed", err)
                msg = f"❌ 작업 #{tid} 실패: {err}"
        except Exception as e:  # noqa: BLE001
            self.tasks.set_state(tid, "failed", str(e))
            msg = f"❌ 작업 #{tid} 오류: {e}"
        self.history.add("assistant", msg)
        self._emit("chat", text=msg, provider=None)
        self._emit("task", id=tid)
