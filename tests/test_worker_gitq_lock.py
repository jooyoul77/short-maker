"""#168: GitHub 큐 실패 task 재실행 차단 + 모든 실행 경로 HEAVY_LOCK. 네트워크·GPU·실제 claude 없음."""
import io
import json
from types import SimpleNamespace

import pytest

from studio import worker


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    """워커 상태 파일·미러를 전부 tmp_path 로 돌린다."""
    logs = tmp_path / "logs"
    logs.mkdir()
    monkeypatch.setattr(worker, "LOG_DIR", logs)
    monkeypatch.setattr(worker, "GITQ_DIR", logs / "gitq")
    monkeypatch.setattr(worker, "GITQ_STATE", logs / "gitq_seen.json")
    monkeypatch.setattr(worker, "GITQ_FAILED", logs / "gitq_failed.json")
    monkeypatch.setattr(worker, "QUEUE_TOKEN_FILE", worker.QUEUE_TOKEN_FILE)
    monkeypatch.setattr(worker, "BRIDGE_STATE", logs / "bridge_seen.json")


class DepthLock:
    def __init__(self):
        self.depth = 0

    def __enter__(self):
        assert self.depth == 0, "HEAVY_LOCK 이중 획득(교착)"
        self.depth += 1

    def __exit__(self, *exc):
        self.depth -= 1
        return False


def fake_task(calls, outcome):
    def run(q, f, fh, light=False, result=None):
        calls.append(f.name)
        result.update(outcome)
        return False
    return run


def run_twice(monkeypatch, outcome):
    calls, saved, seen = [], [], set()
    monkeypatch.setattr(worker, "process_task", fake_task(calls, outcome))
    files = [("claude_task_1_x.txt", b"do it")]
    for _ in range(2):
        worker.run_git_queue(files, None, io.StringIO(), bridge=True, seen=seen,
                             state_save=lambda s: saved.append(set(s)))
    return calls, saved, seen, worker._sig(*files[0])


def test_gitq_failed_task_not_retried(monkeypatch):
    calls, saved, seen, sg = run_twice(monkeypatch, {"executed": True, "rc": 1, "reason": "claude 종료 코드 1"})
    assert len(calls) == 1
    assert sg in seen and saved == [{sg}]
    rec = json.loads(worker.GITQ_FAILED.read_text(encoding="utf-8"))[sg]
    assert rec["rc"] == 1 and rec["executed"] is True and rec["name"] == "claude_task_1_x.txt"


def test_gitq_not_logged_in_task_still_retried(monkeypatch):
    calls, saved, seen, sg = run_twice(monkeypatch, {"executed": False, "rc": None, "reason": "로그인 필요"})
    assert len(calls) == 2
    assert sg not in seen and saved == []
    assert not worker.GITQ_FAILED.exists()


def test_gitq_failed_record_keeps_latest_100():
    for i in range(105):
        worker.gitq_record_failed(f"s{i}", f"n{i}", {"executed": True, "rc": 1})
    data = json.loads(worker.GITQ_FAILED.read_text(encoding="utf-8"))
    assert len(data) == 100 and "s4" not in data and "s104" in data


@pytest.mark.parametrize("logged_in, executed, rc", [(True, True, 7), (False, False, None)])
def test_process_task_fills_result(tmp_path, monkeypatch, logged_in, executed, rc):
    monkeypatch.setattr(worker, "claude_logged_in", lambda fh: logged_in)
    monkeypatch.setattr(worker, "claude_cmd", lambda *a, **k: ["claude"])
    monkeypatch.setattr(worker, "claude_env", lambda: {})
    monkeypatch.setattr(worker.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(returncode=7, stdout="", stderr="boom"))
    # 워커는 클로드를 run_bounded(임시 파일 출력·경보·하드 타임아웃)로 실행한다 — 이것도 막아야 실제 실행으로 새지 않는다
    monkeypatch.setattr(worker, "run_bounded", lambda *a, **k: SimpleNamespace(returncode=7, stdout="", stderr="boom"))
    tf = tmp_path / "claude_task_1_light.txt"
    tf.write_text("do it", encoding="utf-8")
    st: dict = {}
    assert worker.process_task(tmp_path, tf, io.StringIO(), light=True, result=st) is False
    assert st["executed"] is executed and st["rc"] == rc and st["reason"]
    assert tf.exists() is not executed


