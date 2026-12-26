import json, re, sys, argparse, pathlib, typing, urllib.error, urllib.request, urllib.parse, datetime, time, html as htmllib, hashlib
from pathlib import Path

_BROWSER_PROFILE = None
LAST_BROWSER: dict = {}

def normalize_url(url: str) -> str:
    u = url.strip()
    if not is_coupang_url(u): return u
    parsed = urllib.parse.urlparse(u)
    scheme = "https" if parsed.scheme in ("http", "https") else parsed.scheme
    q = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    new_q = {k: v for k, v in q.items() if not (k.startswith(("utm_", "addtag")) or k in {"sourceType", "spec"})}
    query_str = urllib.parse.urlencode(new_q, doseq=True)
    return urllib.parse.urlunparse((scheme, parsed.netloc, parsed.path, "", query_str, ""))

def is_coupang_url(url: str) -> bool:
    try:
        host = urllib.parse.urlparse(url.strip()).netloc.lower().split(":")[0]
    except Exception:
        return False
    return host == "coupang.com" or host.endswith(".coupang.com")

def product_ids_from_url(url: str) -> dict:
    res = {"product_id": None, "item_id": None, "vendor_item_id": None}
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.netloc.lower().endswith("link.coupang.com"): return res
    m = re.search(r"/(?:vp/)?products/(\d+)", parsed.path)
    if m: res["product_id"] = m.group(1)
    q = urllib.parse.parse_qs(parsed.query)
    for k, target in [("productId", "product_id"), ("itemId", "item_id"), ("vendorItemId", "vendor_item_id")]:
        if k in q and q[k]: res[target] = q[k][0]
    return res

def canonical_url_from_html(html: str) -> str | None:
    found = {}
    for tag in re.findall(r"<(?:link|meta)\b[^>]*>", html or "", re.I):
        attrs = {k.lower(): a or b for k, a, b in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag)}
        if attrs.get("rel", "").lower() == "canonical": key, val = "canonical", attrs.get("href")
        else: key, val = attrs.get("property", "").lower(), attrs.get("content")
        if val: found.setdefault(key, val)
    for key in ("canonical", "og:url", "product:url"):
        u = htmllib.unescape(found.get(key, "")).strip()
        if u.startswith("//"): u = "https:" + u
        if u.lower().startswith(("http://", "https://")): return u
    return None

def default_out_name(url: str = "", product_id: str | None = None, name: str | None = None, *, html_path: str | Path | None = None) -> str:
    if name: return name
    # product_id 는 저장 HTML 의 canonical 에서도 오므로 숫자만 폴더명으로 쓴다
    if product_id and str(product_id).isdigit(): return str(product_id)
    if url: return "coupang_" + hashlib.sha256(normalize_url(url).encode("utf-8")).hexdigest()[:8]
    if html_path:
        try: return "coupang_" + hashlib.sha256(Path(html_path).read_bytes()).hexdigest()[:8]
        except OSError: pass
    return "coupang_unknown"

def parse_price(text: str) -> int | None:
    if not text or str(text).strip().startswith("-"): return None
    s = re.sub(r"[^\d]", "", str(text))
    try:
        val = int(s)
        return val if val > 0 else None
    except Exception: return None

def parse_percent(text: str) -> int | None:
    if not text or "." in str(text): return None
    m = re.search(r"(\d+)\s*%", str(text))
    if not m: return None
    v = int(m.group(1))
    return v if v > 0 else None

def _extract_ld(obj):
    if isinstance(obj, list):
        for it in obj:
            found = _extract_ld(it)
            if found: return found
    elif isinstance(obj, dict):
        if obj.get("@type") == "Product": return obj
        for v in obj.values():
            found = _extract_ld(v)
            if found: return found
    return None

# ── 화면 마크업 파싱 (#166). 쿠팡 클래스 이름은 2026-12 저장 HTML 에서 확인한 것: price-container · twc-line-through · twc-text-red-700
_LIST_HINTS = ("base-price", "origin-price", "original-price", "list-price", "price-origin", "regular-price", "old-price", "strike", "line-through")
_SALE_HINTS = ("sale-price", "total-price", "final-price", "price-value", "lowest-price", "discount-price", "actual-price", "prod-sale-price")
_PRICE_BOX = 'class="price-container'

def _drop_scripts(html: str) -> str:
    return re.sub(r"<(script|style)\b[^>]*>.*?</\1\s*>", " ", html or "", flags=re.S | re.I)

