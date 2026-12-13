"""#269a 코어 점검: 네이버 3슬롯 설정(오프라인, 네트워크·LLM·발행 0건)."""
from datetime import datetime

from blog_auto import config, guard, slots

CFG = config.read_json(config.SCHEDULE_FILE)


def test_three_naver_slots_one_revenue():
    for s in ("naver_1030", "naver_1500", "naver_1930"):
        assert s in CFG["slots"]
    assert CFG["slots"]["naver_1930"]["affiliate"] is True
    assert not CFG["slots"]["naver_1030"]["affiliate"] and not CFG["slots"]["naver_1500"]["affiliate"]
    assert slots.daily_revenue_slots() == ["naver_1930"]
    assert CFG["slots"]["naver_1930"]["chars"] == [180, 260]
    assert CFG["slots"]["naver_1030"]["category_no"] == 11 and CFG["slots"]["naver_1930"]["category_no"] == 12


def test_active_from_1214_1030():
    for s in ("naver_1030", "naver_1500", "naver_1930"):
        assert CFG["slots"][s]["active_from"] == "2026-12-14T10:30"
    assert guard.check("naver_1500", datetime(2026, 12, 13, 15, 0), CFG, []) == "not_active"
    assert guard.check("naver_1030", datetime(2026, 12, 14, 10, 30), CFG, []) is None


def test_window_boundary():
    assert slots.in_window("naver_1930", datetime(2026, 12, 14, 19, 40), CFG)
    assert not slots.in_window("naver_1930", datetime(2026, 12, 14, 19, 41), CFG)
