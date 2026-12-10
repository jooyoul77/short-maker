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
