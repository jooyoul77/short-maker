import io
import pytest
from Test.parallel_orch import free_chain as fc


def _run(argv, callers, monkeypatch):
    monkeypatch.setattr(fc, "build_chain", lambda env=None, ollama_up=True: ["groq", "ollama", "claude"])
    buf = io.StringIO()
    return fc.cli(argv, callers=callers, out=buf), buf.getvalue()


def test_cli_task_ok(monkeypatch, capsys):
    rc, out = _run(["--task", "hi"], {"groq": lambda p: "답:" + p}, monkeypatch)
    assert rc == 0 and out.strip() == "답:hi"
    assert "stage=groq" in capsys.readouterr().err


def test_cli_file_and_fallback(monkeypatch, tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("지시", encoding="utf-8")
    rc, out = _run(["--file", str(f)], {"groq": lambda p: "", "ollama": lambda p: "ok"}, monkeypatch)
    assert rc == 0 and out.strip() == "ok"


def test_cli_all_fail_escalates(monkeypatch):
    rc, _ = _run(["--task", "x"], {"groq": lambda p: "", "claude": lambda p: "no"}, monkeypatch)
    assert rc == 2


def test_cli_empty(monkeypatch):
    rc, _ = _run(["--task", " "], {}, monkeypatch)
    assert rc == 1
