"""#325 — L1 칩 카드 안 정리·중복 가드, L5 수치 라벨, 프리뷰 컷 표 (GPU 0·네트워크 0)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from stats_longform import layouts as lo  # noqa: E402
from studio.pipeline import cards, news_frame  # noqa: E402
from visual_sample_319 import L1, L5  # noqa: E402


def test_l1_chips_inside_card():
    assert lo.COORDS["L1"]["chips"] == (96, 600, 1124, 652)
    c, k = lo.COORDS["L1"]["card"], lo.COORDS["L1"]["chips"]
    assert c[0] <= k[0] and c[1] <= k[1] and k[2] <= c[2] and k[3] <= c[3]


def test_headline_card_size_fixed():
    assert cards.headline_card(L1).size == (1100, 660)


def test_split_chips():
    assert cards.split_chips(["엔저", "31년 만"], ["31년 만", "17~18일"]) == (["엔저"], ["31년 만"])
    assert cards.split_chips([" 1,323조  엔 "], ["1,323조엔"]) == ([], [" 1,323조  엔 "])
    assert cards.split_chips([], []) == ([], [])


def test_l5_spark_and_boxes():
    assert lo.COORDS["L5"]["spark"] == (760, 700, 1360, 880)
    assert lo.check_boxes(lo.boxes_for("L5", L5)) == []
    assert lo.check_boxes(lo.boxes_for("L1", L1)) == []


def test_spark_value_labels():
    im = cards.spark_bars([816.28, 822.26], ["12/7", "12/11"])
    assert im.size == (600, 180)
    assert im.crop((0, 0, 600, 34)).getbbox() is not None
    im2 = cards.spark_bars([1.25, 1.5], ["a", "b"], value_labels=["1.25%", "1.50%"])
    im3 = cards.spark_bars([1.25, 1.5], ["a", "b"])
    assert im2.tobytes() != im3.tobytes()
    assert f"{1.5:,.2f}" == "1.50"


def test_compose_frame_info():
    assert news_frame.compose_frame("L1", L1, {"chips": ["엔저", "17~18일"]}).info["dropped_chips"] == ["엔저"]
    assert news_frame.compose_frame("L5", L5, {"chips": ["원·엔"]}).info["layout"] == "L5"


def test_preview_cuts():
    from preview_319_layouts_30s import CUTS
    assert len(CUTS) == 10
    assert sum(c["dur"] for c in CUTS) == 30.0
    assert all(c["layout"] in ("L1", "L5") for c in CUTS)
