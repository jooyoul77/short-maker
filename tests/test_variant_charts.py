import re
import xml.dom.minidom as md
import pytest
from studio.charts import (CHARTS, PALETTE, cliff_line, impact_treemap, pressure_ring,
                           timeline_pin, waterfall_drop, check_no_repeat, render_svg)

SAMPLES = {
    "cliff_line": dict(values=[100, 104, 108, 96, 90, 86], label="SOX", end_text="-4.57%"),
    "pressure_ring": dict(ratio=1.0, center_text="331:0", caption="만장일치"),
    "waterfall_drop": dict(start=102.4, end=92.2),
    "impact_treemap": dict(items=[("삼성·SK", 60), ("기름값", 25), ("이자", 15)]),
    "timeline_pin": dict(events=["관세", "보복"], deadline_label="D+150"),
}

def test_five_registered():
    assert set(CHARTS) == set(SAMPLES)

@pytest.mark.parametrize("k", SAMPLES)
def test_valid_svg_and_palette(k):
    svg = render_svg(k, **SAMPLES[k])
    md.parseString(svg)
    for c in set(re.findall(r"#[0-9A-Fa-f]{6}", svg)):
        assert c.upper() in {v.upper() for v in PALETTE.values()} | {"#FFFFFF"}

def test_key_text():
    assert "-4.57%" in cliff_line(**SAMPLES["cliff_line"])
    assert "331:0" in pressure_ring(**SAMPLES["pressure_ring"])
    assert "-10.2p" in waterfall_drop(**SAMPLES["waterfall_drop"])
    assert "60%" in impact_treemap(**SAMPLES["impact_treemap"])
    assert "D+150" in timeline_pin(**SAMPLES["timeline_pin"])

def test_ring_clamp():
    assert "NaN" not in pressure_ring(5, "x")

def test_no_repeat():
    assert check_no_repeat(["cliff_line", "pressure_ring", "cliff_line"]) == []
    assert check_no_repeat(["cliff_line", "cliff_line"]) == [1]

def test_bad_input():
    with pytest.raises(ValueError):
        cliff_line([1, 2], "a", "b")
    with pytest.raises(KeyError):
        render_svg("nope")