def test_drive_order_runs_under_heavy_lock(tmp_path, monkeypatch):
    lock, depths = DepthLock(), []
    monkeypatch.setattr(worker, "HEAVY_LOCK", lock)
    monkeypatch.setattr(worker, "process", lambda q, f, fh: depths.append(lock.depth) or True)
    q = tmp_path / "q"
    (q / "orders").mkdir(parents=True)
    (q / "orders" / "a.json").write_text('{"kit": "a"}', encoding="utf-8")
    assert worker.main(["--queue", str(q), "--no-git-queue", "--once"]) == 0
    assert depths == [1] and lock.depth == 0


def test_gitq_paths_under_lock_and_light_bypass(tmp_path, monkeypatch):
    lock, seen_calls = DepthLock(), {}

    def task(q, f, fh, light=False, result=None):
        seen_calls[f.name] = (lock.depth, light)
        return True

    def order(q, f, fh):
        seen_calls[f.name] = (lock.depth, False)
        return True

    monkeypatch.setattr(worker, "HEAVY_LOCK", lock)
    monkeypatch.setattr(worker, "process_task", task)
    monkeypatch.setattr(worker, "process", order)
    monkeypatch.setattr(worker, "validate_order", lambda o: {"kit": "a", "output_name": "a"})
    monkeypatch.setattr(worker, "gitq_seen", lambda: set())
    monkeypatch.setattr(worker, "git_queue_fetch", lambda **k: [
        ("claude_task_9_heavy.txt", b"x"), ("claude_task_10_light_bulk.txt", b"y"), ("order_x.json", b"{}")])
    q = tmp_path / "q"
    (q / "orders").mkdir(parents=True)
    assert worker.main(["--queue", str(q), "--bridge", "--once", "--no-git-store"]) == 0   # #190: 예전 경로
    assert seen_calls == {"claude_task_9_heavy.txt": (1, False),
                          "claude_task_10_light_bulk.txt": (0, True),
                          "order_x.json": (1, False)}


def test_gitq_bad_json_keeps_existing_behaviour():
    # 기존 동작: 파싱 안 되는 JSON 은 기록하지 않고(다음에 재시도), 검증에 실패한 주문은 기록한다.
    seen: set = set()
    worker.run_git_queue([("broken.json", b"{"), ("bad.json", b"[1]")], None, io.StringIO(), seen=seen)
    assert seen == {worker._sig("bad.json", b"[1]")}


def test_light_task_gets_haiku_and_turn_cap(monkeypatch):
    monkeypatch.setattr(worker.shutil, "which", lambda n: "claude")
    monkeypatch.setenv("CLAUDE_BRIDGE_LIGHT_MODEL", "haiku")
    monkeypatch.delenv("CLAUDE_BRIDGE_ARGS", raising=False)
    monkeypatch.delenv("CLAUDE_LIGHT_MAX_TURNS", raising=False)
    monkeypatch.setattr(worker, "_light_model_ok", lambda exe, m: True)
    monkeypatch.setattr(worker, "_supports_max_turns", lambda exe: True)
    args = worker.claude_cmd("지시서", light=True)
    assert "--model" in args and args[args.index("--model") + 1] == "haiku"
    assert args[args.index("--max-turns") + 1] == "15"


def test_heavy_task_keeps_sonnet_and_50_turns(monkeypatch):
    monkeypatch.setattr(worker.shutil, "which", lambda n: "claude")
    monkeypatch.delenv("CLAUDE_BRIDGE_MODEL", raising=False)
    monkeypatch.delenv("CLAUDE_BRIDGE_ARGS", raising=False)
    monkeypatch.delenv("CLAUDE_MAX_TURNS", raising=False)
    monkeypatch.setattr(worker, "_supports_max_turns", lambda exe: True)
    args = worker.claude_cmd(light=False)
    assert args[args.index("--model") + 1] == "sonnet"
    assert args[args.index("--max-turns") + 1] == "50"


def test_light_model_falls_back_when_unavailable(monkeypatch):
    monkeypatch.setattr(worker.shutil, "which", lambda n: "claude")
    monkeypatch.delenv("CLAUDE_BRIDGE_ARGS", raising=False)
    monkeypatch.setattr(worker, "_light_model_ok", lambda exe, m: False)
    monkeypatch.setattr(worker, "_supports_max_turns", lambda exe: False)
    args = worker.claude_cmd(light=True)
    assert args[args.index("--model") + 1] == "sonnet" and "--max-turns" not in args
