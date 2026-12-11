"""#196 A: 로컬 LLM 샌드박스 가드 — 가짜 generator·applier·clock (git·네트워크 없음)."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from ai_gateway import local_llm_guard as g

GOOD = "설명\n```diff\n--- a/src/a.py\n+++ b/src/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n```\n끝"


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (root / "src" / "b.py").write_text("y = 1\n", encoding="utf-8")
    return root


def task(tmp_path, **kw):
    return {"id": "t1", "goal": "g", "files": ["src/a.py"], "sandbox_root": str(tmp_path / "sb"), **kw}


def run(repo, tmp_path, gen=lambda *a: GOOD, clock=datetime.now, rc=0, calls=None, dry_run=False, **kw):
    def applier(patch, cwd, check_only):
        if calls is not None:
            calls.append((Path(cwd), check_only))
        return rc, "bad patch"

    return g.run_task(task(tmp_path, **kw), gen, clock, applier, lambda m: None, repo, dry_run)


def test_task_requires_id_goal_files(repo, tmp_path):
    for key in ("id", "goal", "files"):
        with pytest.raises(g.TaskError):
            g.load_task({k: v for k, v in task(tmp_path).items() if k != key}, repo)
    with pytest.raises(g.TaskError):
        g.load_task(task(tmp_path, files=["src/none.py"]), repo)
    with pytest.raises(g.TaskError):
        g.load_task(task(tmp_path, id=".."), repo)
    t = g.load_task(task(tmp_path, max_attempts=9, max_seconds=9999), repo, log=lambda m: None)
    assert (t["max_attempts"], t["max_seconds"]) == (3, 600)
    with pytest.raises(g.TaskError):        # 저장소 안 work/ 밖은 샌드박스가 될 수 없다
        run(repo, tmp_path, sandbox_root="src")


def test_sandbox_copies_only_listed_files(repo, tmp_path):
    work = Path(run(repo, tmp_path)["sandbox"])
    assert [p.relative_to(work).as_posix() for p in work.rglob("*") if p.is_file()] == ["src/a.py"]


def test_patch_written_inside_sandbox_only(repo, tmp_path):
    def snap():
        return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in repo.rglob("*") if p.is_file()}

    before, calls = snap(), []
    r = run(repo, tmp_path, calls=calls, apply=True)
    assert r["status"] == "ok" and Path(r["patch"]) == (tmp_path / "sb" / "t1" / "patch.diff").resolve()
    assert Path(r["patch"]).read_text(encoding="utf-8").startswith("--- a/src/a.py")
    assert snap() == before
    assert [c for c, _ in calls] == [Path(r["sandbox"])] * 2 and [k for _, k in calls] == [True, False]
    with pytest.raises(g.SandboxViolation):
        g._write(tmp_path / "sb", repo / "src" / "a.py", "z")


@pytest.mark.parametrize("path", ["a/../x.py", "/etc/passwd", "C:/x.py", "a/C:/x.py", "a//etc/passwd"])
def test_rejects_parent_escape_and_absolute_path(path):
    diff = f"--- {path}\n+++ {path}\n@@ -1 +1 @@\n-x\n+y\n"
    assert g.check_patch(diff, ["src/a.py"])


def test_rejects_path_outside_files_list():
    assert "목록 밖" in g.check_patch("--- a/src/b.py\n+++ b/src/b.py\n@@ -1 +1 @@\n-x\n+y\n", ["src/a.py"])
    assert "금지 경로" in g.check_patch("--- a/queue/x\n+++ b/queue/x\n@@ -1 +1 @@\n-x\n+y\n", ["queue/x"])
    ok = "--- a/studio/queue/notify.py\n+++ b/studio/queue/notify.py\n@@ -1 +1 @@\n--- old comment\n+++ new\n"
    assert g.check_patch(ok, ["studio/queue/notify.py"]) is None     # hunk 본문은 헤더가 아니다
    second = ok + "--- a/src/b.py\n+++ b/src/b.py\n@@ -1 +1 @@\n-x\n+y\n"
    assert "목록 밖" in g.check_patch(second, ["studio/queue/notify.py"])
    assert "바이너리" in g.check_patch("diff --git a/src/a.py b/src/a.py\nGIT binary patch\n", ["src/a.py"])
    assert "200KB" in g.check_patch("x" * 200_001, ["src/a.py"])


def test_three_rejects_end_with_attempts_exceeded_and_escalate_flag(repo, tmp_path):
    contexts = []
    r = run(repo, tmp_path, gen=lambda t, c, s: contexts.append(c) or GOOD, rc=1)
    assert (r["status"], r["attempts"], r["escalate"], r["next"], r["patch"]) == \
        ("attempts_exceeded", 3, True, "parent_model", None)
    assert "bad patch" in contexts[1] and len(r["rejects"]) == 3
    assert g.should_escalate("t1", tmp_path / "sb")["status"] == "attempts_exceeded"
    assert run(repo, tmp_path, gen=lambda *a: "모름")["rejects"] == ["diff 없음"] * 3


def test_ten_minute_budget_stops_with_timeout(repo, tmp_path):
    now, remaining = [datetime(2026, 12, 11)], []

    def slow(t, c, sec):
        remaining.append(sec)
        now[0] += timedelta(seconds=601)
        return GOOD

    r = run(repo, tmp_path, gen=slow, clock=lambda: now[0])
    assert (r["status"], r["attempts"], r["next"], r["patch"]) == ("timeout", 1, "parent_model", None)
    assert remaining == [600] and g.should_escalate("t1", tmp_path / "sb")


def test_generator_exception_marks_skipped_manual(repo, tmp_path):
    def down(*a):
        raise ConnectionRefusedError()

    r = run(repo, tmp_path, gen=down)
    assert (r["status"], r["escalate_reason"], r["next"], r["escalate"]) == \
        ("skipped", "local_llm_unavailable", "manual", True)

    def boom(*a):
        raise KeyError("message")

    r = run(repo, tmp_path, gen=boom)
    assert r["status"] == "skipped" and r["next"] == "manual" and "KeyError" in r["escalate_reason"]


def test_dry_run_makes_no_model_call(repo, tmp_path):
    def never(*a):
        raise AssertionError("모델 호출")

    r = run(repo, tmp_path, gen=never, dry_run=True)
    assert r["attempts"] == 0 and not r["escalate"] and (tmp_path / "sb" / "t1" / "prompt.txt").is_file()


def test_apply_off_by_default(repo, tmp_path):
    calls = []
    run(repo, tmp_path, calls=calls)
    assert [k for _, k in calls] == [True]
    assert g.should_escalate("t1", tmp_path / "sb") is None


def test_selftest_passes(capsys):
    assert g.selftest() == 0 and "SELFTEST 통과" in capsys.readouterr().out
