"""터미널 실행 공용 헬퍼: Test/gui_agent_v1/terminal_tool 연결(CREATE_NO_WINDOW·오류 분류·process_events 1줄, 0토큰).
approved_publish 쓰기·owner TTY(approve --id) 잠금은 terminal_tool 차단 목록이 그대로 막는다(우회 없음).
terminal_tool 을 못 불러오면 None 을 돌려 호출부가 기존 경로로 폴백한다."""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_TOOL = ROOT / "Test" / "gui_agent_v1" / "terminal_tool.py"
_mod = None


def venv_python() -> str:
    """studio\\.venv 파이썬이 있으면 우선(numpy 등 누락 재발 방지), 없으면 현재 인터프리터."""
    for cand in (ROOT / "studio" / ".venv" / "Scripts" / "python.exe",
                 ROOT / "studio" / ".venv" / "bin" / "python"):
        if cand.exists():
            return str(cand)
    return sys.executable


def load_tool():
    global _mod
    if _mod is None and _TOOL.is_file():
        try:
            spec = importlib.util.spec_from_file_location("_terminal_tool", _TOOL)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _mod = m
        except Exception:
            return None
    return _mod


def run_and_judge(cmd, cwd=None, timeout_s: float = 60, env=None):
    """run_cmd + classify_result + 로그 1줄. 도구 없으면 None."""
    t = load_tool()
    if t is None:
        return None
    res = t.run_cmd(cmd, cwd, timeout_s, env)
    cls = t.classify_result(res)
    t.log_event(res, cls)
    return {**res, **cls}
