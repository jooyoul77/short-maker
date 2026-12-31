"""실측 수집: 제미나이 검색 그라운딩 → 실패 시 Google News RSS. 쿠팡 재고·가격은 슬롯당 최대 3건."""
from __future__ import annotations

import html as htmllib
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import config, slots

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
QUERY = {
    "info": "{kw} 국내 가격·사용법·단점·주의점 (오늘 기준 확인된 사실만)",
    "foreign": "{kw} 일본·미국에서 뜬 이유, 현지 가격, 한국 판매가, 오늘 원/엔·원/달러 환율",
    "revenue": "{kw} 가격대 비교 (정가, 전력, 크기 등 확인된 스펙)",
    "magazine": "{kw} 이번 시즌 추천 아이템 정보와 가격",
    "it": "{kw} 관련 공식 문서·릴리스 노트·벤더 가이드에서 확인되는 최신 버전, 설정 방법, 주의점, 장애 사례 (한국어 요약, 출처 포함)",
    "econ": "어제 미국 증시 마감 지수(다우·S&P500·나스닥), 미 10년물 금리, 원/달러 환율, 국제유가, 금값, 이번 주 주요 경제 일정, 그리고 오늘 시장의 핵심 이슈 1개 ({kw} 관련)",
}


def _mask(s: str) -> str:
    return re.sub(r"(key=)[^&\s\"']+", r"\1***", str(s))


