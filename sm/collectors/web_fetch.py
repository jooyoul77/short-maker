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


def _card_from(body: str, m: "re.Match", seg_end: int) -> dict:
    seg = body[m.start():seg_end]
    prices = [int(x.replace(",", "")) for x in re.findall(r">\s*(\d{1,3}(?:,\d{3})+)\s*원\s*<", seg)]
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", seg))
    text = text.split("닫기")[0]
    kv: dict[str, str] = {}
    for k, v in re.findall(r"([가-힣A-Za-z\[\]()/x]{1,16}?)\s*:\s*([^/:]{1,30}?)(?=\s*/|\s*$)", text):
        k = k.strip("/ ")
        if k and k not in kv and len(kv) < 8:
            kv[k] = v.strip()
    tags = [re.sub(r"^\[주요특징\]\s*", "", x).strip() for x in text.split(" / ")]
    tags = [x for x in tags[1:] if x and ":" not in x and len(x) <= 20][:12]
    if tags and len(kv) < 8:
        kv["주요특징"] = ", ".join(tags[:5])
    wash = next((x for x in tags if "세탁" in x), None)
    if wash and "세탁" not in kv:
        kv["세탁"] = wash.replace("드럼 ", "드럼")
    return {"name": m.group(2).strip(), "prices": [{"shop": "다나와", "price": min(prices)}] if prices else [], "specs": kv, "text": text}


def parse_danawa_cards(html: str, limit: int = 10) -> list[dict]:
    """다나와 검색 결과 → 상품 카드 목록(상품명·최저가·스펙·카드 전체 텍스트). 클래스명(해시)에 의존하지 않는다."""
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html, flags=re.S)
    first_pos: dict[str, int] = {}
    for m in re.finditer(r"pcode=(\d+)", body):
        first_pos.setdefault(m.group(1), m.start())
    bounds = sorted(first_pos.values()) + [len(body)]
    seen, out = set(), []
    for m in _DNW_NAME_RE.finditer(body):
        if m.group(1) in seen:
            continue
        seen.add(m.group(1))
        end = next(x for x in bounds if x > first_pos[m.group(1)])
        out.append(_card_from(body, m, end))
        if len(out) >= limit:
            break
    return out


MIN_SPECS = 2
META_SPEC_KEYS = ("모델명", "상품명", "제조사", "브랜드", "등록월", "제품번호", "색상")  # 구매 판단에 쓸 수 없는 식별 항목


def real_specs(specs: dict) -> dict:
    return {k: v for k, v in specs.items() if not any(m in k for m in META_SPEC_KEYS)}


def _norm(t: str) -> str:
    return re.sub(r"[\s\-_/·,.()\[\]]+", "", t or "").lower()


SYN = {"카본": ["탄소", "carbon"], "매트": ["전기요", "전기매트", "장판"], "워셔블": ["세탁", "washable"], "무선": ["코드리스"]}


def _tok_hit(tok: str, hay: str) -> bool:
    """토큰이 본문에 있거나(동의어 포함), 합성어(예: 카본매트)면 구성 요소가 모두 있다."""
    if tok in hay or any(_norm(a) in hay for a in SYN.get(tok, [])):
        return True
    parts = [k for k in SYN if k in tok]
    return len(parts) >= 2 and "".join(parts) == tok and all(_tok_hit(p, hay) for p in parts)


def query_variants(keyword: str) -> list[str]:
    """다나와 검색어 후보: 원문 → 카테고리어 동의어 치환(카본매트→탄소 전기요) → 전부 치환. 중복 제거, 최대 4개."""
    cat = {k: SYN[k][0] if k != "매트" else "전기요" for k in ("카본", "매트") if k in SYN}
    rep = lambda text, keys: re.sub("|".join(keys), lambda m: " " + SYN[m.group(0)][0] + " ", text) if any(k in text for k in keys) else text  # noqa: E731
    v1 = " ".join(rep(keyword, list(cat)).split())
    v2 = " ".join(rep(keyword, list(SYN)).split())
    core = [t for t in v1.split() if t not in ("탄소", "전기요")]
    v3 = " ".join([t for t in v1.split() if t in ("탄소", "전기요")] + core)
    return list(dict.fromkeys(q for q in (keyword, v1, v3, v2) if q))[:4]


