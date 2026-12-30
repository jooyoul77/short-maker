"""워커 git 안정화: 잠금 파일은 스냅샷에서 제외, 느린 git 호출은 로그에 남긴다."""
import io
import subprocess
from pathlib import Path
from types import SimpleNamespace

from studio import worker

ROOT = Path(__file__).resolve().parents[1]


def test_volatile_lock_files_are_gitignored():
    for f in ("state/chrome_profile.lock", "blog_auto/state/run.lock"):
        r = subprocess.run(["git", "check-ignore", "-q", f], cwd=ROOT)
        assert r.returncode == 0, f"{f} 가 .gitignore 에 없다"


def test_slow_git_call_is_logged(monkeypatch):
    ticks = iter([0.0, 12.5])
    monkeypatch.setattr(worker.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(worker.gitlock, "run_git", lambda *a, **k: SimpleNamespace(returncode=0, stdout="", stderr=""))
    logged = []
    monkeypatch.setattr(worker, "log", lambda msg, fh=None: logged.append(msg))
    assert worker._git("add", "-A", fh=io.StringIO()) == 0
    assert any("[git] 느림 add 12.5s" in m for m in logged)


def test_fast_git_call_is_not_logged(monkeypatch):
    ticks = iter([0.0, 0.2])
    monkeypatch.setattr(worker.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(worker.gitlock, "run_git", lambda *a, **k: SimpleNamespace(returncode=0, stdout="", stderr=""))
    logged = []
    monkeypatch.setattr(worker, "log", lambda msg, fh=None: logged.append(msg))
    worker._git("status")
    assert logged == []