def gemini_grounded(query: str, *, api_key: str | None = None, model: str = "gemini-3.5-flash-lite", opener=urllib.request.urlopen,
                    timeout: int = 60) -> dict:
    try:
        from studio import gemini_text
        key = api_key or gemini_text.api_key()
        chain = [model] + [m for m in gemini_text.models() if m != model][:1]
    except Exception:
        key, chain = api_key or config.get_env("GEMINI_API_KEY"), [model]
    if not key:
        return {"ok": False, "text": "", "urls": [], "error": "GEMINI_API_KEY 미설정"}
    body = {"contents": [{"parts": [{"text": query + "\n수치는 출처에 있는 것만, 한국어 12줄 이내 사실 요약으로 답하라. 출처에 없는 수치는 쓰지 마라."}]}],
            "tools": [{"google_search": {}}], "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048}}
    k2 = (os.environ.get("GEMINI_API_KEY_2") or config.get_env("GEMINI_API_KEY_2") or "").strip()  # 429(한도) 시 둘째 키로 1회 회전(환경변수 또는 설정 파일)
    keys = [key] + ([k2] if k2 and k2 != key else [])
    err = ""
    for kk in keys:
        for m in chain:
            req = urllib.request.Request(GEMINI_URL.format(model=m), data=json.dumps(body).encode("utf-8"), method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": kk})
            try:
                with opener(req, timeout=timeout) as r:
                    d = json.loads(r.read().decode("utf-8"))
                cand = (d.get("candidates") or [{}])[0]
                text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
                chunks = cand.get("groundingMetadata", {}).get("groundingChunks", [])
                urls = [c.get("web", {}).get("uri") for c in chunks if c.get("web", {}).get("uri")]
                if text.strip():
                    return {"ok": True, "text": text.strip(), "urls": urls, "error": None, "model": m}
                err = "빈 응답"
            except Exception as e:
                err = _mask(f"{type(e).__name__}: {e}")[:200]
        if "429" not in err:
            break
    return {"ok": False, "text": "", "urls": [], "error": err}


def news_rss(keyword: str, *, opener=urllib.request.urlopen, limit: int = 8) -> dict:
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": keyword, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    try:
        with opener(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            root = ET.fromstring(r.read())
        items = root.findall(".//item")[:limit]
        lines = [f"{i.findtext('title', '')}" for i in items]
        dates = []
        for i in items:   # #8053618984: 기사 날짜(RFC822 pubDate) → ISO. 시점 게이트가 쓴다
            try:
                from email.utils import parsedate_to_datetime
                dates.append(parsedate_to_datetime(i.findtext("pubDate", "")).date().isoformat())
            except Exception:
                dates.append("")
        return {"ok": bool(lines), "text": "\n".join(lines), "urls": [i.findtext("link", "") for i in items], "dates": dates, "error": None}
    except Exception as e:
        return {"ok": False, "text": "", "urls": [], "error": _mask(f"{type(e).__name__}: {e}")[:200]}


def stock_check(items: list[dict], *, checker=None, delay: bool = True, sleep=time.sleep, max_items: int = 3) -> tuple[list[dict], int]:
    """-> (확인된 상품, 차단 건수). 요청 전 60±30초 지터."""
    if checker is None:
        from studio.tools.coupang_fetch import check_stock
        checker = check_stock
    ok, blocked = [], 0
    for i, it in enumerate(items[:max_items]):
        if delay and i:
            sleep(60 + random.uniform(-30, 30))
        try:
            r = checker(it.get("shortlink") or it.get("url"))
        except Exception:
            r = {"availability": "unknown", "blocked": False}
        if r.get("blocked") or r.get("availability") == "blocked":
            blocked += 1
            continue
        merged = dict(it)
        if r.get("price"):
            merged["price"] = r["price"]
        merged["availability"] = r.get("availability", "unknown")
        if merged["availability"] in ("sold_out", "ended"):
            continue
        ok.append(merged)
    return ok, blocked


# #389 주방·욕실 설치 여유 기준(제품 사실이 아니라 집 기준값). 글은 이 값과 제품 크기를 비교해 '놓을 자리'를 말한다.
INSTALL_REF = {"counter_depth_cm": 60, "upper_cabinet_depth_cm": 35, "wall_gap_cm": 5, "shelf_depth_cm": 25,
               "source": "가정용 싱크대 표준 모듈 600mm(상판 깊이 60cm·상부장 35cm), 벽면 여유 5cm, 욕실 선반 깊이 25cm"}

SPEC_QUERY = ("{names} 각 제품의 실제 크기(가로×세로×높이 cm), 용량(L), 무게(kg), 소음(dB)을 제품별 한 줄로. "
              "출처에 없으면 '미확인'이라고만 써라. 수치를 지어내지 마라.")


def spec_grounded(products: list[dict], *, grounder=None) -> dict:
    """수익형 2차 규격 그라운딩. 실패·예외는 삼키고 {"text":"","ok":False}."""
    try:
        names = ", ".join(str(p.get("name", "")) for p in products if p.get("name"))
        if not names:
            return {"text": "", "ok": False}
        g = (grounder or gemini_grounded)(SPEC_QUERY.format(names=names))
        text = str(g.get("text", "") or "") if isinstance(g, dict) else ""
        return {"text": text, "ok": bool(g.get("ok")) and bool(text)}
    except Exception:
        return {"text": "", "ok": False}


# ------------------------------------------------------------------ 상위 정보성 블로그 참고 (#399)
# 2026-12-17 실측: search.naver.com 블로그 탭 200(42만 자)에서 `blog.naver.com/{id}/{logNo}` 280건 파싱,
# m.blog.naver.com/{id}/{logNo} 200(12만 자)로 본문 확인. 전문은 쓰지 않고 **소제목 후보만** 뽑는다.
BLOG_SEARCH = "https://search.naver.com/search.naver?ssc=tab.blog.all&sm=tab_jum&query={q}"
POST_URL = "https://m.blog.naver.com/{blog}/{log_no}"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9", "Referer": "https://blog.naver.com/"}
BLOCK_WORDS = ("비정상적인 접근", "자동입력 방지", "일시적으로 제한", "captcha")
# 공식·대형 블로그 성격의 아이디 조각(휴리스틱). 여기에 걸리면 '일반 블로거가 뚫기 어려운 키워드'로 본다.
BIG_BLOG_HINTS = ("naver", "kakao", "toss", "kb", "shinhan", "woori", "hana", "ibk", "nonghyup", "samsung",
                  "lg", "sk", "hyundai", "lotte", "coupang", "gmarket", "11st", "gov", "korea", "news",
                  "daily", "times", "press", "official", "brand", "insu", "card", "bank", "capital",
                  "securities", "mart", "dept", "care", "lab", "clinic", "hospital", "edu", "academy")
BIG_TITLE_HINTS = ("[공식]", "공식 블로그", "보도자료", "보도 참고", "정책 브리핑", "카드뉴스")


def _fetch(url: str, opener=urllib.request.urlopen, timeout: int = 20) -> str:
    with opener(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def parse_blog_search(page: str, limit: int = 5) -> list[dict]:
    """블로그 검색 결과 HTML → [{title, url, blog}]. 같은 글은 한 번만."""
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="(https://blog\.naver\.com/([A-Za-z0-9_\-]+)/(\d{6,}))[^"]*"[^>]*>(.*?)</a>',
                         page or "", re.S):
        url, blog, inner = m.group(1), m.group(2), m.group(4)
        if url in seen:
            continue
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", inner)).strip()
        title = re.sub(r"\s*새 창 열림\s*$", "", htmllib.unescape(title)).strip()
        if not title or len(title) < 4:
            continue
        seen.add(url)
        out.append({"title": title[:120], "url": url, "blog": blog})
        if len(out) >= limit:
            break
    return out


def blog_search(keyword: str, limit: int = 5, opener=urllib.request.urlopen, timeout: int = 20) -> list[dict]:
    """네이버 블로그 검색 상위 글. 실패·차단은 빈 목록(파이프라인을 막지 않는다)."""
    try:
        page = _fetch(BLOG_SEARCH.format(q=urllib.parse.quote(str(keyword))), opener, timeout)
    except Exception:
        return []
    if len(page) < 2000:
        return []
    # 차단 문구는 '짧은 응답'에서만 차단으로 본다 — 정상 결과 페이지에도 스크립트에 captcha 문자열이 있다(실측 12-17).
    if len(page) < 30000 and any(w in page for w in BLOCK_WORDS):
        return []
    return parse_blog_search(page, limit)


def _post_area(page: str) -> str:
    """네이버 블로그 HTML 에서 본문 영역만 잘라낸다(상단 메뉴·스크립트 제외)."""
    page = page or ""
    i = page.find('class="se-main-container"')
    if i > 0:
        j = page.find(">", i)
        return page[j + 1:j + 300000] if j > 0 else page[i:i + 300000]
    return page


def parse_post_lines(page: str, max_lines: int = 12) -> list[str]:
    """본문 HTML → 소제목 후보(짧은 줄)만. 문장을 통째로 가져오지 않는다(복사 방지)."""
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", _post_area(page), flags=re.S | re.I)
    t = re.sub(r"<br\s*/?>|</p>|</div>|</h\d>|</li>", "\n", t, flags=re.I)
    txt = htmllib.unescape(re.sub(r"<[^>]+>", "\n", t))
    out, seen = [], set()
    for ln in txt.split("\n"):
        s = re.sub(r"\s+", " ", ln).strip(" \u200b")
        if not (2 <= len(s) <= 40) or s in seen:
            continue
        if not re.search(r"[가-힣A-Za-z]", s) or re.search(r"[=<>{}]", s) or s.startswith('"'):
            continue
        # 소제목 후보: 번호·기호로 시작하거나, 마침표로 끝나지 않는 짧은 줄
        if re.match(r"^(?:[0-9]{1,2}[.)]|[▶📍📌✅✏️📋✔️■□·-]|Chapter)", s) or not s.endswith((".", "다", "요", "죠", "까")):
            seen.add(s)
            out.append(s[:40])
        if len(out) >= max_lines:
            break
    return out


def mobile_url(url: str) -> str:
    """blog.naver.com/{id}/{logNo} 는 프레임 껍데기만 온다 → m.blog 로 바꿔 본문을 받는다."""
    m = re.match(r"https?://blog\.naver\.com/([A-Za-z0-9_\-]+)/(\d{6,})", str(url or ""))
    return f"https://m.blog.naver.com/{m.group(1)}/{m.group(2)}" if m else str(url or "")


def post_lines(url: str, opener=urllib.request.urlopen, timeout: int = 20, max_lines: int = 12) -> list[str]:
    try:
        return parse_post_lines(_fetch(mobile_url(url), opener, timeout), max_lines)
    except Exception:
        return []


def post_chars(url: str, opener=urllib.request.urlopen, timeout: int = 20) -> int:
    """본문 대략 글자수(상위 글 수준을 참고하기 위한 값). 실패는 0."""
    try:
        page = _fetch(mobile_url(url), opener, timeout)
    except Exception:
        return 0
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", _post_area(page), flags=re.S | re.I)
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t))
    return max(0, len(txt))