def keyword_tokens(keyword: str) -> list[str]:
    """입력 키워드의 핵심 토큰(공백 분리, 2자 이상). 예: '워셔블 카본매트' → ['워셔블','카본매트']."""
    return [t for t in (_norm(x) for x in re.split(r"\s+", keyword or "")) if len(t) >= 2]


def match_score(card: dict, keyword: str) -> tuple[float, list[str]]:
    """(일치 토큰 비율, 빠진 토큰). 상품명+카드 텍스트(공백 제거)에서 토큰 포함 여부로 판정."""
    toks = keyword_tokens(keyword)
    if not toks:
        return 1.0, []
    hay = _norm(card.get("name", "") + " " + card.get("text", ""))
    miss = [t for t in toks if not _tok_hit(t, hay)]
    return (len(toks) - len(miss)) / len(toks), miss


def pick_card(cards: list[dict], keyword: str, warnings: list[str] | None = None) -> dict:
    """키워드 토큰 전부 일치 + 구매 판단용 스펙 MIN_SPECS 개 이상인 카드 중 상품명에 토큰이 많이 박힌 순 → 스펙 많은 순.
    없으면 빈 dict(엉뚱한 상품 선택 방지)."""
    warnings = warnings if warnings is not None else []
    if not cards:
        return {}
    scored = [(match_score(c, keyword), c) for c in cards]
    full = [c for (r, _), c in scored if r == 1.0]
    lit = lambda c: sum(1 for t in keyword_tokens(keyword) if t in _norm(c.get("name", "")))  # noqa: E731
    ok = sorted((c for c in full if len(real_specs(c.get("specs", {}))) >= MIN_SPECS),
                key=lambda c: (-lit(c), -len(real_specs(c["specs"])), bool(c.get("prices")) is False))
    if ok:
        return ok[0]
    if full:
        warnings.append(f"키워드 일치 상품은 있으나 스펙 {MIN_SPECS}개 미만: {full[0]['name'][:30]}")
    else:
        best = max(scored, key=lambda x: x[0][0])
        warnings.append(f"다나와 상위 {len(cards)}건 중 키워드 토큰 전부 일치 0건(최근접 '{best[1]['name'][:30]}' 누락 {best[0][1]}) — 선택 안 함")
    return {}


def parse_danawa(html: str, keyword: str | None = None) -> dict:
    """1위 상품(keyword 가 있으면 토큰 일치·스펙 검증을 통과한 상품)의 상품명·최저가·스펙."""
    cards = parse_danawa_cards(html)
    c = pick_card(cards, keyword) if keyword else (cards[0] if cards else {})
    return {"name": c.get("name", ""), "prices": c.get("prices", []), "specs": c.get("specs", {})}


_LEAD_FRAG = re.compile(r"^(?:[,)\]·…]|\.{2,}|(?:은|는|이|가|을|를|에|에서|의|와|과|도|만|으로|로|다|요|고|며|만한|까지|부터|에는|에도|으로는|라고|이라|하는|한다|했던)\s|\S{1,4},\s)")
_TAIL_FRAG = re.compile(r"(?:…|\.{2,}|[,·(\[]|(?:고|며|서|는|은|인데|지만|는데|면|해|한|된|을|를|의|에|와|과|도|만|로|으로|에서|인|할|하는|보다|다가|려다|이나|거나|라서))$")
_TITLEISH = re.compile(r"(사용후기|장단점|후기 및|리뷰 및|추천\s*TOP|^추천,|네이버 블로그|:\s*네이버|\d+가지|BEST)", re.I)
_PREDICATE = re.compile(r"(다|요|죠|네|음|함|임|듯|까)$|(니다|어요|아요|했어|였어)")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|(?<=[다요죠네])\s+(?=[가-힣A-Za-z])")


_BOILER = re.compile(r"(naver\.me|포스팅|수수료|쇼핑 커넥트|협찬|광고|구매 ?링크|할인 ?코드|쿠폰|클릭|http)")
_ELLIPSIS = re.compile(r"…|\.{3,}")


def _sentences(t: str) -> list[str]:
    return [p.strip() for p in _SENT_SPLIT.split(t) if p.strip()]


