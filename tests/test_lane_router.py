import time

import pytest

from studio import lane_router as lr


def test_side_by_path():
    assert lr.route("D:\\roblox-deck-survival\\ 카드 밸런스 점검") == lr.LANE_SIDE
    assert lr.route("D:/shorts_preview/a.html 시안 수정") == lr.LANE_SIDE
    assert lr.route("docs/specs/x.md 보강") == lr.LANE_SIDE


def test_side_by_tag():
    assert lr.route("[독립] 읽기 전용 조사") == lr.LANE_SIDE


def test_main_wins_over_tag_and_mixed():
    assert lr.route("[독립] D:\\shorts-maker\\studio\\worker.py 수정") == lr.LANE_MAIN
    assert lr.route("[독립] 결과를 커밋해줘") == lr.LANE_MAIN
    assert lr.route("docs/a.md 와 studio/worker.py 수정") == lr.LANE_MAIN
    assert lr.route("D:/shorts_preview/a.html 만들고 렌더") == lr.LANE_MAIN


def test_ambiguous_is_main():
    assert lr.route("뭔가 해줘") == lr.LANE_MAIN
    assert lr.route("") == lr.LANE_MAIN


def test_timeout_env():
    assert lr.task_timeout_sec({}) == 1500
    assert lr.task_timeout_sec({"WORKER_TASK_TIMEOUT_SEC": "60"}) == 60
    assert lr.task_timeout_sec({"WORKER_TASK_TIMEOUT_SEC": "x"}) == 1500


def test_run_with_timeout_records_and_alerts():
    rec, al = [], []
    st, _ = lr.run_with_timeout(lambda: time.sleep(1), 0.1, name="t1",
                                record=lambda k, n: rec.append((k, n)), alert=al.append)
    assert st == "timeout" and rec == [("timeout", "t1")] and len(al) == 1


def test_run_with_timeout_ok_and_error():
    assert lr.run_with_timeout(lambda: 7, 1) == ("ok", 7)
    with pytest.raises(ZeroDivisionError):
        lr.run_with_timeout(lambda: 1 / 0, 1)
