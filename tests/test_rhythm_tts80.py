from ai_gateway.quality_gate import check_plan, check_scene_variety, check_shorts_order, check_still_duration
from ai_gateway.tts_numbers import split_tts_subtitle, to_spoken


def test_to_spoken():
    assert to_spoken("15만") == "십오만"
    assert to_spoken("3.5%") == "삼쩜오 퍼센트"
    assert to_spoken("2026년") == "이천이십육년"
    assert to_spoken("4억 9,700만 원") == "사억 구천칠백만 원"


def test_split():
    r = split_tts_subtitle("금리 3.5%")
    assert r["subtitle_text"] == "금리 3.5%" and r["tts_text"] == "금리 삼쩜오 퍼센트"


def test_still_limit():
    assert check_still_duration([1.0, 4.0]) == []
    assert check_still_duration([1.0, 4.5])


def test_order_still_fails():
    r = check_shorts_order({"cut_durations": [1.0, 5.0], "hook_text": "왜 3번?"})
    assert any("[정지]" in x for x in r["reasons"])


def test_variety_warn():
    items = [{"type": "bg", "variant": "a", "dur": 3}] * 3
    assert check_scene_variety(items)
    assert check_plan([{"type": "bg", "dur": 5}])["passes"] is False


def test_split_long_scenes():
    from stats_longform.longform_render import split_long_scenes
    plan = [{"type": "bg", "bg": "a", "weight": 1, "start": 0, "dur": 10.0},
            {"type": "chart", "chart": {}, "bg": None, "weight": 1, "start": 10, "dur": 9.0}]
    out = split_long_scenes(plan, "a")
    assert check_plan(out)["passes"]
    assert out[3]["type"] == "chart" and out[4]["type"] == "hold"   # #96: 컷어웨이 없으면 hold


def test_299_decimal_trailing_zero_dropped():
    from ai_gateway.tts_numbers import to_spoken
    assert to_spoken("1.50%") == "일쩜오 퍼센트"
    assert to_spoken("4.00%") == "사 퍼센트"
    assert to_spoken("4.00~4.25%") == "사~사쩜이오 퍼센트"
    assert to_spoken("1.50%", natural=True) == "일쩜오 퍼센트"          # #316: natural 소수도 붙여 읽기
