import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import terminal_tool as t

def test_ok():
    r = t.run_and_judge("python --version"); assert r["status"] == "ok"
def test_missing_module():
    r = t.run_and_judge([sys.executable, "-c", "import nonexistent_mod_xyz"])
    assert r["reason"] == "missing_module" and "venv" in r["advice"]
def test_block():
    assert t.run_cmd("rm -rf /")["blocked"]
    assert t.run_cmd("echo x > state/approved_publish/a")["blocked"]
def test_timeout():
    r = t.run_and_judge([sys.executable, "-c", "import time;time.sleep(5)"], timeout_s=1); assert r["reason"] == "timeout"
