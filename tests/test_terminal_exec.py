import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio import terminal_exec as te


def test_venv_python_exists():
    assert Path(te.venv_python()).exists()


def test_ok_and_classify():
    r = te.run_and_judge([sys.executable, "-c", "print('hi')"])
    assert r["status"] == "ok" and "hi" in r["stdout"]
    r = te.run_and_judge([sys.executable, "-c", "import nonexistent_mod_xyz"])
    assert r["reason"] == "missing_module"


def test_blocked_publish_and_timeout():
    assert te.run_and_judge("echo x > state/approved_publish/a")["reason"] == "blocked"
    r = te.run_and_judge([sys.executable, "-c", "import time;time.sleep(5)"], timeout_s=1)
    assert r["reason"] == "timeout"
