import re
from studio.charts.echarts_v2 import ORDER, SPECS, frame_html, BANNED, P

def test_five_and_source():
    assert len(ORDER) == 5
    for k in ORDER:
        s = SPECS[k]()
        assert s["src"].startswith("출처:") and s["tag"] and s["head"] and s["sub"]

def test_no_fake_ratio_and_palette():
    import json
    for k in ORDER:
        blob = json.dumps(SPECS[k](), ensure_ascii=False)
        assert not re.search(r"60%|25%|15%", blob)
        assert not (set(c.upper() for c in re.findall(r"#[0-9A-Fa-f]{6}", blob)) & BANNED)

def test_treemap_flagged_example():
    assert "실측 비중 아님" in SPECS["treemap"]()["sub"]

def test_timeline_dates():
    h = str(SPECS["timeline"]()["opt"])
    for t in ("12/20", "12/22", "12/31", "D+150", "오늘"):
        assert t in h
