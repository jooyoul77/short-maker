"""W3: worker 와 Test.parallel_orch(locks/runtime_config/routing/free_chain) 사이의 안전 어댑터.

원칙: import·파일·타임아웃 어떤 오류도 기존 in-process 락 동작으로 폴백한다(작업을 막지 않는다).
롤백: 환경변수 WORKER_ORCH=0 이면 이 모듈은 전부 no-op(기존 동작 100%).
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

ENABLED = os.environ.get("WORKER_ORCH", "1").strip().lower() not in ("0", "off", "false")
_TIMEOUT = float(os.environ.get("WORKER_ORCH_LOCK_TIMEOUT", "1800"))
_mu = threading.Lock()
_state: dict = {"init": False, "orch": None, "ctl": None, "locks": None, "dir": None}


def init(log_dir: Path) -> bool:
    """한 번만 시도. 실패하면 False(폴백)."""
    with _mu:
        if _state["init"] and _state["dir"] == str(log_dir):
            return _state["orch"] is not None
        _state.update(init=True, dir=str(log_dir), orch=None, ctl=None, locks=None)
        if not ENABLED:
            return False
        try:
            from Test.parallel_orch import free_chain, locks, routing, runtime_config  # noqa: F401
            ctl = runtime_config.RuntimeController(Path(log_dir) / "runtime_config.json")
            rl = locks.ResourceLocks(Path(log_dir) / "orch_locks", side_limit=lambda: _side_now(None))
            _state.update(orch=(locks, routing, free_chain, runtime_config), ctl=ctl, locks=rl)
            return True
        except Exception:
            return False


def _side_now(default):
    ctl = _state.get("ctl")
    if ctl is None:
        return default
    try:
        return ctl.effective_side_max()
    except Exception:
        return default


def side_limit(default: int) -> int:
    """매 디스패치 재읽기: 하향 즉시·상향 1슬롯씩. 설정 파일이 없거나 오류면 default."""
    if not _state["init"] or _state["ctl"] is None:
        return default
    try:
        if not _state["ctl"].path.exists():
            return default
    except OSError:
        return default
    return _side_now(default)


class OrchLock:
    """기존 락(legacy)을 그대로 쥐고, 그 위에 프로세스 간 파일 락(need)을 best-effort 로 얹는다."""

    def __init__(self, legacy, need: str):
        self._legacy, self._need = legacy, need
        self._tl = threading.local()

    def _file_acquire(self):
        rl = _state.get("locks")
        held = None
        if rl is not None:
            try:
                held = rl.acquire((self._need,), f"worker-{os.getpid()}", timeout=_TIMEOUT)
            except Exception:
                held = None  # LockTimeout·OSError → 기존 락만으로 진행
        stack = getattr(self._tl, "stack", None)
        if stack is None:
            stack = self._tl.stack = []
        stack.append(held)

    def _file_release(self):
        stack = getattr(self._tl, "stack", None)
        held = stack.pop() if stack else None
        if held:
            try:
                _state["locks"].release(held)
            except Exception:
                pass

    def acquire(self, blocking=True, timeout=-1):
        ok = self._legacy.acquire(blocking, timeout)
        if ok:
            self._file_acquire()
        return ok

    def release(self):
        self._file_release()
        self._legacy.release()

    def locked(self):
        return self._legacy.locked()

    def __enter__(self):
        if hasattr(self._legacy, "acquire"):
            self._legacy.acquire()
        else:
            self._legacy.__enter__()
        self._file_acquire()
        return self

    def __exit__(self, *exc):
        self._file_release()
        if hasattr(self._legacy, "release"):
            self._legacy.release()
        else:
            self._legacy.__exit__(*exc)
        return False


def wrap(legacy, need: str):
    """초기화·활성 상태일 때만 OrchLock, 아니면 legacy 그대로."""
    return OrchLock(legacy, need) if (ENABLED and _state["orch"] is not None) else legacy


def route(task_kind: str, failures: int = 0):
    """(executor, needs). 모듈 로드 실패 시 ('claude', ('cpu_io',))."""
    try:
        r = _state["orch"][1]
        ex = r.select_executor(task_kind, failures)
        return ex, r.needs_for(ex)
    except Exception:
        return "claude", ("cpu_io",)


def free_chain_order() -> list[str]:
    """무료 1순위 체인(키 있는 단계만, gemini→gemini_2→nim→ollama→claude). 실패 시 ['claude']."""
    try:
        return _state["orch"][2].build_chain()
    except Exception:
        return ["claude"]


FREE_ROUTE = os.environ.get("WORKER_FREE_ROUTE", "1").strip().lower() not in ("0", "off", "false")
_ROUTE_RE = __import__("re").compile(r"\A\ufeff?(?:[ \t]*\r?\n)*(?:[^\r\n]*\r?\n){0,3}?[ \t]*#[ \t]*route:[ \t]*(free|free_first)\b", __import__("re").I)


def wants_free(text: str, lane: str) -> bool:
    """`# route: free|free_first` 헤더가 있는 side 작업만 True. 롤백 WORKER_FREE_ROUTE=0."""
    return bool(FREE_ROUTE and lane == "side" and _ROUTE_RE.match(text or ""))


def run_free(text: str, callers=None) -> tuple[str, str] | None:
    """무료 단계(claude 제외)만 시도 → (단계, 응답). 전부 실패·초기화 오류면 None (호출측이 claude 로 폴백)."""
    try:
        from Test.parallel_orch import free_chain
        cs = dict(callers) if callers is not None else free_chain.make_callers(timeout=90)
        cs.pop("claude", None)
        fc = free_chain.FreeChain(cs, env=None if callers is None else {}, ollama_up="ollama" in cs)
        fc.chain = [s for s in fc.chain if s != "claude"]
        return fc.run(text)
    except Exception:
        return None
