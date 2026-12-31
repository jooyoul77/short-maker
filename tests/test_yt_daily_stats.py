"""계약 테스트: 스튜디오 일일 수치 요약. 구현자는 이 파일을 수정하지 않는다."""
import tools.yt_daily_stats as ys

BODY = ("채널 분석\n현재 구독자 수\n8\n+5 (지난 28일 동안)\n실시간 집계 보기\n요약\n지난 28일\n조회수\t7.2천\t\n—\n"
        "시청 시간(단위: 시간)\t23.9\t\n인기 콘텐츠\n지난 48시간 · 조회수\n비 오는 날 빨래\n\t\n461\n겨울 아침 코막힘\n\t\n1\n")


def test_parse_stats():
    r = ys.parse_stats(BODY)
    assert r["subs"] == 8 and r["delta28"] == 5 and r["views28"] == "7.2천" and r["top"] == ["비 오는 날 빨래 461", "겨울 아침 코막힘 1"]


def test_parse_stats_missing_and_goal():
    assert ys.parse_stats("아무것도 없음")["subs"] is None
    assert ys.format_message({"subs": 8, "delta28": 5, "views28": "7.2천", "top": []}, goal=50) == "구독자 8명(28일 +5) · 조회수 7.2천 · 목표 50명까지 42명"
    assert "읽기 실패" in ys.format_message({"subs": None, "delta28": None, "views28": None, "top": []}, goal=50)
