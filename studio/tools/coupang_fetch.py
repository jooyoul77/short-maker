import json, re, sys, argparse, pathlib, typing, urllib.request, urllib.parse, datetime, time, html as htmllib, hashlib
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

def parse_product_html(html: str, url: str) -> dict:
    data = {"url": url, "name": None, "brand": None, "price": None, "list_price": None, "discount_percent": None,
            "currency": "KRW", "rating": None, "review_count": None, "seller": None, "options": [], "specs": {}, "image": None, "images": []}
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
                    data["currency"] = offers.get("priceCurrency") or "KRW"
                    seller = offers.get("seller")
                    if isinstance(seller, dict): data["seller"] = seller.get("name")
                    elif isinstance(seller, str): data["seller"] = seller
                aggr = prod.get("aggregateRating", {})
                if isinstance(aggr, dict):
                    try: data["rating"] = float(aggr.get("ratingValue"))
                    except Exception: pass
                    try: data["review_count"] = int(aggr.get("reviewCount"))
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
    if not data["price"]: data["price"] = parse_price(og.get("product:price:amount"))
    if not data["price"]:
        prices = [int(p.replace(",", "")) for p in re.findall(r"(\d{1,3}(?:,\d{3})+)\s*원", html)]
        uniq = []
        for p in prices:
            if p not in uniq: uniq.append(p)
        if len(uniq) >= 2: data["list_price"] = max(uniq); data["price"] = min(uniq)
        elif len(uniq) == 1: data["price"] = uniq[0]
        pm = re.search(r"(\d{1,2})\s*%", html)
        if pm: data["discount_percent"] = int(pm.group(1))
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
            res.append({"url": u, "path": str(p), "bytes": len(b), "ok": True, "error": None})
        except Exception as e:
            res.append({"url": u, "path": None, "bytes": 0, "ok": False, "error": str(e)})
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
        else: failed.append({"url": d["url"], "error": d["error"]})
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
        "raw": {"jsonld": 1 if "application/ld+json" in html_text else 0, "html_bytes": len(html_text.encode("utf-8")), "image_candidates": len(img_candidates), **(raw_extra or {})},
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
    args = parser.parse_args(argv)
    args.url = args.url_opt or args.url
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
    _say(f"Result: ok={res.get('ok')} name={res.get('name')} price={res.get('price')} error={res.get('error')} out={out}")
    return 0 if res.get("ok") else 1

if __name__ == "__main__":
    sys.exit(main())