def _is_big(post: dict) -> bool:
    blog = str(post.get("blog") or "").lower()
    title = str(post.get("title") or "")
    return any(h in blog for h in BIG_BLOG_HINTS) or any(h in title for h in BIG_TITLE_HINTS)


def crowded(posts: list[dict], threshold: float = 0.75) -> dict:
    """상위 글이 공식·대형 블로그로만 차 있으면 crowded — 일반 블로거가 뚫기 어려운 키워드."""
    n = len(posts or [])
    big = sum(1 for p in posts or [] if _is_big(p))
    ratio = round(big / n, 2) if n else 0.0
    return {"official_ratio": ratio, "big": big, "total": n, "crowded": bool(n >= 3 and ratio >= threshold)}


def ref_brief(keyword: str, limit: int = 3, *, searcher=None, line_fetcher=None, chars_fetcher=None) -> dict:
    """상위 정보성 블로그 2~3개의 제목·소제목 구조를 모은다. 문장 복사 금지용으로 outline 만 담는다."""
    searcher = searcher or (lambda kw, limit=limit: blog_search(kw, limit))
    line_fetcher = line_fetcher or post_lines
    chars_fetcher = chars_fetcher or post_chars
    try:
        found = (searcher(keyword, limit) or [])[:limit]
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "keyword": keyword, "posts": [], "titles": [], "top_chars": 0,
                "error": f"{type(e).__name__}", "crowded": {}}
    if not found:
        return {"ok": False, "keyword": keyword, "posts": [], "titles": [], "top_chars": 0,
                "error": "empty", "crowded": {}}
    posts = []
    for p in found:
        try:
            lines = line_fetcher(p["url"]) or []
        except Exception:  # noqa: BLE001
            lines = []
        posts.append({**p, "outline": lines[:8]})
    try:
        sizes = [chars_fetcher(p["url"]) for p in posts]
    except Exception:  # noqa: BLE001
        sizes = []
    sizes = [s for s in sizes if s]
    return {"ok": True, "keyword": keyword, "posts": posts, "titles": [p["title"] for p in posts],
            "top_chars": int(sum(sizes) / len(sizes)) if sizes else 0, "error": "",
            "crowded": crowded(posts)}


