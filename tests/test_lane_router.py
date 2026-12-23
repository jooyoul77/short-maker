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


@pytest.mark.parametrize("kw", ["blender", "Cycles", "3D", "TTS", "qwen3", "applio", "ffmpeg",
                                "remotion", "mp4", "렌더", "더빙", "음성", "성우"])
def test_gpu_keywords_force_gpu(kw):
    assert lr.route(f"작업 {kw} 처리") == lr.LANE_GPU
    assert lr.route(f"[독립] HTML 시안 {kw}") == lr.LANE_GPU      # 충돌 → gpu


@pytest.mark.parametrize("t", ["HTML 시안 수정", "블로거 도구 점검", "문서 조사", "스크립트 수정",
                               "VS Code 세팅", "중복글 삭제", "코드 리뷰"])
def test_side_keywords(t):
    assert lr.route(t) == lr.LANE_SIDE


def test_side_word_loses_to_main_path():
    assert lr.route("studio/worker.py 코드 리뷰") == lr.LANE_GPU


def test_alias():
    assert lr.LANE_MAIN == lr.LANE_GPU == "lane_gpu"
