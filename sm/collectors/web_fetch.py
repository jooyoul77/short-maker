"""실수집 어댑터(fetch): 공개 웹 메타만 순수 파이썬(urllib+html.parser, 의존성 없음)으로 가져온다.

- 요청 간격(호스트별 MIN_INTERVAL)·타임아웃·UA·응답 크기 상한. 차단(403/429/캡차)·오류는 예외 대신 `warnings` 에 명시한다.
- 블로그: 제목·H2/H3·글자수·표/이미지 수만 쓴다. 본문은 메모리에서 구조 계산 후 버리고 저장하지 않는다(복제 금지).
- 제품: 최저가·스펙·후기 한 줄(검색 스니펫)·유튜브/쇼츠 검색 메타(제목·조회수). LLM 미사용.
- http 는 주입 가능: opener(url, timeout) -> (status, text). 테스트는 목업 opener 를 쓴다.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from typing import Callable

UA = "Mozilla/5.0 (compatible; sm-research/1.0)"
TIMEOUT = 8.0
MIN_INTERVAL = 1.5
MAX_BYTES = 5_000_000
BLOCK_HINTS = ("captcha", "자동입력 방지", "비정상적인 트래픽", "unusual traffic", "로봇이 아닙니다")

Opener = Callable[[str, float], "tuple[int, str]"]


def default_opener(url: str, timeout: float) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (공개 http(s) 만 호출)
            return r.status, r.read(MAX_BYTES).decode(r.headers.get_content_charset() or "utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


class Http:
    """호스트별 간격 준수 + 차단 판정. get() 은 항상 (text|None) 을 돌려주고 사유는 warnings 에 쌓는다."""

    def __init__(self, opener: Opener | None = None, min_interval: float | None = None, timeout: float | None = None,
                 sleep: Callable[[float], None] | None = None, clock: Callable[[], float] | None = None):
        self.opener = opener or default_opener
        self.min_interval = MIN_INTERVAL if min_interval is None else min_interval
        self.timeout = TIMEOUT if timeout is None else timeout
        self.sleep, self.clock = sleep or time.sleep, clock or time.monotonic
        self.last: dict[str, float] = {}
        self.warnings: list[str] = []

    def get(self, url: str) -> str | None:
        if not url.startswith(("http://", "https://")):
            self.warnings.append(f"비http URL 거부: {url[:60]}")
            return None
        host = urllib.parse.urlparse(url).netloc
        wait = self.last.get(host, -1e9) + self.min_interval - self.clock()
        if wait > 0:
            self.sleep(wait)
        self.last[host] = self.clock()
        try:
            status, text = self.opener(url, self.timeout)
        except Exception as e:  # 타임아웃·DNS·SSL 등 전부 경고로 격하
            self.warnings.append(f"{host} 요청 실패({type(e).__name__})")
            return None
        if status in (403, 429, 503) or status >= 400:
            self.warnings.append(f"{host} 차단/오류 HTTP {status}")
            return None
        if any(h in text[:6000].lower() for h in BLOCK_HINTS):
            self.warnings.append(f"{host} 캡차/차단 페이지 감지")
            return None
        return text


# ───────────────────────── HTML 구조 파서 ─────────────────────────
class _Struct(HTMLParser):
    """제목·H2/H3·글자수·표·이미지 수만 센다. 본문 문장은 보관하지 않고 길이만 누적한다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.h2, self.h3, self.chars, self.images, self.tables = "", [], [], 0, 0, 0
        self._tag, self._buf, self._skip = None, [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in ("title", "h2", "h3"):
            self._tag, self._buf = tag, []
        elif tag == "img":
            self.images += 1
        elif tag == "table":
            self.tables += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = max(self._skip - 1, 0)
        elif tag == self._tag:
            t = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if t:
                if tag == "title" and not self.title:
                    self.title = t
                elif tag == "h2":
                    self.h2.append(t[:80])
                elif tag == "h3":
                    self.h3.append(t[:80])
            self._tag = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._tag:
            self._buf.append(data)
        self.chars += len(re.sub(r"\s+", "", data))


def html_to_structure_md(html: str) -> dict:
    """HTML → analyze_post 가 먹는 정규화 post(markdown 은 구조 마커 + 글자수 만큼의 자리표시 문자)."""
    p = _Struct()
    p.feed(html)
    md = [f"## {t}" for t in p.h2[:30]] + [f"### {t}" for t in p.h3[:30]]
    md += ["| a |\n|---|"] * p.tables + ["![i](x)"] * p.images
    return {"title": p.title, "markdown": "\n".join(md) + "\n" + "가" * p.chars}


# ───────────────────────── 블로그: 검색 → 상위 URL → 구조 메타 ─────────────────────────
_NAVER_BLOG_RE = re.compile(r"https?://(?:m\.)?blog\.naver\.com/([A-Za-z0-9_\-]+)/(\d{6,})")
_POST_URL_RE = re.compile(r'https?://[^\s"\'<>]+')
_SKIP_HOSTS = ("search.naver.com", "google.", "gstatic", "youtube.com", "naver.com/search", "ader.naver", "help.naver", "policies.")
_BLOG_HOSTS = ("blog.naver.com", "tistory.com", "brunch.co.kr", "velog.io", "post.naver.com", "blog.me")


def _unwrap(url: str) -> str:
    if url.startswith("https://www.google.com/url") or url.startswith("/url?"):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("q")
        return q[0] if q else url
    return url


def extract_blog_urls(html: str, limit: int = 10) -> list[str]:
    """검색 결과 HTML → 공개 블로그 글 URL(중복 제거, 순서 유지). 네이버 블로그는 모바일 본문 URL 로 정규화."""
    out: list[str] = []
    for raw in re.findall(r'href="([^"]+)"', html):
        u = _unwrap(raw.replace("&amp;", "&"))
        if not u.startswith("http") or any(s in u for s in _SKIP_HOSTS):
            continue
        m = _NAVER_BLOG_RE.search(u)
        if m:
            u = f"https://m.blog.naver.com/{m.group(1)}/{m.group(2)}"
        elif "naver.com" in u and "blog.me" not in u:  # 네이버 블로그/포스트는 글 번호가 있는 URL 만(프로필 홈 제외)
            continue
        elif not any(h in u for h in _BLOG_HOSTS):
            continue
        elif urllib.parse.urlparse(u).path in ("", "/"):
            continue
        if u not in out:
            out.append(u)
        if len(out) >= limit:
            break
    return out


def blog_fetch(keyword: str, http: Http | None = None, limit: int = 10) -> dict:
    """키워드 → {engine, posts:[{rank,title,url,markdown}], warnings}. markdown 은 구조 마커뿐(원문 없음)."""
    http = http or Http()
    q = urllib.parse.quote(keyword)
    urls: list[str] = []
    engine = "none"
    for eng, url in (("naver", f"https://search.naver.com/search.naver?ssc=tab.blog.all&query={q}"),
                     ("google", f"https://www.google.com/search?q={urllib.parse.quote(keyword + ' 후기')}&hl=ko&num=20")):
        html = http.get(url)
        found = extract_blog_urls(html, limit) if html else []
        if found:
            urls, engine = found, eng
            break
        if html:
            http.warnings.append(f"{eng} 검색 결과에서 블로그 URL 0건(마크업 변경 가능)")
    posts = []
    for u in urls:
        html = http.get(u)
        if not html:
            continue
        s = html_to_structure_md(html)
        if s["title"]:
            posts.append({"rank": len(posts) + 1, "url": u, **s})
    if urls and len(posts) < len(urls):
        http.warnings.append(f"글 {len(urls)}건 중 {len(posts)}건만 수집")
    return {"engine": engine, "posts": posts, "warnings": list(http.warnings)}


# ───────────────────────── 제품: 가격·스펙·후기·유튜브 메타 ─────────────────────────
_PRICE_RE = re.compile(r"(\d{1,3}(?:,\d{3})+)\s*원")


def _meta(html: str, prop: str) -> str:
    m = re.search(rf'<meta[^>]+(?:property|name)="{re.escape(prop)}"[^>]+content="([^"]*)"', html, re.I)
    return m.group(1).strip() if m else ""


def page_product_info(html: str) -> dict:
    """상품 링크 페이지 → name·가격(JSON-LD offers 또는 og/product 메타)."""
    name, price = _meta(html, "og:title"), None
    for blob in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            d = json.loads(blob)
        except ValueError:
            continue
        for node in (d if isinstance(d, list) else [d]):
            if isinstance(node, dict) and node.get("@type") == "Product":
                name = node.get("name") or name
                off = node.get("offers") or {}
                off = off[0] if isinstance(off, list) and off else off
                try:
                    price = int(float(off.get("lowPrice") or off.get("price")))
                except (TypeError, ValueError, AttributeError):
                    pass
    if price is None:
        try:
            price = int(float(_meta(html, "product:price:amount") or _meta(html, "og:price:amount")))
        except ValueError:
            pass
    return {"name": name, "price": price}


_DNW_NAME_RE = re.compile(r'<a[^>]+href="https://prod\.danawa\.com/info/\?pcode=(\d+)[^"]*"[^>]*>([^<]{4,120})</a>')


def parse_danawa(html: str) -> dict:
    """다나와 검색 결과 1위 상품 카드 → 상품명·최저가·스펙. 클래스명(해시)에 의존하지 않고 pcode 링크·'N원'·'키 : 값' 텍스트로 찾는다."""
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S)
    ms = list(_DNW_NAME_RE.finditer(body))
    if not ms:
        return {"name": "", "prices": [], "specs": {}}
    first = ms[0].group(1)
    seg_end = next((m.start() for m in re.finditer(r"pcode=(\d+)", body[ms[0].end():]) if m.group(1) != first), None)
    seg_end = ms[0].end() + seg_end if seg_end is not None else len(body)
    seg = body[ms[0].start():seg_end]
    prices = [int(x.replace(",", "")) for x in re.findall(r">\s*(\d{1,3}(?:,\d{3})+)\s*원\s*<", seg)]
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", seg))
    text = text.split("닫기")[0]
    kv: dict[str, str] = {}
    for k, v in re.findall(r"([가-힣A-Za-z\[\]()/x]{1,16}?)\s*:\s*([^/:]{1,30}?)(?=\s*/|\s*$)", text):
        k = k.strip("/ ")
        if k and k not in kv and len(kv) < 8:
            kv[k] = v.strip()
    return {"name": ms[0].group(2).strip(), "prices": [{"shop": "다나와", "price": min(prices)}] if prices else [], "specs": kv}


