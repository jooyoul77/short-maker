# tests/test_droidpod_coupang_check.py
import pytest
from tools.droidpod_coupang_check import parse_product_url, is_safe_short_url, check_link

def test_parse_product_url_valid():
    url = "https://www.coupang.com/vp/products/8602931001?itemId=21456789&vendorItemId=123"
    res = parse_product_url(url)
    assert res == {"product_id": "8602931001", "item_id": "21456789"}

def test_parse_product_url_no_item():
    url = "https://coupang.com/vp/products/123456"
    res = parse_product_url(url)
    assert res == {"product_id": "123456", "item_id": None}

def test_parse_product_url_invalid():
    assert parse_product_url("https://www.naver.com") is None
    assert parse_product_url("https://www.coupang.com/np/search?q=test") is None
    assert parse_product_url("https://www.coupang.com/vp/products/abc") is None

def test_is_safe_short_url():
    # 정상 케이스
    assert is_safe_short_url("https://link.coupang.com/a/bC123") is True
    assert is_safe_short_url("https://link.coupang.com/a/bC123?subId=1") is True
    
    # 거부 케이스 (주입 시도, 다른 도메인, http 등)
    assert is_safe_short_url("http://link.coupang.com/a/bC123") is False
    assert is_safe_short_url("https://link.coupang.com/a/bC123;rm -rf") is False
    assert is_safe_short_url('https://link.coupang.com/a/bC123"script') is False
    assert is_safe_short_url("https://evil.com/a/bC123") is False
    assert is_safe_short_url("https://link.coupang.com/a/ bC123") is False
    assert is_safe_short_url(None) is False

def test_check_link_unsafe():
    res = check_link("https://link.coupang.com/a/123;injection", expected_product_id="8602931001")
    assert res["ok"] is False
    assert res["error"] == "unsafe_url"

def test_check_link_success_matched():
    def mock_call(code):
        return {
            "url": "https://www.coupang.com/vp/products/8602931001?itemId=9999",
            "title": "쿠팡 상품 페이지"
        }
    
    res = check_link("https://link.coupang.com/a/abc12", expected_product_id="8602931001", call=mock_call)
    assert res["ok"] is True
    assert res["product_id"] == "8602931001"
    assert res["item_id"] == "9999"
    assert res["matched"] is True
    assert res["final_url"] == "https://www.coupang.com/vp/products/8602931001"
    assert res["error"] is None

def test_check_link_mismatched():
    def mock_call(code):
        return {
            "url": "https://www.coupang.com/vp/products/1111111111",
            "title": "다른 상품"
        }
    
    res = check_link("https://link.coupang.com/a/abc12", expected_product_id="8602931001", call=mock_call)
    assert res["ok"] is True
    assert res["matched"] is False

def test_check_link_not_sent_error():
    def mock_call(code):
        return {"ok": False, "error": "not_sent"}
    
    res = check_link("https://link.coupang.com/a/abc12", call=mock_call)
    assert res["ok"] is False
    assert res["error"] == "not_sent"

def test_check_link_access_denied_needs_human():
    def mock_call(code):
        return {
            "url": "https://www.coupang.com/error",
            "title": "Access Denied - Security Check"
        }
    
    res = check_link("https://link.coupang.com/a/abc12", call=mock_call)
    assert res["ok"] is False
    assert res["error"] == "needs_human"


def test_is_safe_short_url_rejects_query_injection_and_newline():
    assert not is_safe_short_url('https://link.coupang.com/a/abc?x=");alert(1);//')
    assert not is_safe_short_url("https://link.coupang.com/a/abc\n")
    assert is_safe_short_url("https://link.coupang.com/a/jW05BitBCe?subId=lp36")
