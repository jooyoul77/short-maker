"""git 타임아웃·백업 로그 단위 테스트(네트워크 불필요)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from studio import gitlock  # noqa: E402


def test_run_git_ok(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    r = gitlock.run_git(["status", "--short"], tmp_path, timeout=30, capture_output=True, text=True)
    assert r.returncode == 0


def test_run_git_timeout_kills_and_clears_lock(tmp_path, monkeypatch):
    called = {}
    monkeypatch.setattr(gitlock, "clear_stale_index_lock", lambda repo, max_age=60, **k: called.setdefault("repo", repo))

    class P:
        pid = 1
        args = ["git"]
        returncode = None
        n = 0
        def communicate(self, timeout=None):
            P.n += 1
            if P.n == 1:
                raise subprocess.TimeoutExpired("git", timeout)
            return ("", "")
        def kill(self):
            called["killed"] = True

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: P())
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: called.setdefault("taskkill", True))
    r = gitlock.run_git(["fetch"], tmp_path, timeout=1, capture_output=True, text=True)
    assert r.returncode == 124 and "timeout" in r.stderr
    assert called["repo"] == tmp_path and (called.get("killed") or called.get("taskkill"))


def test_backup_push_logs_failure(tmp_path, monkeypatch):
    import git_backup_push as g
    monkeypatch.setattr(g, "LOG", tmp_path / "x.log")
    monkeypatch.setattr(g, "notify", lambda s: None)
    def fake(cmd, **k):
        if cmd[0] == "git":
            return subprocess.CompletedProcess(cmd, 0, "2\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", "line1\nfatal: rejected")
    monkeypatch.setattr(g.subprocess, "run", fake)
    assert g.main([]) == 1
    t = (tmp_path / "x.log").read_text(encoding="utf-8")
    assert "rc=1" in t and "fatal: rejected" in t
