import datetime as dt
import subprocess
from pathlib import Path

import pytest

from tools import promote as P


def _git(r, *a):
    return subprocess.run(["git", *a], cwd=r, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "main"
    r.mkdir()
    _git(r, "init", "-q"); _git(r, "config", "user.email", "a@b"); _git(r, "config", "user.name", "t")
    (r / "f").write_text("1"); _git(r, "add", "."); _git(r, "commit", "-qm", "1")
    prod = tmp_path / "prod"
    _git(r, "worktree", "add", "--detach", str(prod), "HEAD")
    return r, prod


def _commit(r, n):
    (r / "f").write_text(n); _git(r, "commit", "-qam", n)
    return _git(r, "rev-parse", "HEAD")


def test_next_tag():
    d = dt.date(2026, 12, 19)
    assert P.next_tag([], d) == "prod/20261219-1"
    assert P.next_tag(["prod/20261219-1"], d) == "prod/20261219-2"


def test_idle(tmp_path):
    assert P.is_idle(tmp_path)
    (tmp_path / "queue" / "processing").mkdir(parents=True)
    (tmp_path / "queue" / "processing" / "x.txt").write_text("a")
    assert not P.is_idle(tmp_path)


def test_promote_needs_qa_and_prod(repo, tmp_path):
    r, prod = repo
    sha = _commit(r, "2")
    with pytest.raises(RuntimeError, match="QA"):
        P.promote(None, r, prod)
    P.write_qa_pass(sha, r)
    with pytest.raises(RuntimeError, match="prod worktree 없음"):
        P.promote(None, r, tmp_path / "nope")


def test_promote_and_rollback(repo):
    r, prod = repo
    s2 = _commit(r, "2"); P.write_qa_pass(s2, r)
    t1 = P.promote(None, r, prod)
    assert _git(prod, "rev-parse", "HEAD") == s2
    s3 = _commit(r, "3"); P.write_qa_pass(s3, r)
    P.promote(None, r, prod)
    assert _git(prod, "rev-parse", "HEAD") == s3
    assert P.rollback(r, prod) == t1
    assert _git(prod, "rev-parse", "HEAD") == s2


def test_promote_refused_when_busy(repo):
    r, prod = repo
    s = _commit(r, "2"); P.write_qa_pass(s, r)
    (r / "queue" / "processing").mkdir(parents=True)
    (r / "queue" / "processing" / "x").write_text("a")
    with pytest.raises(RuntimeError, match="idle"):
        P.promote(None, r, prod)


def test_lock_exclusive(tmp_path):
    with P.promote_lock(tmp_path):
        with pytest.raises(RuntimeError):
            with P.promote_lock(tmp_path):
                pass
    with P.promote_lock(tmp_path):
        pass


def test_size_guard(repo):
    r, _ = repo
    (r / "a.mp4").write_text("x"); _git(r, "add", "."); _git(r, "commit", "-qm", "v")
    assert any("a.mp4" in b for b in P.size_guard(r))

def _status(main, processing, age_s=0):
    """워커가 쓰는 output/worker/status.json 흉내(updated_at 은 age_s 초 전)."""
    import json
    f = main / "output" / "worker" / "status.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    t = (dt.datetime.now() - dt.timedelta(seconds=age_s)).strftime("%Y-%m-%d %H:%M:%S")
    f.write_text(json.dumps({"updated_at": t, "queue": {"processing": processing}}), encoding="utf-8")


def _orphan(main):
    (main / "queue" / "processing").mkdir(parents=True, exist_ok=True)
    (main / "queue" / "processing" / "x.txt").write_text("1", encoding="utf-8")


def test_idle_trusts_fresh_worker_status_over_orphan_files(tmp_path):
    _orphan(tmp_path); _status(tmp_path, 0)
    assert P.is_idle(tmp_path)           # 고아 파일이 있어도 워커가 처리 0건이라고 하면 idle


def test_not_idle_when_fresh_worker_status_has_processing(tmp_path):
    _status(tmp_path, 2)
    assert not P.is_idle(tmp_path)


def test_stale_worker_status_falls_back_to_folder_check(tmp_path):
    _orphan(tmp_path); _status(tmp_path, 0, age_s=3600)
    assert not P.is_idle(tmp_path)       # 오래된 상태는 믿지 않고 폴더 검사로


def test_idle_when_no_current_task_even_if_processing_leftover(tmp_path):
    import json
    _status(tmp_path, 1)
    f = tmp_path / "output" / "worker" / "status.json"
    d = json.loads(f.read_text(encoding="utf-8")); d["worker"] = {"current": None}
    f.write_text(json.dumps(d), encoding="utf-8")
    assert P.is_idle(tmp_path)           # 끊긴 작업 찌꺼기 1건만 남은 상태


def test_not_idle_when_current_task_running(tmp_path):
    import json
    _status(tmp_path, 1)
    f = tmp_path / "output" / "worker" / "status.json"
    d = json.loads(f.read_text(encoding="utf-8")); d["worker"] = {"current": {"name": "x"}}
    f.write_text(json.dumps(d), encoding="utf-8")
    assert not P.is_idle(tmp_path)
