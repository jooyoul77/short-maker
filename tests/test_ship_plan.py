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
