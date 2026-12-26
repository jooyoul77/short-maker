"""approved_publish QA 가 요구하는 front matter `mode: safe` 를 poster 검증이 거부하지 않아야 한다."""
import naver_blog_poster as p


def _post(mode):
    return {"title": "t", "category": "", "body": "본문", "images": [], "tags": [], "mode": mode,
            "category_no": "", "base_dir": ".", "source": "x.md"}


def test_safe_mode_accepted():
    assert not any("mode" in e for e in p.validate_post(_post("safe")))


def test_unknown_mode_rejected():
    assert any("mode" in e for e in p.validate_post(_post("bogus")))