def clean_review_sentences(text: str, strict: bool = False) -> list[str]:
    """블로그 스니펫(중간에서 잘린 조각 포함) → 완결 문장만.

    - '…'/'...' 앞 문장(뒤가 잘림)과 뒤 문장(앞이 잘림)은 버린다. 8~60자, 광고·링크 상투구·글 제목 조각 제외.
    - strict=True(웹 수집용): 서술어(다/요/죠/네/음)로 끝나는 문장만 남긴다.
    """
    t = re.sub(r"\s+", " ", str(text)).strip()
    chunks = _ELLIPSIS.split(t)
    out = []
    for ci, chunk in enumerate(chunks):
        parts = _sentences(chunk)
        if ci < len(chunks) - 1 and parts:  # 이 조각 뒤에 말줄임 → 마지막 문장은 잘림
            parts = parts[:-1]
        if ci > 0 and parts:  # 말줄임 뒤 → 첫 문장은 앞이 잘림
            parts = parts[1:]
        for i, p in enumerate(parts):
            if i == 0 and ci == 0 and _LEAD_FRAG.match(p):
                continue
            p = p.rstrip(" .!?")
            if (_TAIL_FRAG.search(p) or not 8 <= len(p) <= 60 or _TITLEISH.search(p) or _BOILER.search(p)
                    or (strict and not _PREDICATE.search(p))):
                continue
            out.append(p)
    return out


def dedupe_sentences(items: list[str], shingle: int = 10) -> list[str]:
    """공백 제거 후 10자 연속 일치(또는 포함)하는 문장은 하나만 남긴다."""
    out: list[str] = []
    seen: list[str] = []
    for it in items:
        n = _norm(it)
        if any(n in o or o in n or any(n[i:i + shingle] in o for i in range(max(len(n) - shingle + 1, 0))) for o in seen):
            continue
        seen.append(n)
        out.append(it)
    return out


def parse_snippets(html: str, limit: int = 12) -> list[str]:
    """블로그 검색 결과 스니펫 → 완결 문장 후기 목록(중복 제거). 잘린 조각은 버린다."""
    raw = re.findall(r'<a[^>]+class="[^"]*ugc-ellipsis[^"]*"[^>]*>(.*?)</a>', html, re.S)
    raw += re.findall(r'class="[^"]*(?:dsc_txt|total_dsc)[^"]*"[^>]*>(.*?)</', html, re.S)
    sents: list[str] = []
    for r in raw:
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", r)).strip()
        sents += clean_review_sentences(t, strict=True)
    return dedupe_sentences(sents)[:limit]


_VIEW_UNITS = {"천": 1_000, "만": 10_000, "억": 100_000_000}


def parse_views(text: str) -> int:
    m = re.search(r"([\d.,]+)\s*([천만억])?", text or "")
    if not m:
        return 0
    try:
        return int(float(m.group(1).replace(",", "")) * _VIEW_UNITS.get(m.group(2), 1))
    except ValueError:
        return 0


def parse_duration(text: str) -> int:
    """'0:45'·'1:02:03' → 초. 없으면 0."""
    try:
        parts = [int(x) for x in (text or "").split(":")]
    except ValueError:
        return 0
    sec = 0
    for x in parts:
        sec = sec * 60 + x
    return sec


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
                    ln = (vr.get("lengthText") or {}).get("simpleText", "")
                    out.append({"title": title[:80], "views": parse_views(vt.get("simpleText") or ""),
                                "video_id": vr.get("videoId", ""), "duration": parse_duration(ln)})
            sl = n.get("shortsLockupViewModel")
            if sl:
                acc = sl.get("accessibilityText", "")
                vid = (((sl.get("onTap") or {}).get("innertubeCommand") or {}).get("reelWatchEndpoint") or {}).get("videoId", "")
                tm = re.match(r"(.*?),\s*조회수\s*([\d.,]+\s*[천만억]?)", acc)
                title = re.sub(r"\s*#\w+", "", tm.group(1) if tm else acc.split(" - ")[0]).strip()
                if title and vid:
                    out.append({"title": title[:80], "views": parse_views(tm.group(2)) if tm else 0, "video_id": vid, "duration": 0, "is_short": True})
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(data)
    return out[:limit]


