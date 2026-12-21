import importlib.util
import os
import time
from pathlib import Path

from studio import batch_queue as bq

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("session_age_guard", ROOT / "tools" / "session_age_guard.py")
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)


def I(n, model="haiku", text="작업", lane="light"):
    return bq.Item(n, text, model, lane)


def test_group_same_model_and_cap():
    g = bq.group_batches([I("a"), I("b"), I("c"), I("d"), I("e")])
    assert [len(x) for x in g] == [4, 1]


def test_group_splits_on_model_lane_and_big():
    big = I("big", text="x" * (bq.SMALL_BYTES + 1))
    g = bq.group_batches([I("a"), I("b", "sonnet"), I("c", lane="heavy"), big, I("d")])
    assert [[i.name for i in x] for x in g] == [["a"], ["b"], ["c"], ["big"], ["d"]]


def _ok_runner(calls):
    def r(prompt, timeout):
        calls.append((prompt, timeout))
        if "=== TASK" in prompt:
            names = [n for n in ("a", "b", "c") if f"=== TASK {n} ===" in prompt]
            return 0, "\n".join(f"=== RESULT {n} OK ===\n끝 {n}\n=== END {n} ===" for n in names)
        return 0, "single ok"
    return r


def test_batch_one_session():
    calls = []
    out = bq.run_all([I("a"), I("b"), I("c")], _ok_runner(calls))
    assert len(calls) == 1 and all(o.ok and o.mode == "batch" for o in out)
    assert calls[0][1] == bq.batch_timeout(3) <= bq.BATCH_TIMEOUT_CAP


def test_failure_isolation_only_failed_rerun():
    calls = []

    def r(prompt, timeout):
        calls.append(prompt)
        if "=== TASK" in prompt:
            return 0, ("=== RESULT a OK ===\nx\n=== END a ===\n=== RESULT b FAIL ===\n안됨\n=== END b ===\n")  # c 누락
        return 0, "재실행 ok"
    out = {o.name: o for o in bq.run_all([I("a"), I("b"), I("c")], r)}
    assert out["a"].mode == "batch" and out["b"].mode == "single" and out["c"].mode == "single"
    assert len(calls) == 3  # 묶음 1 + b,c 개별 2


def test_batch_timeout_falls_back_to_single():
    n = {"i": 0}

    def r(prompt, timeout):
        n["i"] += 1
        if "=== TASK" in prompt:
            raise TimeoutError
        return 0, "ok"
    out = bq.run_all([I("a"), I("b")], r)
    assert all(o.ok and o.mode == "single" for o in out) and n["i"] == 3


def test_single_failure_does_not_stop_others():
    def r(prompt, timeout):
        if "=== TASK" in prompt:
            return 1, ""
        return (1, "") if "BAD" in prompt else (0, "ok")
    out = {o.name: o for o in bq.run_all([I("a", text="BAD"), I("b")], r)}
    assert not out["a"].ok and out["b"].ok


def test_guard_blocks_old_session(tmp_path, monkeypatch):
    monkeypatch.delenv("SESSION_GUARD_OFF", raising=False)
    monkeypatch.delenv("SESSION_MAX_IDLE_MIN", raising=False)
    t = tmp_path / "t.jsonl"
    t.write_text("{}")
    now = time.time()
    os.utime(t, (now - 61 * 60, now - 61 * 60))
    d = {"transcript_path": str(t), "session_id": "s1"}
    assert guard.decide(d, now, tmp_path)[0] == 2
    assert guard.decide(d, now, tmp_path)[0] == 0      # 두 번째는 통과(가두지 않음)


def test_guard_allows_fresh_and_missing(tmp_path, monkeypatch):
    monkeypatch.delenv("SESSION_GUARD_OFF", raising=False)
    t = tmp_path / "t.jsonl"
    t.write_text("{}")
    os.utime(t, (time.time() - 59 * 60,) * 2)
    assert guard.decide({"transcript_path": str(t), "session_id": "s2"}, time.time(), tmp_path)[0] == 0
    assert guard.decide({"transcript_path": str(tmp_path / "none"), "session_id": "s3"}, None, tmp_path)[0] == 0
    assert guard.decide({}, None, tmp_path)[0] == 0