def web_search(keyword: str, *, limit: int = 6, searcher=None) -> dict:
    """ddgs 웹 검색(무료·키 불필요) → news_rss 와 같은 모양 {"ok","text","urls","dates","error"}. 줄 = `제목 — 요약`."""
    try:
        if searcher is None:
            from ddgs import DDGS
            searcher = lambda q, n: DDGS().text(q, region="kr-kr", max_results=n)   # noqa: E731
        lines, urls = [], []
        for r in (searcher(keyword, limit) or []):
            t, u = str(r.get("title") or "").strip(), str(r.get("href") or "").strip()
            body = " ".join(str(r.get("body") or "").split())[:160]
            if t and u:
                lines.append(f"{t} — {body}" if body else t)
                urls.append(u)
        return {"ok": bool(lines), "text": "\n".join(lines), "urls": urls, "dates": [], "error": None}
    except Exception as e:
        return {"ok": False, "text": "", "urls": [], "dates": [], "error": _mask(f"{type(e).__name__}: {e}")[:200]}


PERSPECTIVES = (("설치·설정", "설치 설정 방법 명령어"), ("비교·대안", "비교 대안 차이 장단점"),
                ("장애·주의", "문제 해결 오류 주의사항 한계"), ("비용·도입", "라이선스 비용 도입 사례 요구사항"))


CMD_PERSPECTIVE = ("명령어·예제", "명령어 예제 설정 예시 command example config")


def perspectives() -> tuple:
    """기본 4관점. BLOG_FACTS_CMDS=1 이면 독자가 따라 할 명령어·설정 예제 관점을 더한다(실험: 구체행동 늘리기)."""
    return PERSPECTIVES + (CMD_PERSPECTIVE,) if config.get_env("BLOG_FACTS_CMDS", "1") != "0" else PERSPECTIVES


def perspective_search(keyword: str, *, web=web_search, per: int = 3, sleep=time.sleep) -> dict:
    """STORM식 관점별 조사(개선안 B2): 관점마다 따로 검색해 `[관점: 이름]` 덩어리로 묶는다. 앞 관점에 이미 나온 URL 은 뺀다.
    -> {"text","urls","names"}; 결과가 없는 관점은 건너뛴다."""
    seen, blocks, urls, names = set(), [], [], []
    for name, suffix in perspectives():
        w = web(f"{keyword} {suffix}", limit=per + 2)
        if not w.get("ok"):          # ddgs 가 연속 호출에서 가끔 빈 결과를 준다 → 잠깐 쉬고 1번만 다시
            sleep(1.5)
            w = web(f"{keyword} {suffix}", limit=per + 2)
        if not w.get("ok"):
            continue
        lines = []
        for ln, u in zip(w["text"].splitlines(), w["urls"]):
            if u not in seen and len(lines) < per:
                seen.add(u)
                lines.append(ln)
                urls.append(u)
        if lines:
            blocks.append(f"[관점: {name}]\n" + "\n".join(lines))
            names.append(name)
    return {"text": "\n\n".join(blocks), "urls": urls, "names": names}


