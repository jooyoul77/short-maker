"""블로그 발행 전 QA — 이미지·링크·태그 0개면 FAIL (224531676289 사고)."""
import naver_blog_poster as p


def test_empty_post_fails_with_reasons():
    errs = p.content_gate({"images_inserted": 0, "links": {"cards": 0, "text_only": 0}}, {"tags": [], "mode": "publish"})
    assert len(errs) == 3 and all("QA FAIL" in e for e in errs)


def test_good_post_passes():
    rep = {"images_inserted": 2, "links": {"cards": 1, "text_only": 0}}
    assert p.content_gate(rep, {"tags": ["a"], "mode": "publish"}) == []


def test_each_zero_fails_alone():
    ok = {"images_inserted": 1, "links": {"cards": 0, "text_only": 1}}
    assert any("이미지" in e for e in p.content_gate({**ok, "images_inserted": 0}, {"tags": ["a"]}))
    assert any("링크" in e for e in p.content_gate({**ok, "links": None}, {"tags": ["a"]}))
    assert any("태그" in e for e in p.content_gate(ok, {"tags": []}))


def test_safe_mode_skips_link_rule():
    assert p.content_gate({"images_inserted": 1, "links": {"cards": 0, "text_only": 0}}, {"tags": ["a"], "mode": "safe"}) == []
