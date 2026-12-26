"""실제 상품 소스 수집기 2종(읽기 전용). 우선순위는 coupang_fetch.SOURCE_PRIORITY.
- fetch_from_partners_panel: 9222 크롬(D:\\chrome_debug_profile) 의 partners.coupang.com 검색 결과.
- fetch_from_danawa: 일반 HTTP 다나와 검색.
차단·로그인 풀림·미탐색이면 재시도 0회, 창작 없이 status 만 돌려준다(partners 는 TG_TOPIC_PUBLISH 알림).
"""
from __future__ import annotations
import html as _html, re, sys, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

CDP_URL = "http://127.0.0.1:9222"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
LOGIN_MARKERS = ("로그인", "login.coupang", "captcha", "보안문자", "인증번호", "자동입력 방지")
BLOCK_MARKERS = ("Access Denied", "비정상적인 접근", "접근 권한이 없습니다", "차단", "보안 확인")

def _text(frag: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", frag))).strip()

def _won(s: str) -> int | None:
    m = re.search(r"(\d{1,3}(?:,\d{3})+|\d{4,})", s or "")
    return int(m.group(1).replace(",", "")) if m else None

def _result(source, keyword, status, items=None, reason=""):
    return {"source": source, "keyword": keyword, "status": status, "items": items or [], "reason": reason}

def notify_publish(msg: str) -> None:
    try:
        from tools.event_router import emit_event
        emit_event("warn", "product_sources", [msg[:200]], source="product_sources",
                   topic="publish", event_id=f"ps_{abs(hash(msg))}", wait=True)
    except Exception:
        pass

def parse_partners_cards(html: str, keyword: str = "") -> list[dict]:
    """파트너스 실측 DOM(2026-12-26): div.product-item > .product-description(상품명) + .sale-price(가격).
    카드에 개별 href 가 없어 link 는 쿠팡 검색 URL(같은 키워드)로 둔다 — 개별 단축링크는 '링크 생성' 클릭이 필요."""
    items = []
    link = "https://www.coupang.com/np/search?q=" + urllib.parse.quote(keyword) if keyword else None
    for blk in html.split('class="product-item"')[1:]:
        nm = re.search(r'class="product-description"[^>]*>(.*?)</div></div>', blk, re.S)
        pr = re.search(r'class="sale-price"[^>]*>(.*?)</span></span>', blk, re.S)
        if not nm or not pr: continue
        name = _text(re.sub(r'<span class="LinesEllipsis-ellipsis">.*?</span>', "", nm.group(1), flags=re.S))
        price = _won(_text(pr.group(1)))
        if len(name) < 3 or not price: continue
        img = re.search(r'<img src="([^"]+)"', blk)
        items.append({"name": name[:120], "price": price, "link": link, "image": img.group(1) if img else None,
                      "short_link": None, "source": "partners.coupang.com"})
    return items

def parse_partners_html(html: str) -> list[dict]:
    """파트너스 검색 결과 HTML → 상품 후보. 상품번호(/vp/products/<id> 또는 productId=)가 있는 카드만."""
    items, seen = [], set()
    for m in re.finditer(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', html, re.S):
        href = _html.unescape(m.group(1))
        pid = re.search(r"/vp/products/(\d+)|[?&](?:productId|itemId)=(\d+)", href)
        if not pid: continue
        pid = pid.group(1) or pid.group(2)
        if pid in seen: continue
        tail = html[m.end(): m.end() + 800]
        name = _text(m.group(2)) or _text(tail[:200])
        price = _won(_text(m.group(2) + " " + tail))
        if len(name) < 3 or not price: continue
        seen.add(pid)
        short = re.search(r"https?://link\.coupang\.com/\S+?(?=[\"'\s<])", html[m.start(): m.end() + 800])
        items.append({"name": name[:120], "product_id": pid, "price": price,
                      "short_link": short.group(0) if short else None, "source": "partners.coupang.com"})
    return items

def classify_page(html: str, url: str = "") -> str:
    if 'class="product-item"' in html: return "ok"
    if any(k in url for k in ("login", "captcha")) or any(k in html[:20000] for k in LOGIN_MARKERS) and "/vp/products/" not in html:
        return "needs_login"
    if any(k in html[:20000] for k in BLOCK_MARKERS) and "/vp/products/" not in html:
        return "blocked"
    return "ok"

def fetch_from_partners_panel(keyword: str, *, cdp_url: str = CDP_URL, limit: int = 5, _html_override: str | None = None) -> dict:
    src = "partners.coupang.com"
    url = "https://partners.coupang.com/#affiliate/ws/link/-1/" + urllib.parse.quote(keyword)
    try:
        if _html_override is not None:
            page_html, final = _html_override, url
        else:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                br = p.chromium.connect_over_cdp(cdp_url)
                ctx = br.contexts[0]
                pg = ctx.new_page()
                try:
                    pg.goto(url, timeout=30000)
                    try:
                        pg.wait_for_selector("div.product-item", timeout=15000)
                    except Exception:
                        pg.wait_for_timeout(1500)
                    page_html, final = pg.content(), pg.url
                finally:
                    pg.close()
    except Exception as e:
        msg = f"partners 수집 불가({type(e).__name__}) — 재시도 없이 중단"
        notify_publish(msg)
        return _result(src, keyword, "unavailable", reason=str(e)[:150])
    st = classify_page(page_html, final)
    if st != "ok":
        notify_publish(f"partners {st} — 재시도 없이 중단, 로그인/차단 확인 필요")
        return _result(src, keyword, st, reason="재시도 0회")
    items = (parse_partners_cards(page_html, keyword) or parse_partners_html(page_html))[:limit]
    return _result(src, keyword, "ok" if items else "not_found", items)

def parse_danawa_html(html: str) -> list[dict]:
    items = []
    for blk in re.split(r'<li[^>]+class="[^"]*prod_item[^"]*"', html)[1:]:
        nm = re.search(r'class="prod_name"[^>]*>.*?<a[^>]*>(.*?)</a>', blk, re.S)
        if not nm: continue
        name = _text(nm.group(1))
        spec = re.search(r'class="spec_list"[^>]*>(.*?)</div>', blk, re.S)
        prices = [_won(_text(x)) for x in re.findall(r'class="price_sect"[^>]*>(.*?)</(?:p|div)>', blk, re.S)]
        nums = [int(x.replace(",", "")) for x in re.findall(r'<strong>\s*([\d,]{4,})\s*</strong>', blk)] or [p for p in prices if p]
        pc = re.search(r"pcode=(\d+)|id=\"productItem(\d+)\"", blk)
        items.append({"name": name[:120], "spec": _text(spec.group(1))[:300] if spec else "",
                      "price_min": min(nums) if nums else None, "price_max": max(nums) if nums else None,
                      "pcode": (pc.group(1) or pc.group(2)) if pc else None, "source": "danawa"})
    return items

def fetch_from_danawa(keyword: str, *, limit: int = 5, timeout: int = 15, _html_override: str | None = None) -> dict:
    src = "danawa"
    try:
        if _html_override is None:
            url = "https://search.danawa.com/dsearch.php?query=" + urllib.parse.quote(keyword)
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                page = r.read().decode("utf-8", errors="replace")
        else:
            page = _html_override
    except Exception as e:
        return _result(src, keyword, "blocked", reason=str(e)[:150])
    if any(k in page[:20000] for k in BLOCK_MARKERS) and "prod_item" not in page:
        return _result(src, keyword, "blocked", reason="재시도 0회")
    items = parse_danawa_html(page)[:limit]
    return _result(src, keyword, "ok" if items else "not_found", items)

if __name__ == "__main__":  # 읽기 전용 스모크(enqueue 없음)
    import json
    kw = sys.argv[1] if len(sys.argv) > 1 else "발열 발난로"
    print(json.dumps({"danawa": fetch_from_danawa(kw), "partners": fetch_from_partners_panel(kw)}, ensure_ascii=False, indent=1)[:3500])