def alt_queries(keyword: str, limit: int = 3) -> list[str]:
    """웹 검색이 빈 결과일 때 쓸 대체 검색어: 끝 단어를 하나씩 뺀 것 → '<키워드> 방법'. 중복 없이 최대 limit 개."""
    words = keyword.split()
    out = [" ".join(words[:n]) for n in range(len(words) - 1, 0, -1)] + [f"{keyword} 방법"]
    seen, res = {keyword}, []
    for q in out:
        if q not in seen:
            seen.add(q)
            res.append(q)
    return res[:limit]


def collect(slot: str, kind: str, keyword: str, day: str, *, grounder=gemini_grounded, rss=news_rss, web=web_search,
            products: list[dict] | None = None, stock=stock_check, extra: dict | None = None,
            ref_getter=None) -> dict:
    warnings = []
    q = QUERY.get("it" if slots.is_it_slot(slot) else kind, QUERY["info"]).format(kw=keyword)
    g = grounder(q)
    source = "grounding"
    if not g.get("ok"):
        g = rss(keyword)
        source = "rss"
        if not g.get("ok"):
            source = "none"
    if config.get_env("BLOG_FACTS_DDGS", "1" if slots.is_it_slot(slot) else "0") == "1" and (source != "grounding" or len(g.get("text", "")) < 400):
        w = web(keyword)
        if not w.get("ok"):          # ddgs 가 특정 문구에 결과 0건을 주기도 한다(예: "rsync 오류 해결"은 비고 "rsync 오류"는 됨) → 쉬고 검색어를 줄여 가며 재시도
            for alt in alt_queries(keyword):
                time.sleep(float(config.get_env("BLOG_FACTS_RETRY_SLEEP", "2") or 0))
                w = web(alt)
                if w.get("ok"):
                    warnings.append("web_retry_ok")
                    break
        # 개선안 B(기본 꺼짐): 근거가 없거나 얇을 때 웹 검색 결과로 보강
        if config.get_env("BLOG_FACTS_PERSPECTIVES", "1") != "0" and w.get("ok"):      # 개선안 B2: 관점별 추가 조사(기본 켜짐, 0 이면 끔)
            pv = perspective_search(keyword, web=lambda q, limit=5: web_search(q, limit=limit))   # 테스트는 facts.web_search 를 바꿔 끼운다
            if pv["names"]:
                w = {**w, "text": w["text"] + "\n\n" + pv["text"], "urls": w["urls"] + pv["urls"]}
                warnings.append("perspectives:" + "/".join(pv["names"]))
        if w.get("ok"):
            g = {**g, "ok": True, "text": (str(g.get("text") or "") + "\n" + w["text"]).strip(), "urls": list(g.get("urls") or []) + w["urls"]}
            warnings.append("web_facts_added")
            if source == "none":
                source = "web"
        else:
            warnings.append("web_facts_failed")
    if source == "none":
        warnings.append("facts_empty")
    facts = {"slot": slot, "day": day, "keyword": keyword, "source": source, "summary": g.get("text", ""),
             "sources": [u for u in g.get("urls", []) if u][:10], "products": [], "warnings": warnings,
             "source_dates": [x for x in (g.get("dates") or []) if x][:10]}
    if extra:
        facts.update(extra)
    if products:
        ok, blocked = stock(products)
        facts["products"] = ok
        if blocked >= 2:
            warnings.append("coupang_blocked")
            facts["products"] = []
    if kind == "info" and ((extra or {}).get("ref") or ref_getter):   # #399: 상위 정보성 블로그 구조 참고(복사 금지)
        ref = (extra or {}).get("ref") or ref_getter(keyword)
        facts["ref"] = ref
        if not ref.get("ok"):
            warnings.append("ref_empty")
        elif (ref.get("crowded") or {}).get("crowded"):
            warnings.append("keyword_official_dominated")
    if kind == "revenue":
        facts["install_ref"] = dict(INSTALL_REF)
    if kind == "revenue" and facts["products"]:
        sp = spec_grounded(facts["products"], grounder=grounder)
        facts["spec_text"], facts["spec_ok"] = sp["text"], sp["ok"]
        if not sp["ok"]:
            warnings.append("spec_missing")
    config.write_json(config.FACTS / f"{day}_{slot}_facts.json", facts)
    return facts
