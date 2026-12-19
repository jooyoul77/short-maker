"""실수집 어댑터: 목업 HTTP 로 오프라인 검증(네트워크 없음)."""
import json

import pytest

from sm.artifacts import pipeline as p
from sm.cli import main as cli
from sm.collectors import blog_ranker as br
from sm.collectors import product_research as pr
from sm.collectors import web_fetch as wf

BODY = "본문문장입니다 " * 30
POST = ("<html><head><title>무선청소기 {n}번 후기</title></head><body><h2>스펙 비교</h2><p>" + BODY + "</p>"
        "<table><tr><td>a</td></tr></table><img src=a><img src=b><h2>단점</h2><h3>소음 주의</h3><script>var x=1</script></body></html>")
SEARCH = "".join(f'<a href="https://blog.naver.com/user{n}/22000000{n:02d}">t</a>' for n in range(1, 13)) + '<a href="https://search.naver.com/x">no</a>'
DANAWA = ('<div><a href="https://prod.danawa.com/info/?pcode=111"><img src=x></a><p><a href="https://prod.danawa.com/info/?pcode=111">미니 무선 청소기 X1</a></p>'
          '<div class="x">흡입력 : 12000Pa / 무게 : 1.2kg / 사용시간 : 40분</div><span>닫기</span>'
          '<a href="u"><span>59,800원</span></a></div><a href="https://prod.danawa.com/info/?pcode=222"><img></a><span>10,000원</span>')
SNIP = "".join(f'<a class="ab fds-ugc-ellipsis2" href="https://blog.naver.com/u/22000000{i}">소음이 좀 시끄러운 게 아쉬워요 {i}번째 후기 한 줄 </a>' for i in range(3)) + \
       '<a class="fds-ugc-ellipsis2" href="x">흡입력 좋고 가벼워서 만족합니다 정말로요</a>'
YT = '<script>var ytInitialData = ' + json.dumps({"a": [{"videoRenderer": {"title": {"runs": [{"text": "청소기 모르면 손해"}]},
      "viewCountText": {"simpleText": "조회수 1.2만회"}}}]}) + ';</script>'


def mock(routes, calls=None):
    def opener(url, timeout):
        if calls is not None:
            calls.append(url)
        for k, v in routes.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v if isinstance(v, tuple) else (200, v)
        return 404, ""
    return opener


def http(routes, calls=None, **kw):
    return wf.Http(mock(routes, calls), sleep=lambda s: None, **kw)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_RAW_ROOT", str(tmp_path / "raw"))
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    monkeypatch.setenv("SM_ENV", "test")
    return tmp_path


def test_extract_blog_urls_normalizes_and_dedups():
    urls = wf.extract_blog_urls(SEARCH + SEARCH, 10)
    assert len(urls) == 10 and urls[0] == "https://m.blog.naver.com/user1/2200000001"
    assert wf.extract_blog_urls('<a href="/url?q=https://a.tistory.com/12&sa=U">x</a>') == ["https://a.tistory.com/12"]


def test_structure_has_no_body():
    s = wf.html_to_structure_md(POST.format(n=1))
    a = br.analyze_post({"rank": 1, **s})
    assert a["h2"] == ["스펙 비교", "단점"] and a["h3"] == ["소음 주의"] and a["images"] == 2 and a["tables"] == 1
    assert a["chars"] >= 200 and "본문문장" not in json.dumps(a, ensure_ascii=False)


def test_blog_fetch_top10_and_rate_limit():
    routes = {"search.naver.com": SEARCH, "m.blog.naver.com": POST.format(n=1)}
    sleeps, t = [], [0.0]
    h = wf.Http(mock(routes), sleep=sleeps.append, clock=lambda: t[0], min_interval=1.5)
    out = wf.blog_fetch("무선청소기", h)
    assert out["engine"] == "naver" and len(out["posts"]) == 10 and len(sleeps) >= 9 and all(s > 0 for s in sleeps)


