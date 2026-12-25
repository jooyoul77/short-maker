import sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import product_review_collector as c


def _html(n):
    arts = "".join(f'<article><i class="bg-full-star"></i><span translate="no">따뜻하고 편해요 후기{i} 3초 꾹 누르면 켜져요</span>'
                   f'<span>{i}명에게 도움이 됐어요</span></article>' for i in range(n))
    return f'<div id="sdpReview">{arts}</div>'


def test_cap_50_and_help_order(tmp_path):
    p = tmp_path / "a.html"
    p.write_text(_html(70), encoding="utf-8")
    r = c.collect([p])
    assert len(r) == 50 and r[0]["helpful"] == 69 and "photo_count" not in r[0]


def test_blocked(tmp_path):
    p = tmp_path / "b.html"
    p.write_text("<html>자동입력 방지 captcha</html>", encoding="utf-8")
    with pytest.raises(c.Blocked):
        c.collect([p])


def test_delay_between_pages(tmp_path):
    ps = []
    for i in range(2):
        p = tmp_path / f"{i}.html"
        p.write_text(_html(2).replace("후기", f"p{i}"), encoding="utf-8")
        ps.append(p)
    waits = []
    c.collect(ps, delay=2.5, sleep=waits.append)
    assert waits == [2.5]


def test_compress_strips_negatives_and_limits():
    revs = [{"rating": 5, "helpful": 3, "text": "좋아요", "key_sentences": []}]
    fake = lambda p: {"shorts_pros": {"top3": ["발이 따뜻해요", "소음이 좀 있어요", "가벼워요", "편해요"],
                                       "buyer_phrases": ["극락이에요"], "hidden_tips": ["3초 꾹"]},
                      "faq_hooks": ["a", "b", "c", "d"]}
    out = c.compress(revs, llm=fake)
    assert "소음이 좀 있어요" not in out["shorts_pros"]["top3"] and len(out["shorts_pros"]["top3"]) == 3
    assert len(out["faq_hooks"]) == 3 and out["blog_notes"]["tier_compare_basis"]


def test_llm_failure_falls_back():
    def boom(p): raise RuntimeError("down")
    out = c.compress([{"rating": 5, "helpful": 1, "text": "따뜻", "key_sentences": ["정말 따뜻해요 좋아요"]}], llm=boom)
    assert out["engine"] == "fallback" and "llm_error" in out
