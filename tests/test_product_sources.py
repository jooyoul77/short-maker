import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.tools import product_sources as ps

PARTNERS = '<a href="https://www.coupang.com/vp/products/123456?x=1">발열 발난로 A형</a><span>39,900원</span> https://link.coupang.com/a/abc "'
DANAWA = '''<li class="prod_item" id="productItem777"><p class="prod_name"><a href="x?pcode=777">에어 히터 HT-1</a></p>
<div class="spec_list">1200W / 3단</div><p class="price_sect"><strong>29,800</strong>원 <strong>35,000</strong>원</p></li>'''

def test_partners_parse():
    r = ps.fetch_from_partners_panel("발난로", _html_override=PARTNERS)
    assert r["status"] == "ok" and r["items"][0]["product_id"] == "123456" and r["items"][0]["price"] == 39900
    assert r["items"][0]["short_link"].startswith("https://link.coupang.com/")

def test_partners_login_stops_and_alerts(monkeypatch):
    sent = []; monkeypatch.setattr(ps, "notify_publish", sent.append)
    r = ps.fetch_from_partners_panel("x", _html_override="<html>로그인 해주세요</html>")
    assert r["status"] == "needs_login" and r["items"] == [] and len(sent) == 1

def test_danawa_parse_and_no_invention():
    r = ps.fetch_from_danawa("x", _html_override=DANAWA)
    it = r["items"][0]
    assert it["price_min"] == 29800 and it["price_max"] == 35000 and "1200W" in it["spec"]
    assert ps.fetch_from_danawa("x", _html_override="<html></html>")["status"] == "not_found"
    assert ps.fetch_from_danawa("x", _html_override="Access Denied")["status"] == "blocked"


def test_parse_partners_cards_real_dom():
    from studio.tools.product_sources import parse_partners_cards, classify_page
    html = ('<div class="product-item"><div class="product-picture"><img src="https://x/a.jpg"></div>'
            '<div class="product-meta"><div class="product-description"><div class="LinesEllipsis">히팅패드 전기 히터 난로'
            '<wbr><span class="LinesEllipsis-ellipsis">…</span></div></div><div class="product-price"><div class="sale-price-row">'
            '<span class="sale-price"><span class="currency-label">45,600<span>원</span></span></span></div></div></div></div>')
    it = parse_partners_cards(html, "발열 발난로")
    assert it[0]["name"] == "히팅패드 전기 히터 난로" and it[0]["price"] == 45600 and "search?q=" in it[0]["link"]
    assert classify_page("로그인 " + html) == "ok"