def parse_snippets(html: str, limit: int = 12) -> list[str]:
    """블로그 검색 결과의 공개 요약문(스니펫, 검색 목록에 노출되는 2줄) → 후기 한 줄 목록. 100자 이내로 자른다."""
    raw = re.findall(r'<a[^>]+class="[^"]*ugc-ellipsis[^"]*"[^>]*>(.*?)</a>', html, re.S)
    raw += re.findall(r'class="[^"]*(?:dsc_txt|total_dsc)[^"]*"[^>]*>(.*?)</', html, re.S)
    out = []
    for r in raw:
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", r)).strip()
        if len(t) >= 15 and t not in out:
            out.append(t[:100])
    return out[:limit]


_VIEW_UNITS = {"천": 1_000, "만": 10_000, "억": 100_000_000}


def parse_views(text: str) -> int:
    m = re.search(r"([\d.,]+)\s*([천만억])?", text or "")
    if not m:
        return 0
    try:
        return int(float(m.group(1).replace(",", "")) * _VIEW_UNITS.get(m.group(2), 1))
    except ValueError:
        return 0


def parse_youtube(html: str, limit: int = 12) -> list[dict]:
    """유튜브 검색 HTML 의 ytInitialData → [{title, views}] (공개 메타만)."""
    m = re.search(r"ytInitialData\s*=\s*(?=\{)", html)
    if not m:
        return []
    try:
        data, _ = json.JSONDecoder().raw_decode(html[m.end():])
    except ValueError:
        return []
    out: list[dict] = []

    def walk(n):
        if isinstance(n, dict):
            vr = n.get("videoRenderer")
            if vr:
                title = "".join(r.get("text", "") for r in vr.get("title", {}).get("runs", []))
                vt = vr.get("viewCountText", {})
                if title:
                    out.append({"title": title[:80], "views": parse_views(vt.get("simpleText") or "")})
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(data)
    return out[:limit]