def test_blog_fetch_falls_back_to_google_then_warns():
    out = wf.blog_fetch("k", http({"search.naver.com": (403, ""), "google.com": '<a href="/url?q=https://a.tistory.com/9">x</a>',
                                    "tistory.com": POST.format(n=2)}))
    assert out["engine"] == "google" and len(out["posts"]) == 1 and any("HTTP 403" in w for w in out["warnings"])


def test_blog_fetch_all_blocked_explicit_warning():
    out = wf.blog_fetch("k", http({"search.naver.com": (429, ""), "google.com": "<html>unusual traffic captcha</html>"}))
    assert out["posts"] == [] and len(out["warnings"]) >= 2


def test_http_timeout_is_warning_not_exception():
    h = http({"x.com": TimeoutError()})
    assert h.get("https://x.com/a") is None and "TimeoutError" in h.warnings[0]
    assert h.get("file:///etc/passwd") is None


def test_product_fetch_parses_all_sources():
    calls = []
    out = wf.product_fetch("미니 무선 청소기 X1", http({"danawa": DANAWA, "blog.all": SNIP, "youtube.com": YT}, calls), analyzer=lambda v: v)
    assert out["prices"][0]["price"] == 59800 and out["specs"]["흡입력"] == "12000Pa"
    assert out["competitor_videos"][0]["views"] == 12000 and len(out["reviews"]) == 2  # 중복 후기 3건은 1건으로
    assert sum("youtube.com" in c for c in calls) == 2  # 일반 + 쇼츠


def test_product_fetch_link_uses_jsonld():
    ld = '<script type="application/ld+json">{"@type":"Product","name":"X1","offers":{"price":"61000"}}</script>'
    out = wf.product_fetch("https://shop.test/p/1", http({"shop.test": ld, "danawa": DANAWA}))
    assert out["name"] == "X1" and {"입력링크", "다나와"} == {x["shop"] for x in out["prices"]}


def test_product_blocked_returns_no_empty_keys():
    out = wf.product_fetch("x", http({"danawa": (403, ""), "search.naver": (403, ""), "youtube": (429, "")}))
    assert "prices" not in out and "reviews" not in out and len(out["warnings"]) == 4


def test_parse_views():
    assert wf.parse_views("조회수 1.2만회") == 12000 and wf.parse_views("조회수 3,400회") == 3400 and wf.parse_views("") == 0


def test_product_ingest_live_records_warnings(env):
    h = http({"danawa": DANAWA, "blog.all": SNIP, "youtube.com": YT})
    f = pr.ingest("p1", {}, lambda _: wf.product_fetch("미니 무선 청소기 X1", h, analyzer=lambda v: v))
    d = json.loads(f.read_text(encoding="utf-8"))
    assert f.name == "product_p1.json" and d["price_min"] == 59800 and d["reviews"]["cons"] and d["warnings"] == []


def test_product_ingest_blocked_fails_with_warnings(env):
    h = http({"danawa": (403, ""), "search.naver": (403, ""), "youtube": (403, "")})
    with pytest.raises(ValueError, match="수집경고"):
        pr.ingest("p2", {}, lambda _: wf.product_fetch("x", h))
    assert not (env / "raw" / "product_p2.json").exists()


def test_prep_e2e_live_mock(env, monkeypatch):
    routes = {"danawa": DANAWA, "blog.all": SNIP + SEARCH, "youtube.com": YT, "m.blog.naver.com": POST.format(n=1)}
    monkeypatch.setattr(wf, "default_opener", mock(routes))
    monkeypatch.setattr(wf, "MIN_INTERVAL", 0)
    monkeypatch.setattr(wf.time, "sleep", lambda s: None)
    assert cli.main(["product-prep", "e2e", "--keyword", "미니 무선 청소기 X1", "--live"]) == 0
    assert cli.main(["blog-prep", "e2e", "--keyword", "미니 무선 청소기 X1", "--live"]) == 0
    raw = json.loads((env / "raw" / "blog_bench_e2e.json").read_text(encoding="utf-8"))
    assert len(raw["posts"]) == 10 and raw["posts"][0]["url"].startswith("https://m.blog.naver.com/")
    assert "markdown" not in raw["posts"][0] and "본문문장" not in json.dumps(raw, ensure_ascii=False)


