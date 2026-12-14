"""#319 — 레이아웃 좌표·카드·로어서드·페이드 회귀 (GPU 0·네트워크 0)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from PIL import Image, ImageDraw  # noqa: E402

from stats_longform import layouts as lo  # noqa: E402
from studio.pipeline import cards, news_frame  # noqa: E402
from visual_sample_319 import L1, L5  # noqa: E402


def test_route_basic():
    assert lo.LAYOUTS_ON is False
    assert lo.route({"layout": "L5"}) == "L5"
    with pytest.raises(ValueError):
        lo.route({"layout": "L9"})


def test_route_auto():
    assert lo.route({"split": {}}) == "L3"
    assert lo.route({"card": {"kind": "kpi"}}) == "L5"
    assert lo.route({"card": {"kind": "headline"}}) == "L1"
    assert lo.route({"chart": {}}) == "chart"
    assert lo.route({}) == "L2"


def test_kpi_boxes():
    ks = [b for b in lo.boxes_for("L1", L1) if b["kind"] == "kpi"]
    assert len(ks) == 3 and ks[2]["box"][3] == 656 and 656 < lo.ZONES["pip"][1]


def test_check_boxes():
    assert lo.check_boxes(lo.boxes_for("L1", L1)) == []
    assert lo.check_boxes(lo.boxes_for("L5", L5)) == []
    assert lo.check_boxes([{"kind": "x", "name": "일부러", "box": [0, 0, 100, 100]}])


def test_fit_text():
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    t, s = cards.fit_text(d, "짧은 글", 900, 64, 44)
    assert 44 <= s <= 64
    long = "아주 긴 문장입니다 " * 4
    t, s = cards.fit_text(d, long, 600, 64, 44)
    assert 44 <= s <= 64 and t.endswith("…") and len(t) < len(long)


def test_forbidden_keys():
    for k in ("logo", "capture"):
        with pytest.raises(ValueError):
            cards.headline_card({**L1, k: "x"})


def test_big_number():
    assert cards.big_number(L5).size[0] <= 1500
    with pytest.raises(ValueError):
        cards.big_number({"value": "123456789"})


def test_lower_third():
    im = news_frame.lower_third(["엔저", "1,323조 엔"], "100엔에 816원")
    assert im.size == (1920, 1080)
    assert im.crop((0, 0, 1920, 984)).getchannel("A").getextrema() == (0, 0)


def test_script_texts_card():
    from ai_gateway.fact_check import script_texts
    r = " ".join(b for _, b in script_texts({"chapters": [{"id": "ch1", "scenes": [{"card": L1, "chips": ["엔저"]}]}]}))
    for w in ("엔화 19년 만에 최저", "816원", "이데일리 · 교도통신"):
        assert w in r


def test_story_rules():
    from stats_longform import script_builder as sb
    assert len(sb.STORY_RULES) == 4
    assert all(c in "".join(sb.STORY_RULES) for c in "①②③④")
    assert "④ 마무리 질문" in sb.SYSTEM


def test_fade_regression():
    from stats_longform.longform_render import fade_filter as f
    assert f(False, False, 3.6, 1, 5, on=False) == "fade=t=in:st=0:d=0.35,fade=t=out:st=3.25:d=0.35"
    assert f(True, True, 3.6, 1, 5, on=False) == "null"
    assert f(False, False, 3.6, 2, 5, on=True) == "null"
    assert f(False, False, 3.6, 0, 5, on=True) == "fade=t=in:st=0:d=0.25"
