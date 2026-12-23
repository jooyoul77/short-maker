import subprocess
import sys

import pytest

from studio import worker


def test_grandchild_holding_pipe_does_not_hang():
    code = ("import subprocess,sys;"
            "subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)']);print('ok')")
    r = worker.run_bounded([sys.executable, "-c", code], timeout=20)
    assert r.returncode == 0 and "ok" in r.stdout


def test_hard_timeout_kills():
    with pytest.raises(subprocess.TimeoutExpired):
        worker.run_bounded([sys.executable, "-c", "import time;time.sleep(30)"], timeout=1)


def test_warn_called():
    hits = []
    worker.run_bounded([sys.executable, "-c", "import time;time.sleep(1.5)"], timeout=20,
                       warn_after=0.1, on_warn=hits.append)
    assert len(hits) == 1
