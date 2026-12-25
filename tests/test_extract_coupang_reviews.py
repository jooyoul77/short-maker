import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import extract_coupang_reviews as x

HTML = ('<div id="sdpReview"><article><i class="bg-full-star"></i><i class="bg-full-star"></i>'
        '<div>2024.11.26</div><span translate="no">발이 따뜻해요<br>담요 덮으면 극락입니다.</span>'
        '<span>12명에게 도움이 됐어요</span></article>'
        '<article><i class="bg-full-star"></i><span translate="no">그냥 그래요 소음 있음 ㅎㅎ</span></article></div>')


def test_extract_and_rank():
    items = x.extract(HTML)
    assert len(items) == 2
    top = x.top_reviews(items, 1)[0]
    assert top["helpful"] == 12 and top["rating"] == 2 and "따뜻" in top["pro_keywords"]


def test_empty():
    assert x.extract("<html></html>") == []
