import json
import socket

import pytest

from studio.tools import blog_seo_gate as g

FB = {"banned_phrases": ["결론적으로", "완벽한"], "check_params": {}}


def _body(n_chars, h2=2, h3=1):
    heads = [f"## 소제목{i}" for i in range(h2)] + [f"### 세부{i}" for i in range(h3)]
    para = "가" * max(0, n_chars)
    return "\n\n".join(heads) + "\n\n" + para


def _codes(r, sev):
    return {v["code"] for v in r[sev]}


def test_parse_markdown_structure():
    st = g.parse_markdown_structure("# 일\n\n## 이\n\n### 삼\n\n본문입니다\n\n| a | b |\n\n![x](y)")
    assert (len(st["h1"]), len(st["h2"]), len(st["h3"])) == (1, 1, 1)
    assert st["paragraphs"] == ["본문입니다"] and st["chars"] == 5


def test_b01_length_boundaries():
    d = lambda n: {"title": "t", "body_markdown": _body(n)}
    assert "SEO-B01" in _codes(g.check_article(d(1299), "blogger_0800", fb=FB), "block")
    r = g.check_article(d(1300), "blogger_0800", fb=FB)
    assert "SEO-B01" not in _codes(r, "block") and "SEO-B01" not in _codes(r, "warn")
    assert "SEO-B01" in _codes(g.check_article(d(2001), "blogger_0800", fb=FB), "warn")


def test_b02_headings():
    r = g.check_article({"title": "t", "body_markdown": _body(1400, h2=0, h3=3)}, "blogger_0800", fb=FB)
    assert "SEO-B02" in _codes(r, "block") and "SEO-B02" in _codes(r, "warn")
    r = g.check_article({"title": "t", "body_markdown": _body(1400, h2=1, h3=2)}, "blogger_0800", fb=FB)
    assert "SEO-B02" not in _codes(r, "block")


def test_jsonld_and_faq_roundtrip():
    d = {"title": "환율 이야기", "body_markdown": "첫 문단", "table_rows": [["지표", "값"], ["환율", "1,300원"]]}
    faq = g.build_faq(d)
    assert len(faq) == 2 and not any(ch.isdigit() for f in faq for ch in f["a"])
    ld = g.build_jsonld(d, home=g.HOME, date="2026-12-16", faq=faq)
    back = json.loads(json.dumps(ld, ensure_ascii=False))
    art = next(n for n in back["@graph"] if n["@type"] == "Article")
    for k in ("headline", "datePublished", "dateModified", "mainEntityOfPage"):
        assert art[k]
    assert art["author"]["name"] and art["publisher"]["name"]
    assert len(next(n for n in back["@graph"] if n["@type"] == "FAQPage")["mainEntity"]) == 2
    assert len(g.build_faq({"title": "x", "faq": [{"q": "a?", "a": "b"}]})) == 2


def _html(ld=True, links=2):
    d = {"title": "t", "body_markdown": "x"}
    s = "<div class='post-body'><h2>소제목</h2><p>본문</p>"
    s += "".join(f"<a href='https://infra-tech-kr.blogspot.com/2026/12/p{i}.html'>지난</a>" for i in range(links))
    s += "<img src='u' alt='지표 그래프'></div>"
    if ld:
        faq = g.build_faq(d)
        s += '<script type="application/ld+json">' + json.dumps(g.build_jsonld(d, home=g.HOME, date="2026-12-16", faq=faq), ensure_ascii=False) + "</script>"
    return s


def test_b04_jsonld():
    base = {"title": "t", "body_markdown": _body(1400)}
    assert "SEO-B04" in _codes(g.check_article(base, "blogger_0800", html_text=_html(ld=False), prev_posts=[{"url": "u"}], fb=FB), "block")
    assert "SEO-B04" not in _codes(g.check_article(base, "blogger_0800", html_text=_html(), prev_posts=[{"url": "u"}], fb=FB), "block")


