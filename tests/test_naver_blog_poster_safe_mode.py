"""approved_publish QA 가 요구하는 front matter `mode: safe` 를 poster 검증이 거부하지 않아야 한다."""
import naver_blog_poster as p


def _post(mode):
    return {"title": "t", "category": "", "body": "본문", "images": [], "tags": [], "mode": mode,
            "category_no": "", "base_dir": ".", "source": "x.md"}


def test_safe_mode_accepted():
    assert not any("mode" in e for e in p.validate_post(_post("safe")))


def test_normal_mode_accepted():
    assert not any("mode" in e for e in p.validate_post(_post("normal")))


def test_inline_comment_stripped_in_front_matter():
    meta, _ = p._parse_front_matter("---\nmode: normal   # 설명\nimages:\n  - a.png  # 주석\ntitle: 제목 #1\n---\n본문")
    assert meta["mode"] == "normal" and meta["images"] == ["a.png"] and meta["title"] == "제목 #1"


def test_safe_mode_allows_zero_coupang_link():
    blocks = [("image", "a.png"), ("text", "본문")]
    base = {"tags": ["a"], "category": "c"}
    assert p.asset_errors({**base, "mode": "safe"}, blocks) == []
    assert any("쿠팡" in e for e in p.asset_errors({**base, "mode": "normal"}, blocks))
    assert p.content_gate({"images_inserted": 1, "links": {}}, {**base, "mode": "safe"}) == []
    assert p.content_gate({"images_inserted": 1, "links": {}}, {**base, "mode": "normal"})


def test_unknown_mode_rejected():
    assert any("mode" in e for e in p.validate_post(_post("bogus")))
