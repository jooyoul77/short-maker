import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import subprocess

import tg_pickle_direct as pd


def test_window_typing_is_off_by_default(monkeypatch):
    monkeypatch.delenv("PICKLE_WINDOW_TYPE", raising=False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("창 입력 프로세스를 띄우면 안 된다")))
    assert pd._child_type("아무 글") is True


def test_window_typing_can_be_turned_on(monkeypatch):
    monkeypatch.setenv("PICKLE_WINDOW_TYPE", "1")
    calls = []

    class R:
        returncode = 0
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: calls.append(1) or R())
    assert pd._child_type("글") is True and calls