def test_b05_internal_links():
    base = {"title": "t", "body_markdown": _body(1400)}
    prev = [{"url": "u", "title": "t", "published": "2026-12-15"}]
    assert "SEO-B05" not in _codes(g.check_article(base, "blogger_0800", html_text=_html(links=2), prev_posts=prev, fb=FB), "block")
    assert "SEO-B05" in _codes(g.check_article(base, "blogger_0800", html_text=_html(links=0), prev_posts=prev, fb=FB), "block")
    r = g.check_article(base, "blogger_0800", html_text=_html(links=0), prev_posts=None, fb=FB)
    assert "SEO-B05" in _codes(r, "warn") and "SEO-B05" not in _codes(r, "block")


def test_n01_banned_and_anti_ai(monkeypatch):
    from ai_gateway import anti_ai_check
    monkeypatch.setattr(anti_ai_check, "check", lambda *a, **k: {"issues": []})
    d = {"title": "t", "body_markdown": "결론적으로 좋아요.", "table_rows": [["a"], ["b"]]}
    assert "SEO-N01" in _codes(g.check_article(d, "naver_1030", fb=FB), "block")
    monkeypatch.setattr(anti_ai_check, "check", lambda *a, **k: {"issues": [{}, {}, {}]})
    d["body_markdown"] = "좋아요."
    r = g.check_article(d, "naver_1030", fb=FB)
    assert "SEO-N01" in _codes(r, "warn") and "SEO-N01" not in _codes(r, "block")


def test_n02_table_or_checklist():
    chk = "\n".join(["- [ ] 하나", "- [ ] 둘", "- [ ] 셋"])
    assert "SEO-N02" not in _codes(g.check_article({"title": "t", "body_markdown": chk}, "naver_1030", fb=FB), "block")
    assert "SEO-N02" in _codes(g.check_article({"title": "t", "body_markdown": "본문"}, "naver_1030", fb=FB), "block")


FULL = ("가습기가 없으면 아침마다 목이 따갑고 불편해요.\n\n왜 그런가 하면 실내 습도가 30% 아래로 떨어지기 때문이에요.\n\n"
        "초음파식과 가열식은 차이가 커서 비교해 보면 좋아요.\n\n오늘 저녁에 용량부터 체크해 보세요.\n\n다만 물때 관리는 좀 아쉬워요.")


def test_n03_five_stages():
    base = {"title": "t", "body_markdown": FULL, "table_rows": []}
    r = g.check_article(base, "naver_1030", fb=FB)
    assert "SEO-N03" not in _codes(r, "block") and "SEO-N03" not in _codes(r, "warn"), r["metrics"]
    two = FULL.replace("비교해 보면 좋아요", "봐요").replace("차이가 커서", "달라서").replace("다만 물때 관리는 좀 아쉬워요", "관리가 쉬워요")
    assert "SEO-N03" in _codes(g.check_article({"title": "t", "body_markdown": two, "table_rows": []}, "naver_1030", fb=FB), "block")
    short = {"title": "t", "body_markdown": "청소기가 없으면 불편해요.\n\n다만 소음은 아쉬워요. 링크는 아래에 있어요 https://link.coupang.com/a/x",
             "table_rows": [["a", "b"], ["c", "d"]]}
    assert "SEO-N03" not in _codes(g.check_article(short, "naver_1930", fb=FB), "block")


def test_score_and_gate_consistent():
    vs = [{"severity": "block"}, {"severity": "block"}, {"severity": "warn"}]
    assert g.score_of(vs) == 65 and g.score_of([{"severity": "block"}] * 9) == 0
    r = g.gate({"title": "t", "body_markdown": "짧다"}, "blogger_0800", fb=FB)
    assert r["pass"] is False and r["score"] == g.score_of(r["block"] + r["warn"])


def test_fetch_recent_posts_injected():
    data = {"feed": {"entry": [
        {"title": {"$t": "옛"}, "published": {"$t": "2026-12-01T00:00:00"}, "link": [{"rel": "alternate", "href": "https://x/old"}]},
        {"title": {"$t": "새"}, "published": {"$t": "2026-12-15T00:00:00"}, "link": [{"rel": "self", "href": "s"}, {"rel": "alternate", "href": "https://x/new"}]}]}}
    posts = g.fetch_recent_posts(lambda url: data, limit=1)
    assert posts == [{"url": "https://x/new", "title": "새", "published": "2026-12-15"}]


def test_selftest_no_socket(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("socket opened")
    monkeypatch.setattr(socket, "socket", boom)
    assert g.main(["--selftest"]) == 0
