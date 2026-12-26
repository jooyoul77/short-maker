"""#264 A — 쿠팡 재고·판매상태 판정. 네트워크 0."""
from pathlib import Path

import pytest

from studio.tools import coupang_fetch as cf

FX = Path(__file__).parent / "fixtures"


def html(name):
    return (FX / f"coupang_avail_{name}.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("name", ["on_sale", "sold_out", "ended", "blocked", "unknown"])
def test_parse_availability_states(name):
    assert cf.parse_availability(html(name)) == name


def test_empty_is_unknown_and_no_fake_on_sale():
    assert cf.parse_availability("") == "unknown"
    assert cf.parse_availability("<html>상품 설명만 있음</html>") == "unknown"


def test_priority_blocked_over_sold_out_and_ended_over_sold_out():
    assert cf.parse_availability("사용권한이 없습니다 품절 장바구니") == "blocked"
    assert cf.parse_availability("판매종료 품절") == "ended"
    assert cf.parse_availability("품절 장바구니") == "sold_out"


def test_evidence_contains_original_text():
    ev = cf.availability_evidence(html("sold_out"))
    assert "일시품절" in ev and len(ev) < 120
    assert cf.availability_evidence(html("unknown")) is None


def test_parse_product_html_has_both_keys():
    d = cf.parse_product_html(html("on_sale"), "https://www.coupang.com/vp/products/1")
    assert d["availability"] == "on_sale" and "장바구니" in d["availability_evidence"]
    assert d["price"] == 9800


def _fetcher(pages):
    it = iter(pages)
    return lambda url, timeout=20: {"html": next(it), "url": url}


def test_check_stock_blocked_no_retry():
    sleeps = []
    r = cf.check_stock("https://www.coupang.com/vp/products/1", fetcher=_fetcher([""] + [html("blocked")] * 3),
                       sleep=sleeps.append)
    assert r["availability"] == "unknown" and r["blocked"] and r["attempts"] == 1 and not r["ok"]
    assert sleeps == []


def test_access_denied_is_blocked_and_fallback_order():
    assert cf.parse_availability("<title>Access Denied</title>") == "blocked"
    assert cf.parse_availability("사용이 제한된 페이지") == "blocked"
    assert cf.next_source(None) == "partners.coupang.com"
    assert cf.next_source("partners.coupang.com") == "danawa"
    assert cf.next_source("manufacturer_spec") is None


def test_check_stock_fetch_failure_does_not_raise():
    def bad(url, timeout=20):
        raise RuntimeError("net down")
    r = cf.check_stock("https://www.coupang.com/vp/products/1", fetcher=bad, sleep=lambda s: None)
    assert r["ok"] is False and r["availability"] == "unknown"


def test_cli_check_stock_html(capsys):
    assert cf.main(["--check-stock", "--html", str(FX / "coupang_avail_sold_out.html")]) == 0
    assert '"availability": "sold_out"' in capsys.readouterr().out
    assert cf.main(["--check-stock", "--html", str(FX / "coupang_avail_blocked.html")]) == 4
    assert cf.main(["--check-stock", "--html", str(FX / "coupang_avail_unknown.html")]) == 5
