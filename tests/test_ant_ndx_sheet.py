import importlib.util
import json
from pathlib import Path

R = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sheet", R / "scripts/make_ant_ndx_sheet.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
D = R / "docs/reports/sian_ant_ndx_v5_20261221"


def test_scene_html():
    data = json.loads((D / "data.json").read_text(encoding="utf-8"))
    for i in range(6):
        h = m.scene_html(i, "테스트 자막 %d" % i, data, "/*echarts*/", "data:image/jpeg;base64,AA")
        assert "테스트 자막 %d" % i in h and "투자 권유가 아닙니다" in h
    h = m.scene_html(2, "x", data, "/*echarts*/", "")
    assert "2021-01-26" in h and "고점" in h and "markLine" in h
    assert "2026-08-05" in m.scene_html(3, "x", data, "/*echarts*/", "")