def product_fetch(target: str, http: Http | None = None, analyzer: "Callable[[list[dict]], list[dict]] | None" = None) -> dict:
    """제품 키워드 또는 상품 링크 → seed 형태 dict(+warnings). 비어 있는 키는 아예 넣지 않는다(seed 를 덮지 않도록).

    analyzer(videos) → videos(+analysis/axes): 상위 쇼츠 컷·템포 분석. None 이면 기본(video_axes.analyze_top) 사용, 실패는 경고로만 남긴다.
    """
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
    cards: list[dict] = []
    got_html = False
    for qv in query_variants(kw):
        d = http.get(f"https://search.danawa.com/dsearch.php?query={urllib.parse.quote(qv)}")
        got_html = got_html or bool(d)
        names = {c["name"] for c in cards}
        cards += [c for c in (parse_danawa_cards(d) if d else []) if c["name"] not in names]
    dn = pick_card(cards, kw, http.warnings) if cards else {}
    if got_html and not cards:
        http.warnings.append("다나와 상품 카드 0건(마크업 변경/결과 없음)")
    elif dn and not dn.get("prices"):
        http.warnings.append("선택 상품 최저가 0건")
    prices = list(dn.get("prices", []))
    if direct_price:
        prices.append({"shop": "입력링크", "price": direct_price})
    if prices:
        out["prices"] = prices
    if dn.get("name") and kw == target:  # 링크 입력이면 링크의 제품명 유지, 키워드면 1위 상품명으로 구체화
        out["name"] = dn["name"]
    if dn.get("specs"):
        out["specs"] = real_specs(dn["specs"])
        # 비교표: 선택 상품 + 같은 검색의 다른 후보(스펙 2개 이상, 키워드 절반 이상 일치)
        rows = [{"name": dn["name"][:30], "specs": real_specs(dn["specs"])}]
        for c in cards:
            if c is not dn and len(real_specs(c.get("specs", {}))) >= MIN_SPECS and match_score(c, kw)[0] >= 0.5 and len(rows) < 3:
                rows.append({"name": c["name"][:30], "specs": real_specs(c["specs"])})
        if len(rows) >= 2:
            out["compare_rows"] = rows
    from sm.collectors.product_research import classify_review
    pool: list[str] = []
    saw_html = False
    last = kw.split()[-1] if kw.split() else kw  # 카테고리어(예: 카본매트) — 수식어가 붙은 키워드는 단점 글이 드물다
    for qq in (kw + " 후기 단점", last + " 단점", last + " 아쉬운 점 불편", kw + " 사용 후 불만", last + " 불편한 점 내돈내산", last + " 단점 솔직 후기"):
        s = http.get(f"https://search.naver.com/search.naver?ssc=tab.blog.all&query={urllib.parse.quote(qq)}")
        saw_html = saw_html or bool(s)
        pool += parse_snippets(s, limit=40) if s else []
    from sm.collectors.product_research import is_relevant
    toks = keyword_tokens(kw) + [a for t in keyword_tokens(kw) for a in SYN.get(t, [])]
    off = [w for w in ("온수", "가습", "보일러", "우유", "침대 프레임") if w not in kw]  # 다른 카테고리 후기 혼입 차단
    pool = [t for t in dedupe_sentences(pool) if is_relevant(t, toks) and not any(w in t for w in off)]
    pool.sort(key=lambda t: {"safety": 0, "con": 1, "pro": 2}.get(classify_review(t), 3))  # 단점·안전 문장 우선
    snip = pool[:16]
    if saw_html and not snip:
        http.warnings.append("후기 스니펫 0건(완결 문장 필터 후)")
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
        vids = sorted(vids, key=lambda v: -v["views"])[:12]
        try:
            if analyzer is None:
                from sm.analyzers import video_axes
                analyzer = lambda v: video_axes.analyze_top(v, warnings=http.warnings)  # noqa: E731
            vids = analyzer(vids)
        except Exception as e:  # 영상 분석 실패는 수집 전체를 막지 않는다
            http.warnings.append(f"영상 3축 분석 실패({type(e).__name__}: {str(e)[:60]})")
        out["competitor_videos"] = vids
    out["warnings"] = list(http.warnings)
    return out
