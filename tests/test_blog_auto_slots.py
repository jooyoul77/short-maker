from datetime import date, datetime

from blog_auto import config, slots

CFG = config.read_json(config.SCHEDULE_FILE)


def test_one_revenue_two_info_per_day():
    rev = [s for s, v in slots.SLOTS.items() if v["platform"] == "naver" and v["revenue"]]
    assert rev == ["naver_1930"]
    assert slots.SLOTS["naver_1030"]["revenue"] is False and slots.SLOTS["naver_1500"]["revenue"] is False
    assert slots.SLOTS["magazine_sat"]["revenue"] is False


def test_assignment_deterministic():
    assert slots.assignment("naver_1930", "2026-12-14") == slots.assignment("naver_1930", date(2026, 12, 14))
    assert slots.assignment("naver_1930", "2026-12-14")["theme"] in slots.THEMES_1930


def test_magazine_rotation():
    a = slots.assignment("magazine_sat", "2026-12-19")
    assert (a["theme"], a["vol"]) == ("여행", 2)
    assert slots.assignment("magazine_sat", "2026-12-26")["theme"] == "패션/뷰티"
    assert slots.assignment("magazine_sat", "2027-01-02")["theme"] == "시즌·자동차"
    b = slots.assignment("magazine_sat", "2027-01-09")
    assert (b["theme"], b["vol"]) == ("리빙", 3)


def test_window_pm10():
    assert slots.in_window("naver_1030", datetime(2026, 12, 14, 10, 40), CFG)
    assert slots.in_window("naver_1030", datetime(2026, 12, 14, 10, 20), CFG)
    assert not slots.in_window("naver_1030", datetime(2026, 12, 14, 10, 41), CFG)
    assert not slots.in_window("naver_1030", datetime(2026, 12, 14, 10, 19), CFG)


def test_magazine_only_saturday_and_due():
    assert slots.in_window("magazine_sat", datetime(2026, 12, 19, 11, 0), CFG)
    assert not slots.in_window("magazine_sat", datetime(2026, 12, 20, 11, 0), CFG)
    assert slots.due_slots(datetime(2026, 12, 19, 11, 3), CFG) == ["magazine_sat"]
    assert slots.due_slots(datetime(2026, 12, 14, 12, 0), CFG) == []
