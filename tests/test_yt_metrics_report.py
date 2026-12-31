"""계약 테스트: yt_api_metrics 결과를 로컬 저장 + 요약 전송. 구현자는 이 파일을 수정하지 않는다."""
import json

import tools.yt_metrics_report as yr

DATA = {"collected_at": "2027-01-01T09:00:00", "channels": [
    {"name": "숫자로 읽는 세상", "status": "ok", "subscribers": 49, "total_views": 23098,
     "videos": [{"title": "美 4분기 성장률", "views": "345"}, {"title": "쿠바 칩", "views": "900"}, {"title": "금리", "views": "12"}]},
    {"name": "오늘의 리빙픽", "status": "ok", "subscribers": 7, "total_views": 7407, "videos": []},
    {"name": "코지", "status": "미확인", "reason": "x"},
]}


def test_summarize_goal_and_top_video():
    t = yr.summarize(DATA, goals={"숫자로 읽는 세상": 50})
    lines = t.splitlines()
    assert lines[0].startswith("유튜브 수치 2027-01-01")
    assert "숫자로 읽는 세상 구독 49명(목표 50까지 1명) · 총조회 23,098 · 상위: 쿠바 칩 900" in t
    assert "오늘의 리빙픽 구독 7명 · 총조회 7,407" in t and "상위" not in [x for x in lines if "리빙픽" in x][0]
    assert "코지 수집 실패(x)" in t


def test_latest_and_save_local(tmp_path):
    (tmp_path / "yt_api_metrics_20261230.json").write_text("{}", encoding="utf-8")
    (tmp_path / "yt_api_metrics_20261231.json").write_text(json.dumps(DATA), encoding="utf-8")
    assert yr.latest_file(tmp_path).name == "yt_api_metrics_20261231.json"
    assert yr.latest_file(tmp_path / "none") is None
    out = yr.save_local(DATA, tmp_path / "state")
    assert out.name == "20270101.json" and json.loads(out.read_text(encoding="utf-8"))["channels"][0]["subscribers"] == 49


def test_deliver_calls_both_and_survives_failure():
    calls = []
    yr.deliver("요약", send=lambda t: calls.append(("tg", t)) or True, post=lambda t: calls.append(("mb", t)))
    assert calls == [("tg", "요약"), ("mb", "요약")]
    def boom(t): raise RuntimeError("x")
    r = yr.deliver("요약", send=boom, post=lambda t: calls.append(("mb2", t)))
    assert r == {"telegram": False, "mailbox": True} and ("mb2", "요약") in calls