def product_fetch(target: str, http: Http | None = None) -> dict:
    """제품 키워드 또는 상품 링크 → seed 형태 dict(+warnings). 비어 있는 키는 아예 넣지 않는다(seed 를 덮지 않도록)."""
    http = http or Http()
    kw, direct_price = target, None
    if target.startswith(("http://", "https://")):
        html = http.get(target)
        info = page_product_info(html) if html else {}
        kw = info.get("name") or ""
        direct_price = info.get("price")
        if not kw:
            http.warnings.append("상품 링크에서 제품명 추출 실패 — 키워드로 직접 입력 필요")
            return {"warnings": list(http.warnings)}
    q = urllib.parse.quote(kw)
    out: dict = {"name": kw}
    d = http.get(f"https://search.danawa.com/dsearch.php?query={q}")
    dn = parse_danawa(d) if d else {}
    if d and not dn.get("prices"):
        http.warnings.append("다나와 최저가 0건(마크업 변경/결과 없음)")
    prices = list(dn.get("prices", []))
    if direct_price:
        prices.append({"shop": "입력링크", "price": direct_price})
    if prices:
        out["prices"] = prices
    if dn.get("name") and kw == target:  # 링크 입력이면 링크의 제품명 유지, 키워드면 1위 상품명으로 구체화
        out["name"] = dn["name"]
    if dn.get("specs"):
        out["specs"] = dn["specs"]
    s = http.get(f"https://search.naver.com/search.naver?ssc=tab.blog.all&query={urllib.parse.quote(kw + ' 후기 단점')}")
    snip = parse_snippets(s) if s else []
    if s and not snip:
        http.warnings.append("후기 스니펫 0건")
    if snip:
        out["reviews"] = snip
    vids: list[dict] = []
    for label, qq in (("유튜브", kw), ("쇼츠", f"{kw} shorts")):
        y = http.get(f"https://www.youtube.com/results?search_query={urllib.parse.quote(qq)}")
        got = parse_youtube(y) if y else []
        if y and not got:
            http.warnings.append(f"{label} 검색 메타 0건(마크업 변경)")
        vids += [v for v in got if v["title"] not in {x["title"] for x in vids}]
    if vids:
        out["competitor_videos"] = sorted(vids, key=lambda v: -v["views"])[:12]
    out["warnings"] = list(http.warnings)
    return out