# ───────── 키워드 매칭·후기 정제·영상 3축 (short_27 재테스트에서 추가) ─────────
def _card(pc, name, specs):
    return (f'<a href="https://prod.danawa.com/info/?pcode={pc}">{name}</a><div>' + " / ".join(f"{k} : {v}" for k, v in specs.items())
            + f'</div><span>{pc}0,000원</span>')


def test_pick_card_requires_keyword_tokens_and_specs():
    html = _card(1, "WK-9201 전기매트", {"소비전력": "300W", "크기": "100x200"}) + _card(2, "워셔블 카본 매트 소형", {"소재": "카본", "세탁": "가능"})
    assert wf.parse_danawa(html, "워셔블 카본매트")["name"].startswith("워셔블 카본")
    assert wf.parse_danawa(html, "워셔블 카본매트")["specs"]["소재"] == "카본"
    w: list = []
    assert wf.pick_card(wf.parse_danawa_cards(_card(1, "WK-9201 전기매트", {"a": "1", "b": "2"})), "워셔블 카본매트", w) == {} and w


def test_pick_card_rejects_thin_specs():
    w: list = []
    assert wf.pick_card(wf.parse_danawa_cards(_card(1, "워셔블 카본매트", {"a": "1"})), "워셔블 카본매트", w) == {} and "스펙" in w[0]


def test_clean_review_sentences_drops_fragments():
    t = "를 열어서 확인해 보니 좋았다. 소음이 좀 시끄러운 게 아쉬워요. 그래서 다음에는 다른 걸 고르려고..."
    assert wf.clean_review_sentences(t) == ["소음이 좀 시끄러운 게 아쉬워요"]
    assert wf.dedupe_sentences(["소음이 좀 시끄러운 게 아쉬워요", "소음이 좀 시끄러운 게 아쉬워요 정말"]) == ["소음이 좀 시끄러운 게 아쉬워요"]


def test_parse_youtube_has_id_and_duration():
    y = 'var ytInitialData = ' + json.dumps({"a": [{"videoRenderer": {"videoId": "abc", "lengthText": {"simpleText": "0:45"}, "title": {"runs": [{"text": "t"}]},
                                                    "viewCountText": {"simpleText": "10만회"}}}]}) + ';'
    v = wf.parse_youtube(y)[0]
    assert v["video_id"] == "abc" and v["duration"] == 45


def test_video_axes_summary_and_brief_reflects_it():
    from sm.analyzers import video_axes as va
    from sm.engines import product_brief as pb
    st = {"title": "3분 컷", "duration": 40, "cuts": 20, "avg_cut_sec": 2.0, "first_cut_sec": 1.0, "aspect_vertical": True, "caption_cps": 8.0}
    ax = va.axes_from_stats(st)
    assert ax["hook"] == 1.0 and 0 < ax["pacing"] < 1 and ax["packaging"] == 1.0
    vids = va.analyze_top([{"video_id": "x", "duration": 40, "title": "3분 컷", "views": 1}], measure_fn=lambda v, w: {"stats": st, "axes": ax})
    raw = {"id": "p", "name": "워셔블 카본매트", "specs": {"a": "1"}, "price_min": 10000, "reviews": {"cons": ["소음이 커서 아쉬워요"], "safety": []},
           "competitor_videos": vids}
    b = pb.build(raw, {"candidates": [{"type": "number", "examples": ["3분 컷"]}]})
    assert b["video_style"]["avg_cut_sec"] == 2.0 and b["slots"][2]["cuts"] == 8 and "평균 컷 2.0초" in b["slots"][1]["note"]
