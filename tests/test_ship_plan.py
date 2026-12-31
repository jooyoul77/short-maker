"""tools/ship.py 의 판단 함수 계약. 네트워크·git 0."""
from tools import ship


def test_overlap_is_sorted_intersection():
    assert ship.overlap(["b.py", "a.py", "c.py"], ["c.py", "a.py", "z.py"]) == ["a.py", "c.py"]
    assert ship.overlap(["a.py"], []) == []
    assert ship.overlap([], ["a.py"]) == []


def test_worker_restart_needed_for_runtime_code_only():
    assert ship.worker_restart_needed(["studio/gemini_text.py"]) is True
    assert ship.worker_restart_needed(["ai_gateway/typed_router.py"]) is True
    assert ship.worker_restart_needed(["tools/log_event.py"]) is True
    assert ship.worker_restart_needed(["blog_auto/draft.py", "tests/test_x.py", "docs/a.md"]) is False
    assert ship.worker_restart_needed(["studio/readme.md"]) is False        # .py 만
    assert ship.worker_restart_needed(["tests/studio/test_a.py"]) is False
    assert ship.worker_restart_needed([]) is False


def test_plan_ok():
    p = ship.plan("abc", "abc", True, ["blog_auto/x.py"], ["docs/y.md"])
    assert p == {"ok": True, "reason": ""}


def test_plan_reasons_and_priority():
    assert ship.plan("abc", "abc", True, [], [])["reason"] == "nothing_to_ship"
    assert ship.plan("old", "abc", True, ["a.py"], [])["reason"] == "qa_not_passed"
    assert ship.plan("abc", "abc", False, ["a.py"], [])["reason"] == "not_idle"
    p = ship.plan("abc", "abc", True, ["a.py", "b.py"], ["b.py", "a.py"])
    assert p["ok"] is False and p["reason"] == "overlap:a.py,b.py"
    # 우선순위: nothing_to_ship > qa_not_passed > not_idle > overlap
    assert ship.plan("old", "abc", False, [], ["a.py"])["reason"] == "nothing_to_ship"
    assert ship.plan("old", "abc", False, ["a.py"], ["a.py"])["reason"] == "qa_not_passed"
    assert ship.plan("abc", "abc", False, ["a.py"], ["a.py"])["reason"] == "not_idle"


# ---- 모듈 1: 워커가 만드는 파일은 반영 판단에서 무시한다 ----
def test_is_worker_owned():
    for p in ("queue/state.json", "queue/processing/a.txt", "state/bridge_version.json",
              "state/approved_publish/queue/x.json", "output/worker/status.json", "logs/a.log",
              "rendered/a_upload_report.json", "work/cuba/a.json"):
        assert ship.is_worker_owned(p), p
    for p in ("tools/ship.py", "tests/test_a.py", "docs/CHAT_MAP.md", "studio/worker.py", "queued/x.py"):
        assert not ship.is_worker_owned(p), p


def test_overlap_ignores_worker_owned_files():
    assert ship.overlap(["queue/state.json", "tools/a.py"], ["queue/state.json", "tools/a.py"]) == ["tools/a.py"]
    assert ship.overlap(["queue/processing/x.txt"], ["queue/processing/x.txt"]) == []


def test_plan_ok_when_only_worker_files_overlap():
    p = ship.plan("abc", "abc", True, ["tools/a.py", "queue/state.json"], ["queue/state.json"])
    assert p == {"ok": True, "reason": ""}
    q = ship.plan("abc", "abc", True, ["tools/a.py"], ["tools/a.py", "queue/state.json"])
    assert q["reason"] == "overlap:tools/a.py"


def test_worker_only_diff():
    assert ship.worker_only(["queue/state.json", "state/bridge_version.json"]) is True
    assert ship.worker_only(["queue/state.json", "tools/a.py"]) is False
    assert ship.worker_only([]) is True


def test_plan_accepts_head_that_differs_from_qa_only_by_worker_files():
    ok = ship.plan("abc", "def", True, ["tools/a.py"], [], qa_to_head_files=["queue/state.json"])
    assert ok == {"ok": True, "reason": ""}
    bad = ship.plan("abc", "def", True, ["tools/a.py"], [], qa_to_head_files=["queue/state.json", "tools/a.py"])
    assert bad["reason"] == "qa_not_passed"
    assert ship.plan("abc", "def", True, ["tools/a.py"], [])["reason"] == "qa_not_passed"   # 기본값은 기존 동작
