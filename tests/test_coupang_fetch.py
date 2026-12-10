import pytest, json, pathlib
from pathlib import Path
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from studio.tools import coupang_fetch as cf

SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head>
<meta property="og:title" content="OG 삼다수 2L">
<meta property="og:image" content="https://image1.coupangcdn.com/image/og.jpg">
<meta property="product:price:amount" content="12000">
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "Product",
  "name": "제주 삼다수 2L 6개",
  "image": ["https://image1.coupangcdn.com/image/prod1.jpg", "https://image1.coupangcdn.com/image/prod2.jpg"],
  "brand": {"@type": "Brand", "name": "광동제약"},
  "offers": {
    "@type": "Offer",
    "price": "10800",
    "priceCurrency": "KRW",
    "seller": {"@type": "Organization", "name": "쿠팡본사"}
  },
  "aggregateRating": {
    "@type": "AggregateRating",
    "ratingValue": "4.8",
    "reviewCount": "500"
  }
}
</script>
</head>
<body>
<table>
  <tr><th>용량</th><td>2L</td></tr>
  <tr><th>수량</th><td>6개</td></tr>
</table>
<select>
  <option>단품</option>
  <option>2박스</option>
</select>
<img src="https://image2.coupangcdn.com/image/body1.jpg?q=80" />
<img src="//image2.coupangcdn.com/image/body2.png" />
<img src="https://othercdn.com/image/ignored.jpg" />
</body>
</html>
"""

def test_parse_price():
    assert cf.parse_price("12,900원") == 12900
    assert cf.parse_price("12900") == 12900
    assert cf.parse_price("1,290 원") == 1290
    assert cf.parse_price("0원") is None
    assert cf.parse_price("-100") is None

def test_parse_percent():
    assert cf.parse_percent("35%") == 35
    assert cf.parse_percent("3.5%") is None
    assert cf.parse_percent("할인 없음") is None

def test_normalize_url():
    u = "http://www.coupang.com/vp/products/123?utm_source=fb&itemId=456&sourceType=app&vendorItemId=789"
    norm = cf.normalize_url(u)
    assert norm.startswith("https://www.coupang.com/vp/products/123")
    assert "utm_source" not in norm
    assert "itemId=456" in norm
    assert "vendorItemId=789" in norm
    assert cf.normalize_url("https://example.com/a?b=1") == "https://example.com/a?b=1"

def test_is_coupang_url():
    assert cf.is_coupang_url("https://m.coupang.com/vp/products/1")
    assert cf.is_coupang_url("https://link.coupang.com/a/abc")
    assert cf.is_coupang_url("https://www.coupang.com")
    assert not cf.is_coupang_url("https://naver.com")

def test_product_ids_from_url():
    p1 = cf.product_ids_from_url("https://www.coupang.com/vp/products/12345?itemId=678&vendorItemId=901")
    assert p1 == {"product_id": "12345", "item_id": "678", "vendor_item_id": "901"}
    p2 = cf.product_ids_from_url("https://www.coupang.com/products/999?itemId=888")
    assert p2["product_id"] == "999" and p2["item_id"] == "888" and p2["vendor_item_id"] is None
    p3 = cf.product_ids_from_url("https://link.coupang.com/a/abcdef")
    assert p3 == {"product_id": None, "item_id": None, "vendor_item_id": None}

def test_parse_product_html_jsonld():
    d = cf.parse_product_html(SAMPLE_HTML, "https://www.coupang.com/vp/products/1")
    assert d["name"] == "제주 삼다수 2L 6개"
    assert d["brand"] == "광동제약"
    assert d["price"] == 10800
    assert d["currency"] == "KRW"
    assert d["seller"] == "쿠팡본사"
    assert d["rating"] == 4.8
    assert d["review_count"] == 500
    assert d["specs"] == {"용량": "2L", "수량": "6개"}
    assert d["options"] == ["단품", "2박스"]

def test_parse_product_html_graph():
    graph_html = """
    <script type="application/ld+json">
    {"@context": "https://schema.org", "@graph": [{"@type": "WebSite"}, {"@type": "Product", "name": "그래프상품", "offers": {"price": "5000"}}]}
    </script>
    """
    d = cf.parse_product_html(graph_html, "https://coupang.com")
    assert d["name"] == "그래프상품"
    assert d["price"] == 5000

def test_parse_product_html_og_and_heuristic():
    og_html = """
    <meta property="og:title" content="오지상품">
    <div>정상가 20,000원 판매가 15,000원 25% 할인</div>
    """
    d = cf.parse_product_html(og_html, "https://coupang.com")
    assert d["name"] == "오지상품"
    assert d["list_price"] == 20000
    assert d["price"] == 15000
    assert d["discount_percent"] == 25

def test_collect_image_urls():
    imgs = cf.collect_image_urls(SAMPLE_HTML, limit=10)
    assert "https://image1.coupangcdn.com/image/og.jpg" in imgs
    assert "https://image1.coupangcdn.com/image/prod1.jpg" in imgs
    assert "https://image2.coupangcdn.com/image/body1.jpg" in imgs
    assert "https://image2.coupangcdn.com/image/body2.png" in imgs
    assert not any("othercdn.com" in x for x in imgs)
    assert not any("?" in x for x in imgs)

def test_parse_llm_json():
    txt1 = '```json\n{"summary": "삼다수 물", "selling_points": ["시원함"], "specs": {}, "options": [], "category_guess": "음료"}\n```'
    r1 = cf.parse_llm_json(txt1)
    assert r1 is not None and r1["summary"] == "삼다수 물"
    txt2 = '잡담입니다 {"summary": "요약"} 감사합니다'
    assert cf.parse_llm_json(txt2)["summary"] == "요약"
    assert cf.parse_llm_json('{"foo": "bar"}') is None
    assert cf.parse_llm_json('["리스트"]') is None

def test_structure_with_fallback_gemini_429_to_ollama():
    c1 = lambda: {"ok": False, "text": "", "error": "429 Too Many Requests", "provider": "gemini", "elapsed_sec": 0.1}
    c2 = lambda: {"ok": True, "text": '{"summary": "정상요약"}', "error": None, "provider": "ollama:qwen3:14b", "elapsed_sec": 0.5}
    res = cf.structure_with_fallback({}, callers=[c1, c2])
    assert res["ok"] is True
    assert res["provider"] == "ollama:qwen3:14b"
    assert len(res["attempts"]) == 2
    assert res["data"]["summary"] == "정상요약"

def test_structure_with_fallback_gemini_success():
    c1 = lambda: {"ok": True, "text": '{"summary": "성공"}', "error": None, "provider": "gemini", "elapsed_sec": 0.1}
    called = []
    def c2():
        called.append(1)
        return {"ok": True, "text": "{}", "error": None, "provider": "ollama", "elapsed_sec": 0.1}
    res = cf.structure_with_fallback({}, callers=[c1, c2])
    assert res["ok"] is True
    assert res["provider"] == "gemini"
    assert len(res["attempts"]) == 1
    assert len(called) == 0

def test_structure_with_fallback_all_fail():
    c1 = lambda: {"ok": False, "text": "", "error": "fail1", "provider": "p1", "elapsed_sec": 0.1}
    c2 = lambda: {"ok": False, "text": "", "error": "fail2", "provider": "p2", "elapsed_sec": 0.1}
    res = cf.structure_with_fallback({}, callers=[c1, c2])
    assert res["ok"] is False
    assert res["data"] is None
    assert res["error"] is not None
    assert len(res["attempts"]) == 2

def test_structure_with_fallback_broken_json():
    c1 = lambda: {"ok": True, "text": "이것은 깨진 JSON 입니다", "error": None, "provider": "gemini", "elapsed_sec": 0.1}
    c2 = lambda: {"ok": True, "text": '{"summary": "복구됨"}', "error": None, "provider": "ollama:qwen3:14b", "elapsed_sec": 0.2}
    res = cf.structure_with_fallback({}, callers=[c1, c2])
    assert res["ok"] is True
    assert res["provider"] == "ollama:qwen3:14b"
    assert res["data"]["summary"] == "복구됨"
    assert len(res["attempts"]) == 2

def test_fetch_product_normal(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "_default_fetch_bytes", lambda u, t=20: b"\xff\xd8\xff\xe0fakejpeg")
    fetcher = lambda url, timeout=20: {"url": url, "html": SAMPLE_HTML, "status": 200}
    callers = [lambda: {"ok": True, "text": '{"summary": "테스트요약", "selling_points": ["맛있다"]}', "provider": "dummy", "elapsed_sec": 0.1}]
    out_dir = tmp_path / "prod1"
    res = cf.fetch_product("https://www.coupang.com/vp/products/123", out_dir, fetcher=fetcher, callers=callers)
    assert res["ok"] is True
    assert res["product_id"] == "123"
    assert res["name"] == "제주 삼다수 2L 6개"
    assert (out_dir / "product.json").exists()
    assert (out_dir / "images" / "01_main.jpg").exists()
    assert res["images"]["main"]["path"] == "images/01_main.jpg"

def test_fetch_product_partial_image_fail(tmp_path, monkeypatch):
    def fake_bytes(u, t=20):
        if "prod2" in u: raise RuntimeError("download err")
        return b"\xff\xd8fake"
    monkeypatch.setattr(cf, "_default_fetch_bytes", fake_bytes)
    fetcher = lambda url, timeout=20: {"url": url, "html": SAMPLE_HTML, "status": 200}
    callers = [lambda: {"ok": True, "text": '{"summary": "요약"}', "provider": "gemini", "elapsed_sec": 0.1}]
    out_dir = tmp_path / "prod2"
    res = cf.fetch_product("https://www.coupang.com/vp/products/123", out_dir, fetcher=fetcher, callers=callers)
    assert res["ok"] is True
    assert len(res["images"]["failed"]) > 0

def test_fetch_product_no_images(tmp_path):
    fetcher = lambda url, timeout=20: {"url": url, "html": SAMPLE_HTML, "status": 200}
    callers = [lambda: {"ok": True, "text": '{"summary": "요약"}', "provider": "gemini", "elapsed_sec": 0.1}]
    out_dir = tmp_path / "prod3"
    res = cf.fetch_product("https://www.coupang.com/vp/products/123", out_dir, fetcher=fetcher, callers=callers, images=False)
    assert res["ok"] is True
    assert not (out_dir / "images").exists()

def test_main_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "fetch_product", lambda u, out, **kw: {"ok": True, "name": "더미"})
    ret = cf.main(["https://www.coupang.com/vp/products/123", "--out", str(tmp_path), "--no-images"])
    assert ret == 0
    ret_invalid = cf.main(["https://invalid-site.com/foo"])
    assert ret_invalid == 2

# ── #165: 저장 HTML 모드 · headful · 폴더명 해시 ──
import re

DUMMY_CALLERS = [lambda: {"ok": True, "text": '{"summary": "요약"}', "provider": "dummy", "elapsed_sec": 0.1}]

def _sample_file(tmp_path, text=SAMPLE_HTML, encoding="utf-8"):
    p = tmp_path / "page.html"
    p.write_text(text, encoding=encoding)
    return p

def test_default_out_name():
    short = "https://link.coupang.com/a/abc123"
    a = cf.default_out_name(short)
    assert re.fullmatch(r"coupang_[0-9a-f]{8}", a) and a != "prod"
    assert cf.default_out_name(short) == a
    assert cf.default_out_name("https://link.coupang.com/a/zzz") != a
    assert cf.default_out_name(short, "123", "이름") == "이름"
    assert cf.default_out_name(short, "123") == "123"
    assert cf.default_out_name(short, "../../x") == a
    assert cf.default_out_name() == "coupang_unknown"

def test_default_out_name_html_bytes(tmp_path):
    assert re.fullmatch(r"coupang_[0-9a-f]{8}", cf.default_out_name(html_path=_sample_file(tmp_path)))

def test_canonical_url_from_html():
    og = '<meta property="og:url" content="https://www.coupang.com/vp/products/2">'
    canon = '<link href="https://www.coupang.com/vp/products/1?a=1&amp;b=2" rel="canonical">'
    assert cf.canonical_url_from_html(og + canon) == "https://www.coupang.com/vp/products/1?a=1&b=2"
    assert cf.canonical_url_from_html(og) == "https://www.coupang.com/vp/products/2"
    assert cf.canonical_url_from_html("<html></html>") is None
    assert cf.canonical_url_from_html('<link rel="canonical" href="/relative">') is None
    assert cf.canonical_url_from_html('<link rel="canonical" href="//www.coupang.com/vp/products/3">') == "https://www.coupang.com/vp/products/3"

def _run_from_html(tmp_path, **kw):
    out = tmp_path / "out"
    res = cf.fetch_product_from_html(_sample_file(tmp_path), out, callers=DUMMY_CALLERS, fetch_bytes=lambda u, t: b"\xff\xd8fake", **kw)
    return res, out

def test_fetch_product_from_html_e2e(tmp_path):
    res, out = _run_from_html(tmp_path)
    assert res["ok"] is True and res["mode"] == "html" and res["llm"]["ok"] is True
    assert res["name"] == "제주 삼다수 2L 6개"
    assert res["raw"]["source"] == "local_html"
    assert (out / "product.json").exists()
    assert (out / "images" / "01_main.jpg").exists()

def test_fetch_product_from_html_no_network(tmp_path, monkeypatch):
    def boom(*a, **k): raise AssertionError("network")
    for name in ("fetch_html", "fetch_html_browser", "resolve_short_link", "_default_fetch_bytes"):
        monkeypatch.setattr(cf, name, boom)
    res, _ = _run_from_html(tmp_path, url="https://link.coupang.com/a/abc123")
    assert res["ok"] is True and res["images"]["failed"] == []

def test_fetch_product_from_html_no_url(tmp_path):
    res, _ = _run_from_html(tmp_path, url=None)
    assert res["ok"] is True
    assert res["input_url"] is None and res["resolved_url"] is None

def test_fetch_product_from_html_unparsable(tmp_path):
    out = tmp_path / "out"
    res = cf.fetch_product_from_html(_sample_file(tmp_path, "<html><body>차단</body></html>", "cp949"), out, callers=DUMMY_CALLERS)
    assert res["ok"] is False and "unparsable" in res["error"]
    assert (out / "product.json").exists()
    missing = cf.fetch_product_from_html(tmp_path / "none.html", tmp_path / "out2")
    assert missing["ok"] is False and missing["error"]

def test_main_html_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "structure_with_fallback", lambda *a, **k: pytest.fail("LLM called"))
    p = _sample_file(tmp_path)
    out = tmp_path / "out"
    assert cf.main(["--html", str(p), "--out", str(out), "--no-images", "--no-llm"]) == 0
    data = json.loads((out / "product.json").read_text(encoding="utf-8"))
    assert data["llm"] == {"ok": False, "provider": "skipped", "attempts": []}
    assert data["summary"] is None and data["selling_points"] == []
    assert cf.main(["--html", str(tmp_path / "none.html")]) == 2
    assert cf.main([]) == 2

def test_headful_flag_plumbing(tmp_path, monkeypatch):
    seen = {}
    def fake(url, **kw):
        seen.update(kw)
        return SAMPLE_HTML
    monkeypatch.setattr(cf, "fetch_html_browser", fake)
    saved = tmp_path / "saved" / "page.html"
    cf.fetch_product("https://www.coupang.com/vp/products/123", tmp_path / "out", browser=True, headless=False,
                     images=False, callers=DUMMY_CALLERS, save_html=saved)
    assert seen["headless"] is False
    assert "삼다수" in saved.read_text(encoding="utf-8")

def test_main_default_out_name(monkeypatch):
    seen = {}
    def fake(url, out, **kw):
        seen.update(kw, out=out)
        return {"ok": True, "name": "더미"}
    monkeypatch.setattr(cf, "fetch_product", fake)
    url = "https://link.coupang.com/a/abc123"
    assert cf.main([url, "--no-images", "--headful", "--user-data-dir", "work/p"]) == 0
    assert seen["out"] == f"output/coupang/{cf.default_out_name(url)}"
    assert seen["browser"] is True and seen["headless"] is False
    assert cf._BROWSER_PROFILE == "work/p"
    cf._BROWSER_PROFILE = None

# ── #166: 갈라진 가격 태그 · 병합 · 메타 · 이미지 실패 ──
import urllib.error

SPLIT_PRICE = ('<span class="total-price"><strong>19,900</strong><span class="unit">원</span></span>'
               '<span class="origin-price">25,900<span class="unit">원</span></span>')
# 저장 HTML(9500067675) 상단 가격 상자를 클래스 이름 그대로 줄인 것
REAL_BOX = ('<div class="price-container twc-relative false price-container-v2"><div class="price-layout-container price-layout-normal">'
            '<div class="twc-pl-[6px] twc-font-bold twc-text-white">45%</div>'
            '<div class="twc-text-[22px] twc-font-bold twc-text-red-700">6,990원</div>'
            '<div class="twc-text-[14px] twc-line-through twc-text-bluegray-600">12,750원</div></div></div>')

def _ld_page(price, body, extra=None):
    prod = {"@type": "Product", "name": "실링기", "offers": {"price": str(price)}, **(extra or {})}
    return f'<script type="application/ld+json">{json.dumps(prod)}</script>{body}'

def _prices(d):
    return d["price"], d["list_price"], d["discount_percent"]

def test_price_split_tags_sale_wins():
    d = cf.parse_product_html('<meta property="og:title" content="분리">' + SPLIT_PRICE, "")
    assert (d["price"], d["list_price"]) == (19900, 25900)

def test_price_strikethrough_list():
    r = cf.parse_price_block('<del>25,900원</del><span class="sale-price">19,900</span>원')
    assert (r["price"], r["list_price"]) == (19900, 25900)

def test_price_swap_guard():
    r = cf.parse_price_block('<span class="sale-price">30,000</span><span class="origin-price">20,000</span>')
    assert (r["price"], r["list_price"]) == (20000, 30000)
    assert r["source"].endswith("+swapped")

def test_price_box_real_classes_ignores_recommendations():
    other = '<div class="recommend-item__price"><span class="origin-price">99,000원</span></div>'
    r = cf.parse_price_block(REAL_BOX + "x" * 2000 + other)
    assert _prices(r) == (6990, 12750, 45) and r["source"] == "price-box"

def test_jsonld_plus_body_list_and_discount():
    d = cf.parse_product_html(_ld_page(6990, "<div>정가 12,750원 <b>45%</b></div>"), "")
    assert _prices(d) == (6990, 12750, 45)

def test_jsonld_strikethrough_and_rating_count():
    extra = {"offers": {"price": "6990", "priceSpecification": {"price": "12750", "priceType": "https://schema.org/StrikethroughPrice"}},
             "aggregateRating": {"ratingValue": 4.4, "ratingCount": "230"}}
    d = cf.parse_product_html(_ld_page(6990, "", extra), "")
    assert _prices(d) == (6990, 12750, 45) and d["review_count"] == 230

def test_discount_derived():
    d = cf.parse_product_html(_ld_page(6990, "<div>정가 12,750원</div>"), "")
    assert d["discount_percent"] == 45

def test_ld_list_as_sale_fixed():
    d = cf.parse_product_html(_ld_page(25900, SPLIT_PRICE), "")
    assert (d["price"], d["list_price"], d["price_fixed"]) == (19900, 25900, "ld_list_as_price")

def test_price_conflict_kept_and_noise_not_merged():
    d = cf.parse_product_html(_ld_page(18000, SPLIT_PRICE), "")
    assert d["price"] == 18000 and d["price_conflict"] == [18000, 19900]
    noisy = cf.parse_product_html(_ld_page(6990, "<div>추천 52,200원 41,310원</div>"), "")
    assert _prices(noisy) == (6990, None, None)

def test_meta_bits_review_seller_brand():
    r = cf.parse_meta_bits('<a>상품평<!-- --> (<!-- -->1,234<!-- -->)</a><div>판매자 쿠팡(주)</div><table><tr><th>브랜드</th><td>퍼니홈</td></tr></table>')
    assert r == {"review_count": 1234, "seller": "쿠팡(주)", "brand": "퍼니홈"}

def test_meta_bits_real_markup():
    html = ('<a>판매자 가입</a><span class="rating-count-txt twc-text-[12px]">230 개 상품평</span>'
            '<div class="seller-info twc-py-[14px]"><div class="twc-flex">판매자:<a href="#">Coupang (Shanghai) Trading Co., Ltd.<div>x</div></a></div></div>'
            '<h4 class="brandshop-title">퍼니홈의&nbsp;다른 상품들</h4>')
    assert cf.parse_meta_bits(html) == {"review_count": 230, "seller": "Coupang (Shanghai) Trading Co., Ltd.", "brand": "퍼니홈"}
    assert cf.parse_meta_bits("<div>상품평 (1.2만)</div><a>판매자 상품 보러가기</a>") == {}

def test_image_failure_status(tmp_path, monkeypatch, capsys):
    def fail(url, timeout=20):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    monkeypatch.setattr(cf, "_default_fetch_bytes", fail)
    fetcher = lambda url, timeout=20: {"url": url, "html": SAMPLE_HTML}
    res = cf.fetch_product("https://www.coupang.com/vp/products/123", tmp_path, fetcher=fetcher, llm=False)
    assert res["images"]["failed"][0]["status"] == 404
    assert res["images"]["failed"][0]["error"] == "HTTP 404 Not Found"
    assert res["raw"]["image_failed"] >= 1
    saved = json.loads((tmp_path / "product.json").read_text(encoding="utf-8"))
    assert saved["images"]["failed"][0]["status"] == 404
    monkeypatch.setattr(cf, "fetch_product", lambda u, out, **kw: res)
    cf.main(["https://www.coupang.com/vp/products/123", "--out", str(tmp_path)])
    assert "[404 https://" in capsys.readouterr().out

def test_price_block_too_noisy():
    r = cf.parse_price_block(" ".join(f"{i},000원" for i in range(1, 26)))
    assert r["price"] is None and r["source"] == "too-noisy"
