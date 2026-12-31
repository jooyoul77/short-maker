import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import tg_pickle_direct as pd  # noqa: E402


def _no_spawn(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("창 입력 프로세스를 띄우면 안 된다")))


def test_text_without_pickle_is_not_typed(monkeypatch):
    monkeypatch.delenv("PICKLE_WINDOW_TYPE", raising=False)
    _no_spawn(monkeypatch)
    assert pd.wake_type("클로 상태 알려줘") is True        # 우체통에만 남기고 전달 끝


def test_mentioning_pickle_waits_while_user_is_typing(monkeypatch):
    monkeypatch.delenv("PICKLE_WINDOW_TYPE", raising=False)
    monkeypatch.setattr(pd, "user_idle_seconds", lambda: 1.0)
    _no_spawn(monkeypatch)
    assert pd.wake_type("피클 보이나요?") is False          # 나중에 재시도(포커스 뺏지 않음)


def test_mentioning_pickle_types_when_idle(monkeypatch):
    monkeypatch.delenv("PICKLE_WINDOW_TYPE", raising=False)
    monkeypatch.setattr(pd, "user_idle_seconds", lambda: 30.0)
    calls = []
    monkeypatch.setattr(pd, "_child_type", lambda line: calls.append(line) or True)
    assert pd.wake_type("피클 보이나요?") is True and calls


def test_switch_zero_turns_everything_off(monkeypatch):
    monkeypatch.setenv("PICKLE_WINDOW_TYPE", "0")
    monkeypatch.setattr(pd, "user_idle_seconds", lambda: 99.0)
    _no_spawn(monkeypatch)
    assert pd.wake_type("피클 보이나요?") is True and pd._child_type("x") is True