def _strip_tags(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", " ", _drop_scripts(fragment))
    return re.sub(r"\s+", " ", htmllib.unescape(text)).strip()

def _money(fragment: str) -> list[int]:
    return [int(x.replace(",", "")) for x in re.findall(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+)(?![\d,])", _strip_tags(fragment))]

def _element_fragment(html: str, marker: str, *, window: int = 400) -> str:
    i = html.find(marker)
    return "" if i < 0 else html[max(0, i - window): i + len(marker) + window]

def _elements(html: str, wanted: tuple):
    # 힌트가 맞는 요소만 (시작, 끝, 태그, 힌트 문자열). 같은 이름 태그의 중첩을 세어 닫는 위치를 찾는다
    for m in re.finditer(r"""<([a-zA-Z][\w-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>""", html):
        tag = m.group(1).lower()
        hint = " ".join(a or b for a, b in re.findall(r"""\b(?:class|id|style|data-[\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", m.group(2))).lower()
        if tag not in ("del", "s", "strike") and not any(h in hint for h in wanted): continue
        if tag in ("img", "input", "br", "hr", "meta", "link") or m.group(2).endswith("/"): continue
        depth, end = 1, len(html)
        for t in re.compile(rf"<(/?){re.escape(tag)}(?![\w-])[^>]*>", re.I).finditer(html, m.end()):
            depth += -1 if t.group(1) else 1
            if depth == 0:
                end = t.end(); break
        yield m.start(), end, tag, hint

def _near_percent(html: str, start: int, end: int) -> int | None:
    pat = r"(?<![\d.])(\d{1,2})\s*%"
    before = re.findall(pat, _strip_tags(html[:start])[-200:])
    if before: return int(before[-1]) or None
    after = re.search(pat, _strip_tags(html[start:end + 1500])[:200])
    return (int(after.group(1)) or None) if after else None

def parse_price_block(html: str) -> dict:
    res = {"price": None, "list_price": None, "discount_percent": None, "source": None}
    clean = _drop_scripts(html)
    box = _element_fragment(clean, _PRICE_BOX, window=1500)
    scope = box or clean
    sale_hints = _SALE_HINTS + (("text-red-700",) if box else ())
    lists, sales = [], []
    for start, end, tag, hint in _elements(scope, _LIST_HINTS + sale_hints):
        if tag in ("del", "s", "strike") or any(h in hint for h in _LIST_HINTS): lists.append((start, end))
        else: sales.append((start, end))
    list_span = sale_span = None
    for a, b in lists:
        nums = _money(scope[a:b])
        if nums:
            res["list_price"], list_span = nums[0], (a, b); break
    for a, b in sales:
        frag, pos = "", a
        for c, d in lists:  # 판매가 상자 안에 든 정가는 빼고 읽는다
            if c >= pos and d <= b:
                frag += scope[pos:c] + " "; pos = d
        nums = _money(frag + scope[pos:b])
        if nums:
            res["price"], sale_span = nums[0], (a, b); break
    text = _strip_tags(scope)
    for key, labels in (("list_price", "정상가|정가|소비자가|원가"), ("price", "판매가|할인가|최종가")):
        m = None if res[key] else re.search(rf"(?<![가-힣])(?:{labels})\s*[:：]?\s*(\d{{1,3}}(?:,\d{{3}})+)", text)
        if m: res[key] = int(m.group(1).replace(",", ""))
    if res["price"] or res["list_price"]:
        res["source"] = "price-box" if box else "markup"
        span = sale_span or list_span
        if span: res["discount_percent"] = _near_percent(scope, *span)
        else:
            m = re.search(r"(?<![\d.])(\d{1,2})\s*%", text)
            if m: res["discount_percent"] = int(m.group(1)) or None
    else:
        body = _strip_tags(clean)
        uniq = list(dict.fromkeys(_money(clean)))
        if len(uniq) > 20: res["source"] = "too-noisy"
        elif uniq:
            res["source"] = "body-fallback"
            res["price"] = min(uniq)
            if len(uniq) >= 2: res["list_price"] = max(uniq)
            m = re.search(r"(?<![\d.])(\d{1,2})\s*%", body)
            if m: res["discount_percent"] = int(m.group(1)) or None
    if res["list_price"] and res["price"] and res["price"] > res["list_price"]:
        res["price"], res["list_price"] = res["list_price"], res["price"]
        res["source"] += "+swapped"
    return res

def _meta_bits(html: str) -> tuple[dict, dict, dict]:
    # (값, 출처, 숫자로 읽지 않은 원문)
    clean = _drop_scripts(html)
    text = _strip_tags(clean)
    bits, sources, notes = {}, {}, {}

    def put(key, value, source):
        if value not in (None, "") and key not in bits: bits[key], sources[key] = value, source

    def plain(fragment):
        return _strip_tags(fragment).strip(" :：")[:80] or None

    def row(label):
        m = re.search(rf"<th[^>]*>\s*(?:<[^>]+>\s*)*{label}\s*(?:<[^>]+>\s*)*</th>\s*<td[^>]*>(.*?)</td>", clean, re.S | re.I)
        return plain(m.group(1)) if m else None

    for tag in re.findall(r"<meta\b[^>]*>", clean, re.I):
        if re.search(r"""property\s*=\s*["'](?:product|og):brand["']""", tag, re.I):
            m = re.search(r"""content\s*=\s*(?:"([^"]*)"|'([^']*)')""", tag, re.I)
            if m: put("brand", plain(m.group(1) or m.group(2) or ""), "meta")
    put("brand", row("브랜드"), "spec-table")
    m = re.search(r"""class="brandshop-title"[^>]*>([^<]+)<""", clean)
    if m:
        t = re.match(r"(.+?)의 다른 상품들$", plain(m.group(1)) or "")
        if t: put("brand", t.group(1).strip(), "brandshop-title")

    m = re.search(r"""class="seller-info\b[^"]*".{0,300}?<a\b[^>]*>([^<]+)""", clean, re.S)
    if m: put("seller", plain(m.group(1)), "seller-info")
    m = re.search(r""">\s*판매자\s*[:：]\s*(?:<[^>]+>\s*)*([^<]{2,60})""", clean)
    if m: put("seller", plain(m.group(1)), "body-label")
    m = re.search(r"""class="(?:seller|vendor)-name\b[^"]*"[^>]*>([^<]+)""", clean)
    if m: put("seller", plain(m.group(1)), "class")
    put("seller", row("판매자"), "spec-table")
    m = re.search(r""">\s*판매자\s+(?!상품|가입|특가|정보|는)([^<]{2,60}?)\s*<""", clean)
    if m: put("seller", plain(m.group(1)), "body-label")

    labeled = [("rating-count-txt", re.search(r"""class="rating-count-txt\b[^"]*"[^>]*>\s*([\d.,]+\s*만?)\s*개""", clean)),
               ("body-label", re.search(r"(?:상품평|리뷰|구매평)\s*\(\s*([\d.,]+\s*만?)\s*\)", text)),
               ("body-label", re.search(r"(?<![\d.,])([\d.,]+\s*만?)\s*개\s*(?:의\s*)?(?:상품평|리뷰)", text)),
               ("spec-table", re.match(r"([\d.,]+\s*만?)", row(r"(?:상품평|리뷰)(?:\s*수)?") or ""))]
    for source, m in labeled:
        if not m: continue
        raw = m.group(1).strip()
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+|\d+", raw) and 0 < int(raw.replace(",", "")) <= 99999:
            put("review_count", int(raw.replace(",", "")), source)
        else: notes.setdefault("review_count_text", raw[:20])

    m = re.search(r"평점\s*[:：]?\s*([0-5](?:\.\d)?)(?![\d.])", text)
    if m: put("rating", float(m.group(1)), "body-label")
    m = re.match(r"([0-5](?:\.\d)?)(?![\d.])", row("평점") or "")
    if m: put("rating", float(m.group(1)), "spec-table")
    return bits, sources, notes

def parse_meta_bits(html: str) -> dict:
    return _meta_bits(html)[0]

def _merge_price(data: dict, pb: dict) -> None:
    price = data["price"]
    # 구조 없이 긁은 숫자(body-fallback)는 이미 아는 판매가와 맞을 때만 믿는다
    if price and (pb["source"] or "").startswith("body-fallback") and pb["price"] != price: return
    if not price:
        data["price"], data["price_source"] = pb["price"], pb["source"]
    elif pb["price"] and pb["list_price"] and price == pb["list_price"] != pb["price"]:
        data["price"], data["price_source"], data["price_fixed"] = pb["price"], pb["source"], "ld_list_as_price"
    elif pb["price"] and pb["price"] != price:
        data["price_conflict"] = [price, pb["price"]]
    price = data["price"]
    if not data["list_price"] and pb["list_price"] and (not price or pb["list_price"] >= price):
        data["list_price"] = pb["list_price"]
    if not data["discount_percent"]:
        if pb["discount_percent"] and not data["price_conflict"]: data["discount_percent"] = pb["discount_percent"]
        elif price and data["list_price"] and data["list_price"] > price:
            data["discount_percent"] = round((data["list_price"] - price) / data["list_price"] * 100)

# ── #264 A: 재고·판매상태 판정 (순수 함수, 네트워크 없음) ──
# 우선순위 blocked > ended > sold_out > on_sale > unknown. 근거 없이 on_sale 을 만들지 않는다.
# 수집 경로 우선순위(주열님 지시 2026-12-26): 일반 coupang.com 상세 반복 접근 금지, 차단 시 재시도 0회로 다음 순위 폴백.
# 파트너스 로그인 풀림·캡차·2FA 도 재시도 없이 정지(needs_login). 실제 파트너스/다나와/네이버 수집은 호출 측 책임.
SOURCE_PRIORITY = ("partners.coupang.com", "danawa", "naver_shopping", "manufacturer_spec")
BLOCKED_RETRIES = 0

def next_source(blocked_source: str | None = None) -> str | None:
    """차단된 소스 다음 순위. 일반 coupang.com 상세는 목록에 없으므로 폴백 대상이 아니다."""
    if blocked_source not in SOURCE_PRIORITY: return SOURCE_PRIORITY[0]
    i = SOURCE_PRIORITY.index(blocked_source) + 1
    return SOURCE_PRIORITY[i] if i < len(SOURCE_PRIORITY) else None

AVAILABILITY = ("on_sale", "sold_out", "ended", "blocked", "unknown")
AVAIL_MARKERS = {  # #264 §2-1 (순서 = 우선순위, 실측 문구가 다르면 여기에 추가)
    "blocked": ("사용권한이 없습니다", "접근 권한이 없습니다", "비정상적인 접근", "Access Denied", "사용이 제한된 페이지"),
    "ended": ("판매가 종료", "판매종료", "삭제된 상품", "판매 중지"),
    "sold_out": ("일시품절", "품절된 상품", "품절"),
}
ON_SALE_MARKERS = ("장바구니", "바로구매", "구매하기")

def _avail_match(html: str):
    for state in ("blocked", "ended", "sold_out"):
        for mk in AVAIL_MARKERS[state]:
            if mk in html: return state, mk
    return None, None

def parse_availability(html: str) -> str:
    if not html or not html.strip(): return "unknown"
    state, _ = _avail_match(html)
    if state: return state
    if any(m in html for m in ON_SALE_MARKERS): return "on_sale"
    return "unknown"

def availability_evidence(html: str, state: str | None = None) -> str | None:
    if not html: return None
    state = state or parse_availability(html)
    if state in ("on_sale",): markers = ON_SALE_MARKERS
    elif state in AVAIL_MARKERS: markers = AVAIL_MARKERS[state]
    else: return None
    for mk in markers:
        i = html.find(mk)
        if i >= 0:
            return re.sub(r"\s+", " ", html[max(0, i - 40): i + len(mk) + 40]).strip()
    return None

def parse_product_html(html: str, url: str) -> dict:
    data = {"url": url, "name": None, "brand": None, "price": None, "list_price": None, "discount_percent": None,
            "currency": "KRW", "rating": None, "review_count": None, "seller": None, "options": [], "specs": {}, "image": None, "images": [], "price_source": None, "price_fixed": None, "price_conflict": None}
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            prod = _extract_ld(json.loads(m.group(1).strip()))
            if prod:
                data["name"] = htmllib.unescape(prod.get("name", "")) or data["name"]
                if isinstance(prod.get("brand"), dict): data["brand"] = prod["brand"].get("name")
                elif isinstance(prod.get("brand"), str): data["brand"] = prod["brand"]
                offers = prod.get("offers", {})
                if isinstance(offers, list) and offers: offers = offers[0]
                if isinstance(offers, dict):
                    data["price"] = parse_price(offers.get("price"))
                    if data["price"]: data["price_source"] = "ld+json"
                    spec = offers.get("priceSpecification")
                    if isinstance(spec, dict) and str(spec.get("priceType", "")).endswith("StrikethroughPrice"):
                        data["list_price"] = parse_price(spec.get("price"))
                    data["currency"] = offers.get("priceCurrency") or "KRW"
                    seller = offers.get("seller")
                    if isinstance(seller, dict): data["seller"] = seller.get("name")
                    elif isinstance(seller, str): data["seller"] = seller
                aggr = prod.get("aggregateRating", {})
                if isinstance(aggr, dict):
                    try: data["rating"] = float(aggr.get("ratingValue"))
                    except Exception: pass
                    try: data["review_count"] = int(aggr.get("reviewCount") or aggr.get("ratingCount"))
                    except Exception: pass
                imgs = prod.get("image")
                if isinstance(imgs, list) and imgs: data["image"] = imgs[0]; data["images"] = [str(x) for x in imgs]
                elif isinstance(imgs, str): data["image"] = imgs; data["images"] = [imgs]
                break
        except Exception: pass
    og = {}
    for m in re.finditer(r'<meta[^>]+property=["\'](og:[^"\']+|product:[^"\']+)["\'][^>]+content=["\']([^"\']*)["\']', html, re.I):
        og[m.group(1).lower()] = htmllib.unescape(m.group(2))
    for m in re.finditer(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\'](og:[^"\']+|product:[^"\']+)["\']', html, re.I):
        og[m.group(2).lower()] = htmllib.unescape(m.group(1))
    if not data["name"]: data["name"] = og.get("og:title")
    if not data["image"]:
        data["image"] = og.get("og:image")
        if data["image"] and not data["images"]: data["images"] = [data["image"]]
    if not data["price"]:
        data["price"] = parse_price(og.get("product:price:amount"))
        if data["price"]: data["price_source"] = "og"
    _merge_price(data, parse_price_block(html))
    bits, sources, notes = _meta_bits(html)
    for k, v in bits.items():
        if data[k] in (None, ""): data[k] = v
        else: sources.pop(k, None)
    data["meta_sources"], data["meta_notes"] = sources, notes
    specs = {}
    for m in re.finditer(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", html, re.S | re.I):
        k = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        v = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if k and v and k not in specs:
            specs[k] = v
            if len(specs) >= 12: break
    data["specs"] = specs
    opts = []
    for m in re.finditer(r"<option[^>]*>(.*?)</option>", html, re.S | re.I):
        txt = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        if txt and txt not in opts:
            opts.append(txt)
            if len(opts) >= 20: break
    data["options"] = opts
    data["availability"] = parse_availability(html)
    data["availability_evidence"] = availability_evidence(html, data["availability"])
    return data

def collect_image_urls(html: str, *, limit: int = 30) -> list[str]:
    raws = []
    for m in re.finditer(r'<meta[^>]+(?:property|name)=["\'](?:og:image|image)["\'][^>]+content=["\']([^"\']+)["\']', html, re.I):
        raws.append(m.group(1))
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            prod = _extract_ld(json.loads(m.group(1).strip()))
            if prod:
                imgs = prod.get("image", [])
                raws.extend(imgs if isinstance(imgs, list) else [imgs])
        except Exception: pass
    for m in re.finditer(r'<img[^>]+(?:src|data-src|data-original)=["\']([^"\']+)["\']', html, re.I):
        raws.append(m.group(1))
    res, seen = [], set()
    for u in raws:
        if not isinstance(u, str): continue
        u = u.strip()
        if u.startswith("//"): u = "https:" + u
        u = u.split("?")[0]
        if "coupangcdn.com" in urllib.parse.urlparse(u).netloc.lower() and u not in seen:
            seen.add(u); res.append(u)
            if len(res) >= limit: break
    return res

def build_llm_prompt(product: dict) -> str:
    pinfo = json.dumps({k: product.get(k) for k in ("name","brand","price","list_price","specs","options")}, ensure_ascii=False)
    bt = "`" * 3
    schema = '{"summary": "...", "selling_points": ["..."], "specs": {"k": "v"}, "options": ["..."], "category_guess": "..."}'
    return f"쇼츠 대본 생성을 위한 맥락 정보 요약이다.\n아래 상품 정보로 JSON만 출력하라. 다른 말 금지.\n스키마:\n{schema}\n\n상품 정보:\n{pinfo}"

def parse_llm_json(text: str) -> dict | None:
    if not text: return None
    s = text.strip()
    s = re.sub(r"^```[a-zA-Z0-9_-]*\n", "", s)
    s = re.sub(r"\n```$", "", s)
    idx1, idx2 = s.find("{"), s.rfind("}")
    if idx1 == -1 or idx2 <= idx1: return None
    try:
        data = json.loads(s[idx1:idx2+1])
        if isinstance(data, dict) and data.get("summary"): return data
    except Exception: pass
    return None

def call_gemini(prompt: str, *, timeout: int = 90) -> dict:
    t0 = time.time()
    try:
        from studio import gemini_text
        res = gemini_text.generate(prompt, config={"temperature": 0.1, "maxOutputTokens": 2048})
        txt = res.get("text")
        if txt and not res.get("error"):
            return {"ok": True, "text": txt, "error": None, "provider": "gemini", "elapsed_sec": round(time.time() - t0, 3)}
        return {"ok": False, "text": txt or "", "error": res.get("error") or "no text", "provider": "gemini", "elapsed_sec": round(time.time() - t0, 3)}
    except Exception as e:
        return {"ok": False, "text": "", "error": str(e), "provider": "gemini", "elapsed_sec": round(time.time() - t0, 3)}

def call_ollama(prompt: str, *, model: str = "qwen3:14b", timeout: int = 300) -> dict:
    t0 = time.time()
    try:
        from ai_gateway.adapters.base import TextRequest
        from ai_gateway.adapters.ollama_text import OllamaTextAdapter
        req = TextRequest(prompt=prompt, model=model, system="JSON만 출력한다.", temperature=0.1, max_tokens=1200, timeout_sec=timeout)
        res = OllamaTextAdapter(base_url="http://127.0.0.1:11434").generate({"id": model, "ollama_name": model}, req)
        return {"ok": bool(res.ok), "text": res.text or "", "error": res.error, "provider": f"ollama:{model}", "elapsed_sec": round(time.time() - t0, 3)}
    except Exception as e:
        return {"ok": False, "text": "", "error": str(e), "provider": f"ollama:{model}", "elapsed_sec": round(time.time() - t0, 3)}

def structure_with_fallback(product: dict, *, callers: list | None = None) -> dict:
    prompt = build_llm_prompt(product)
    if callers is None:
        callers = [lambda: call_gemini(prompt), lambda: call_ollama(prompt, model="qwen3:14b"), lambda: call_ollama(prompt, model="gemma4:12b")]
    attempts = []
    for c in callers:
        try: res = c()
        except Exception as e: res = {"ok": False, "text": "", "error": str(e), "provider": getattr(c, "__name__", "caller"), "elapsed_sec": 0.0}
        attempts.append({"provider": res.get("provider"), "ok": res.get("ok"), "error": res.get("error"), "elapsed_sec": res.get("elapsed_sec")})
        if res.get("ok") and res.get("text"):
            parsed = parse_llm_json(res["text"])
            if parsed is not None:
                return {"ok": True, "data": parsed, "provider": res.get("provider"), "attempts": attempts, "error": None}
    return {"ok": False, "data": None, "provider": None, "attempts": attempts, "error": "all attempts failed"}

def _default_fetch_bytes(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()

def download_images(urls: list[str], out_dir: str | Path, *, limit: int = 12, timeout: int = 20, fetch_bytes=None) -> list[dict]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fetcher = fetch_bytes or (lambda u, t: _default_fetch_bytes(u, t))
    res = []
    for idx, u in enumerate(urls[:limit]):
        try:
            b = fetcher(u, timeout)
            ext = ".jpg"
            if b.startswith(b"\x89PNG"): ext = ".png"
            elif b.startswith(b"RIFF") and b[8:12] == b"WEBP": ext = ".webp"
            elif u.split("?")[0].lower().endswith((".png", ".webp", ".jpeg", ".jpg")):
                ext = "." + u.split("?")[0].lower().rsplit(".", 1)[1]
            fname = "01_main" + ext if idx == 0 else f"{idx+1:02d}{ext}"
            p = out / fname
            p.write_bytes(b)
            res.append({"url": u, "path": str(p), "bytes": len(b), "ok": True, "status": 200, "error": None})
        except Exception as e:
            status = None
            if isinstance(e, urllib.error.HTTPError): status, why = e.code, f"HTTP {e.code} {e.reason}"
            elif isinstance(e, urllib.error.URLError): why = f"URLError {e.reason}"
            else: why = str(e) or type(e).__name__
            res.append({"url": u, "path": None, "bytes": 0, "ok": False, "status": status, "error": why[:120]})
    return res

def fetch_html(url: str, *, timeout: int = 20, fetcher=None) -> str:
    if fetcher:
        res = fetcher(url, timeout=timeout)
        if isinstance(res, dict) and "html" in res: return res["html"]
        raise RuntimeError("fetcher failed")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36", "Accept-Language": "ko-KR"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        raise RuntimeError(str(e)[:200])

def fetch_html_browser(url: str, *, profile: str | None = None, timeout_ms: int = 30000, scroll: int = 3, headless: bool = True) -> str:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("playwright not installed")
    t0 = time.time()
    LAST_BROWSER.clear()
    LAST_BROWSER.update({"channel": None, "headless": headless, "final_url": None, "title": None, "elapsed_sec": None})
    try:
        with sync_playwright() as p:
            prof = profile or _BROWSER_PROFILE
            view = {} if headless else {"no_viewport": True}
            def launch(channel):
                if prof:
                    extra = {} if headless else {"args": ["--start-maximized"]}
                    return p.chromium.launch_persistent_context(prof, channel=channel, headless=headless, **view, **extra)
                return p.chromium.launch(channel=channel, headless=headless)
            try: handle, used = launch("chrome"), "chrome"
            except Exception: handle, used = launch(None), "chromium"
            LAST_BROWSER["channel"] = used
            ctx = handle if prof else handle.new_context(**view)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(url, timeout=timeout_ms)
            for _ in range(scroll):
                page.evaluate("window.scrollBy(0, window.innerHeight);")
                time.sleep(0.5)
            content = page.content()
            LAST_BROWSER.update({"final_url": page.url, "title": page.title()})
            ctx.close()
            return content
    except Exception as e:
        raise RuntimeError(str(e)[:200])
    finally:
        LAST_BROWSER["elapsed_sec"] = round(time.time() - t0, 3)

def resolve_short_link(url: str, *, fetcher=None, timeout: int = 20) -> str:
    if fetcher:
        try:
            r = fetcher(url, timeout=timeout)
            return r.get("url", url)
        except Exception: return url
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.geturl()
    except Exception: return url

def check_stock(url: str, *, fetcher=None, browser: bool = False, headless: bool = True,
                blocked_wait: int = 900, sleep=time.sleep, timeout: int = 20) -> dict:
    """한 건 재고 판정. 차단(Access Denied 등)이면 재시도 0회로 즉시 끝내고 blocked=True (호출 측이 next_source 로 폴백).
    blocked_wait·sleep 인자는 호환용으로만 남긴다."""
    out = {"ok": False, "url": url, "resolved": None, "name": None, "price": None, "availability": "unknown",
           "evidence": None, "blocked": False, "attempts": 0, "error": None}
    try:
        resolved = resolve_short_link(url, fetcher=fetcher, timeout=timeout)
    except Exception:
        resolved = url
    out["resolved"] = resolved
    for attempt in (1,):
        out["attempts"] = attempt
        try:
            html = (fetch_html_browser(resolved, headless=headless) if browser
                    else fetch_html(resolved, timeout=timeout, fetcher=fetcher))
        except Exception as e:
            out["error"] = str(e)[:200]; out["availability"] = "unknown"
            return out
        if not html:
            out["error"] = "empty html"; return out
        parsed = parse_product_html(html, resolved)
        out.update({"name": parsed.get("name"), "price": parsed.get("price"),
                    "availability": parsed["availability"], "evidence": parsed["availability_evidence"], "error": None})
        if parsed["availability"] != "blocked": break
    if out["availability"] == "blocked":
        out["blocked"] = True; out["availability"] = "unknown"
    out["ok"] = out["availability"] in ("on_sale", "sold_out", "ended")
    return out

def _structure(parsed: dict, callers, llm: bool, err) -> dict:
    empty = {"ok": False, "data": None, "provider": None, "attempts": [], "error": err or "no html"}
    if not llm: return {**empty, "provider": "skipped"}
    return structure_with_fallback(parsed, callers=callers) if parsed.get("name") or parsed.get("price") else empty

def _assemble(out: Path, html_text: str, url, resolved, err, *, callers, images: bool, max_images: int, llm: bool, fetch_bytes=None, extra=None, raw_extra=None) -> dict:
    pids = product_ids_from_url(resolved or "")
    parsed = parse_product_html(html_text, resolved) if html_text else {}
    img_candidates = collect_image_urls(html_text) if html_text else []
    struct = _structure(parsed, callers, llm, err)
    s_data = struct.get("data") or {}
    downloaded = []
    if images and img_candidates:
        downloaded = download_images(img_candidates, out / "images", limit=max_images, fetch_bytes=fetch_bytes)
    err = err or (None if parsed.get("name") or parsed.get("price") else f"blocked or unparsable page ({len(html_text)} chars)")
    main_img, detail_imgs, failed = None, [], []
    for d in downloaded:
        if d["ok"]:
            item = {"url": d["url"], "path": Path(d["path"]).relative_to(out).as_posix(), "bytes": d["bytes"]}
            if not main_img: main_img = item
            else: detail_imgs.append(item)
        else: failed.append({"url": d["url"], "status": d["status"], "error": d["error"]})
    res_payload = {
        "ok": bool(html_text and not err), "schema": "coupang_product_v1",
        "fetched_at": datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(),
        "input_url": url, "resolved_url": resolved, **(extra or {}), "product_id": pids.get("product_id"),
        "item_id": pids.get("item_id"), "vendor_item_id": pids.get("vendor_item_id"),
        "name": parsed.get("name"), "brand": parsed.get("brand"), "price": parsed.get("price"),
        "list_price": parsed.get("list_price"), "discount_percent": parsed.get("discount_percent"),
        "currency": parsed.get("currency", "KRW"), "rating": parsed.get("rating"), "review_count": parsed.get("review_count"),
        "seller": parsed.get("seller"), "options": s_data.get("options") or parsed.get("options", []),
        "specs": s_data.get("specs") or parsed.get("specs", {}), "summary": s_data.get("summary"),
        "selling_points": s_data.get("selling_points", []), "category_guess": s_data.get("category_guess"),
        "llm": {"ok": struct.get("ok"), "provider": struct.get("provider"), "attempts": struct.get("attempts", [])},
        "images": {"main": main_img, "detail": detail_imgs, "failed": failed},
        "raw": {"jsonld": 1 if "application/ld+json" in html_text else 0, "html_bytes": len(html_text.encode("utf-8")), "image_candidates": len(img_candidates),
                "image_ok": len(downloaded) - len(failed), "image_failed": len(failed),
                **{k: parsed.get(k) for k in ("price_source", "price_fixed", "price_conflict", "meta_sources")},
                **parsed.get("meta_notes", {}), **(raw_extra or {})},
        "error": err
    }
    (out / "product.json").write_text(json.dumps(res_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return res_payload

def fetch_product(url: str, out_dir: str | Path, *, fetcher=None, callers=None, images: bool = True, max_images: int = 12, browser: bool = False, headless: bool = True, save_html: str | Path | None = None, llm: bool = True) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    norm = normalize_url(url)
    resolved = resolve_short_link(norm, fetcher=fetcher) if "link.coupang.com" in norm else norm
    html_text, err = "", None
    try:
        html_text = fetch_html_browser(resolved, headless=headless) if browser else fetch_html(resolved, fetcher=fetcher)
    except Exception as e: err = str(e)
    if save_html and html_text:
        try:
            Path(save_html).parent.mkdir(parents=True, exist_ok=True)
            Path(save_html).write_text(html_text, encoding="utf-8")
        except OSError as e: sys.stdout.write(f"Save HTML failed: {e}\n")
    return _assemble(out, html_text, url, resolved, err, callers=callers, images=images, max_images=max_images, llm=llm)

def _read_html(path: str | Path) -> str:
    data = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp949"):
        try: return data.decode(enc)
        except UnicodeDecodeError: pass
    return data.decode("utf-8", errors="replace")

def fetch_product_from_html(html_path: str | Path, out_dir: str | Path, *, url: str | None = None, callers=None, images: bool = True, max_images: int = 12, fetch_bytes=None, llm: bool = True) -> dict:
    try:
        html_text = _read_html(html_path)
    except OSError as e:
        return {"ok": False, "error": f"cannot read html: {e}"[:200]}
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    resolved = url or canonical_url_from_html(html_text) or None
    return _assemble(out, html_text, url, resolved, None, callers=callers, images=images, max_images=max_images, llm=llm,
                     fetch_bytes=fetch_bytes, extra={"mode": "html"}, raw_extra={"source": "local_html"})

def _say(msg: str) -> None:
    # cp949 콘솔에서 상품명·페이지 제목의 특수문자 때문에 죽지 않게
    enc = sys.stdout.encoding or "utf-8"
    sys.stdout.write(msg.encode(enc, errors="replace").decode(enc) + "\n")

_STOCK_RC = {"on_sale": 0, "sold_out": 0, "ended": 0}

def _main_check_stock(args) -> int:
    """#264 §2-4: 한 줄 JSON. 0 판정 / 4 차단 / 5 판정불가 / 1 실패 / 2 사용법."""
    if args.html:
        if not Path(args.html).is_file():
            _say(f"HTML file not found: {args.html}"); return 2
        h = _read_html(args.html)
        p = parse_product_html(h, args.url or "")
        res = {"ok": p["availability"] in _STOCK_RC, "url": args.url, "resolved": args.url, "name": p["name"], "price": p["price"],
               "availability": p["availability"], "evidence": p["availability_evidence"],
               "blocked": p["availability"] == "blocked", "attempts": 1}
    else:
        if not args.url or not is_coupang_url(args.url):
            _say("usage: coupang_fetch --check-stock URL | --html FILE"); return 2
        if args.delay > 0:
            import random
            time.sleep(max(0.0, args.delay + random.uniform(-args.jitter, args.jitter)))
        res = check_stock(args.url, browser=args.browser or args.headful, headless=not args.headful, blocked_wait=args.blocked_wait)
    keys = ("ok", "url", "resolved", "name", "price", "availability", "evidence", "blocked", "attempts")
    _say(json.dumps({k: res.get(k) for k in keys}, ensure_ascii=False))
    if res.get("blocked"): return 4
    if res["availability"] in _STOCK_RC: return 0
    return 1 if res.get("error") else 5

def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url", nargs="?")
    parser.add_argument("--url", dest="url_opt", default=None)
    parser.add_argument("--html", default=None)
    parser.add_argument("--headful", action="store_true")
    parser.add_argument("--save-html", default=None)
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--out", default=None)
    parser.add_argument("--no-images", action="store_true")
    parser.add_argument("--max-images", type=int, default=12)
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--profile", "--user-data-dir", dest="profile", default=None)
    parser.add_argument("--name", default=None)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--check-stock", action="store_true")
    parser.add_argument("--delay", type=float, default=60.0)
    parser.add_argument("--jitter", type=float, default=30.0)
    parser.add_argument("--blocked-wait", type=int, default=900)
    args = parser.parse_args(argv)
    args.url = args.url_opt or args.url
    if args.check_stock: return _main_check_stock(args)
    html_url = args.url
    if args.html:
        if not Path(args.html).is_file():
            _say(f"HTML file not found: {args.html}")
            return 2
        html_url = args.url or canonical_url_from_html(_read_html(args.html))
    elif not args.url or not is_coupang_url(args.url):
        _say(f"Invalid URL: {args.url}" if args.url else "usage: coupang_fetch URL | --html FILE [--url URL]")
        return 2
    global _BROWSER_PROFILE
    _BROWSER_PROFILE = args.profile
    pids = product_ids_from_url(html_url or "")
    out_name = default_out_name(args.url or "", pids.get("product_id"), args.name, html_path=args.html)
    out = args.out or f"output/coupang/{out_name}"
    common = {"images": not args.no_images, "max_images": args.max_images, "llm": not args.no_llm}
    if args.html:
        res = fetch_product_from_html(args.html, out, url=args.url, **common)
    else:
        LAST_BROWSER.clear()
        res = fetch_product(args.url, out, browser=args.browser or args.headful, headless=not args.headful, save_html=args.save_html, **common)
        if LAST_BROWSER: _say(f"Browser: {json.dumps(LAST_BROWSER, ensure_ascii=False)}")
    if args.publish and res.get("ok"):
        try:
            from studio.worker import find_queue
            q = find_queue()
            if q:
                tgt = q / "rendered"
                tgt.mkdir(parents=True, exist_ok=True)
                prefix = out_name
                (tgt / f"{prefix}_coupang.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
                imgs = list((Path(out) / "images").glob("*")) if (Path(out) / "images").exists() else []
                for idx, im in enumerate(imgs):
                    (tgt / f"{prefix}_coupang_{idx+1:02d}{im.suffix}").write_bytes(im.read_bytes())
        except Exception as e:
            sys.stdout.write(f"Publish failed: {e}\n")
    imgs_info = res.get("images") or {}
    failed = imgs_info.get("failed") or []
    ok_count = bool(imgs_info.get("main")) + len(imgs_info.get("detail") or [])
    if ok_count or failed:
        tags = "".join(f"[{f.get('status') or ('timeout' if 'timed out' in str(f.get('error')) else 'error')} {f['url'][:120]}]" for f in failed[:3])
        _say(f"Images: ok={ok_count} failed={len(failed)}" + (f" {tags}" if tags else ""))
    _say(f"Result: ok={res.get('ok')} name={res.get('name')} price={res.get('price')} error={res.get('error')} out={out}")
    return 0 if res.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
