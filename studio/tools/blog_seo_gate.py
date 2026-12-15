"""블로그 발행 전 SEO 게이트 (결정론, LLM 0회).

- 블로거(blogger_0800): 길이·소제목·JSON-LD·내부링크·이미지 alt 를 본다.
- 네이버(naver_1030/1500/1930): AI 상투어·비교표·5단 구성·문단 길이·CTA 상한을 본다.
- 규칙 발상 출처: Agentic-SEO-Skill(MIT) 의 검사 항목을 stdlib 로 새로 구현. agentic-engineer-blog 는
  라이선스가 없어 코드를 쓰지 않고 발상만 참고했다(LICENSES.md).

CLI:
  python -m studio.tools.blog_seo_gate --file draft.json --slot blogger_0800 [--html x.html] [--json] [--strict]
  python -m studio.tools.blog_seo_gate --url <글 주소> --slot blogger_0800 [--json]
  python -m studio.tools.blog_seo_gate --selftest
rc: 0 정상 / 1 --strict 인데 block / 2 인자·파일 오류 / 4 네트워크 실패(--url)
check_article·gate·score_of 는 소켓을 열지 않는다. fetch_recent_posts 만 네트워크.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser

HOME = "https://infra-tech-kr.blogspot.com/"
FEED = HOME + "feeds/posts/default?alt=json&max-results={n}"
SITE_NAME = "숫자로 읽는 세상"
BLOGGER_SLOTS = {"blogger_0800"}
NAVER_SLOTS = {"naver_1030", "naver_1500", "naver_1930"}
DEFAULT_BANNED = ["결론적으로", "할 수 있습니다", "지금 바로 확인하세요", "놀라운 성능", "완벽한", "을 통해", "측면에서",
                  "제공합니다", "알아보겠습니다", "뿐만 아니라", "본질적으로", "다양한"]
BLOGGER_CHARS = (1300, 2000)

RULE_CODES: dict[str, dict] = {
    "SEO-B01": {"severity": "block", "slot_scope": "blogger", "msg": "본문 길이"},
    "SEO-B02": {"severity": "block", "slot_scope": "blogger", "msg": "소제목(h2 1개 이상, h2+h3 3개 이상)"},
    "SEO-B03": {"severity": "warn", "slot_scope": "blogger", "msg": "첫 문단 훅"},
    "SEO-B04": {"severity": "block", "slot_scope": "blogger", "msg": "JSON-LD(Article+FAQPage)"},
    "SEO-B05": {"severity": "block", "slot_scope": "blogger", "msg": "내부링크 1~2개"},
    "SEO-B06": {"severity": "warn", "slot_scope": "blogger", "msg": "이미지 alt"},
    "SEO-B07": {"severity": "warn", "slot_scope": "blogger", "msg": "지표표 위치"},
    "SEO-N01": {"severity": "block", "slot_scope": "naver", "msg": "AI 상투어"},
    "SEO-N02": {"severity": "block", "slot_scope": "naver", "msg": "비교표/체크리스트"},
    "SEO-N03": {"severity": "block", "slot_scope": "naver", "msg": "5단 구성"},
    "SEO-N04": {"severity": "warn", "slot_scope": "naver", "msg": "문단 길이"},
    "SEO-N05": {"severity": "warn", "slot_scope": "naver", "msg": "소제목 2개 이상"},
    "SEO-N06": {"severity": "block", "slot_scope": "naver", "msg": "CTA 상한"},
}


def _v(code: str, severity: str, msg: str, fix: str = "") -> dict:
    return {"code": code, "severity": severity, "msg": f"{code} {msg}", "fix": fix}


# ---------------------------------------------------------------- 구조 파싱
def parse_markdown_structure(body: str) -> dict:
    h1, h2, h3, paras = [], [], [], []
    for blk in re.split(r"\n{2,}", body or ""):
        s = blk.strip()
        if not s:
            continue
        m = re.match(r"^(#{1,3})\s+(.*)$", s.split("\n", 1)[0])
        if m:
            {1: h1, 2: h2, 3: h3}[len(m.group(1))].append(m.group(2).strip())
            rest = s.split("\n", 1)[1].strip() if "\n" in s else ""
            if rest:
                paras.append(rest)
            continue
        if s.startswith("|") or s.startswith("!["):
            continue
        paras.append(s)
    return {"h1": h1, "h2": h2, "h3": h3, "paragraphs": paras, "chars": sum(len(p) for p in paras)}


class _Page(HTMLParser):
    """scope: 'body'(articleBody/post-body) | 'article' | 'all'"""
    BLOCKS = {"p", "div", "li", "tr", "section", "ul", "ol", "blockquote"}
    VOID = {"br", "img", "hr", "meta", "link", "input"}

    def __init__(self, scope: str):
        super().__init__(convert_charrefs=True)
        self.scope = scope
        self.title = ""
        self.blocks: list[tuple[str, str]] = []
        self.alts: list[str] = []
        self.links: list[str] = []
        self.jsonld: list[str] = []
        self.table_pos = None
        self.h2_pos = None
        self._n = 0
        self._buf: list[str] = []
        self._kind = "p"
        self._in_title = False
        self._skip = 0
        self._ld = None
        self._root = None            # (tag, depth)
        self._depth = 0

    def _inscope(self) -> bool:
        return self.scope == "all" or self._root is not None

    def _flush(self):
        t = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        if t and self._inscope():
            self.blocks.append((self._kind, t))
        self._buf = []
        self._kind = "p"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self._n += 1
        if tag == "title":
            self._in_title = True
        if tag == "script" and "ld+json" in (a.get("type") or ""):
            self._ld = []
            return
        if tag in ("script", "style", "noscript"):
            self._skip += 1
            return
        if tag not in self.VOID:
            self._depth += 1
        if self._root is None and self.scope != "all":
            hit = (self.scope == "body" and (a.get("itemprop") == "articleBody" or "post-body" in (a.get("class") or "").split())) \
                or (self.scope == "article" and tag == "article")
            if hit:
                self._root = (tag, self._depth)
        if not self._inscope():
            return
        if tag == "img":
            self.alts.append(a.get("alt") or "")
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "table":
            self._flush()
            self._skip += 1
            if self.table_pos is None:
                self.table_pos = self._n
        elif tag in ("h1", "h2", "h3"):
            self._flush()
            self._kind = tag
            if tag == "h2" and self.h2_pos is None:
                self.h2_pos = self._n
        elif tag in self.BLOCKS:
            self._flush()
        elif tag == "br":
            self._buf.append(" ")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag == "script" and self._ld is not None:
            self.jsonld.append("".join(self._ld))
            self._ld = None
            return
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
            return
        if tag == "table" and self._inscope():
            self._skip = max(0, self._skip - 1)
        if self._inscope() and (tag in ("h1", "h2", "h3") or tag in self.BLOCKS):
            self._flush()
        if tag not in self.VOID:
            if self._root and self._depth == self._root[1] and tag == self._root[0]:
                self._flush()
                self.done_root = True
                self._root = None
                self.scope = "done"
            self._depth = max(0, self._depth - 1)

    def handle_data(self, data):
        if self._ld is not None:
            self._ld.append(data)
            return
        if self._in_title:
            self.title += data
        if self._skip or not self._inscope():
            return
        self._buf.append(data)

    def close(self):
        super().close()
        self._flush()


def parse_html_structure(html_text: str) -> dict:
    page = None
    for scope in ("body", "article", "all"):
        p = _Page(scope)
        p.feed(html_text or "")
        p.close()
        if p.blocks or scope == "all":
            page = p
            break
    jl = _Page("all")           # JSON-LD 는 어디에 있든 모은다
    jl.feed(html_text or "")
    h = lambda k: [t for kk, t in page.blocks if kk == k]
    paras = [t for kk, t in page.blocks if kk == "p"]
    table_after = bool(page.table_pos and page.h2_pos and page.table_pos > page.h2_pos)
    return {"title": page.title.strip() or jl.title.strip(), "h1": h("h1"), "h2": h("h2"), "h3": h("h3"),
            "text": " ".join(t for _, t in page.blocks), "paragraphs": paras, "blocks": page.blocks,
            "alts": page.alts, "links": page.links, "jsonld": jl.jsonld, "table_after_h2": table_after,
            "has_table": page.table_pos is not None}


# ---------------------------------------------------------------- FAQ·JSON-LD
def build_faq(draft: dict) -> list[dict]:
    have = [{"q": str(f["q"]).strip(), "a": str(f["a"]).strip()} for f in (draft.get("faq") or [])
            if isinstance(f, dict) and str(f.get("q", "")).strip() and str(f.get("a", "")).strip()]
    if len(have) >= 2:
        return have
    title = str(draft.get("keyword") or draft.get("title") or "이 주제").strip()
    rows = draft.get("table_rows") or []
    head = "·".join(str(c) for c in rows[0][:3]) if rows and rows[0] else "이 글의 지표"
    gen = [
        {"q": f"{title} 지금 사도 되나요?",
         "a": "특정 종목의 매수·매도를 권하는 글이 아니에요. 표의 지표와 배경을 먼저 확인하고 본인 상황에 맞게 판단하세요."},
        {"q": f"{head} 중 어떤 걸 먼저 봐야 하나요?",
         "a": "표의 첫 줄 지표부터 보고, 전일 대비 움직임이 큰 항목을 본문 설명과 함께 확인해 보세요."},
    ]
    out = list(have)
    for g in gen:
        if len(out) >= 2:
            break
        out.append(g)
    return out[:2]


def build_jsonld(draft: dict, *, home: str, date: str, faq: list[dict]) -> dict:
    st = parse_markdown_structure(draft.get("body_markdown", ""))
    desc = (st["paragraphs"][0] if st["paragraphs"] else "")[:150]
    title = str(draft.get("title", ""))[:110]
    article = {"@type": "Article", "headline": title, "description": desc, "datePublished": date, "dateModified": date,
               "author": {"@type": "Person", "name": SITE_NAME},
               "publisher": {"@type": "Organization", "name": SITE_NAME},
               "mainEntityOfPage": {"@type": "WebPage", "@id": home}, "inLanguage": "ko-KR"}
    fq = {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in faq]}
    return {"@context": "https://schema.org", "@graph": [article, fq]}


# ---------------------------------------------------------------- 점수
def score_of(violations: list[dict]) -> int:
    b = sum(1 for v in violations if v["severity"] == "block")
    w = sum(1 for v in violations if v["severity"] == "warn")
    return max(0, 100 - 15 * b - 5 * w)


# ---------------------------------------------------------------- 블로거 규칙
def _jsonld_check(blobs: list[str]) -> tuple[bool, str]:
    if not blobs:
        return False, "application/ld+json 블록 없음"
    nodes, ok_json = [], 0
    for b in blobs:
        try:
            d = json.loads(b)
        except Exception:
            continue
        ok_json += 1
        nodes += d.get("@graph", [d]) if isinstance(d, dict) else list(d)
    if not ok_json:
        return False, "JSON 파싱 실패"
    art = next((n for n in nodes if isinstance(n, dict) and n.get("@type") == "Article"), None)
    if not art:
        return False, "Article 없음"
    miss = [k for k in ("headline", "datePublished", "dateModified", "mainEntityOfPage") if not art.get(k)]
    for k in ("author", "publisher"):
        if not (isinstance(art.get(k), dict) and art[k].get("name")):
            miss.append(f"{k}.name")
    if miss:
        return False, "Article 필수 필드 누락: " + ",".join(miss)
    faq = next((n for n in nodes if isinstance(n, dict) and n.get("@type") == "FAQPage"), None)
    if not faq or len(faq.get("mainEntity") or []) < 2:
        return False, "FAQPage mainEntity 2개 미만"
    return True, ""


def _check_blogger(draft, html_text, prev_posts, out, metrics):
    st = parse_markdown_structure(draft.get("body_markdown", ""))
    lo, hi = BLOGGER_CHARS
    n = st["chars"]
    metrics.update(chars=n, h2=len(st["h2"]), h3=len(st["h3"]) + len(st["h1"]))
    if n < lo:
        out.append(_v("SEO-B01", "block", f"본문 {n}자 (기준 {lo}~{hi}자)", f"{lo - n}자 이상 보강하고 소제목 아래 문단을 늘린다"))
    elif n > hi:
        out.append(_v("SEO-B01", "warn", f"본문 {n}자 (기준 {lo}~{hi}자)", "중복 문단을 덜어낸다"))
    h2, low = len(st["h2"]), len(st["h3"]) + len(st["h1"])
    if h2 == 0 and low:
        out.append(_v("SEO-B02", "warn", "소제목 레벨 미구분(## 없이 #/###만 사용)", "큰 소제목은 ## 로 쓴다"))
    if h2 < 1 or h2 + low < 3:
        out.append(_v("SEO-B02", "block", f"소제목 부족 (h2 {h2}개, h2+h3 {h2 + low}개)", "## 소제목 3~4개로 나눠 쓴다"))
    paras = st["paragraphs"]
    if paras:
        first = paras[0]
        fs = re.split(r"(?<=[.!?。])\s+|\n", first)[0]
        if len(first) > 200 or len(fs) > 60:
            out.append(_v("SEO-B03", "warn", f"첫 문단 훅이 길다 (문단 {len(first)}자·첫 문장 {len(fs)}자)", "첫 문장 60자 이내로 줄인다"))
    if html_text is None:
        return
    hs = parse_html_structure(html_text)
    ok, why = _jsonld_check(hs["jsonld"])
    metrics["jsonld"] = ok
    if not ok:
        out.append(_v("SEO-B04", "block", f"JSON-LD 미달: {why}", "build_html 이 Article+FAQPage JSON-LD 1개를 넣는다"))
    internal = {u for u in hs["links"] if "infra-tech-kr.blogspot.com/" in u}
    metrics["internal_links"] = len(internal)
    if not prev_posts:
        out.append(_v("SEO-B05", "warn", "prev_missing: 이전 글 목록 없음(내부링크 판정 보류)", "피드 접속 상태 확인"))
        if len(internal) > 2:
            out.append(_v("SEO-B05", "block", f"내부링크 {len(internal)}개 (기준 1~2개)", "2개 이하로 줄인다"))
    elif not 1 <= len(internal) <= 2:
        out.append(_v("SEO-B05", "block", f"내부링크 {len(internal)}개 (기준 1~2개)", "지난 브리핑 링크 1~2개를 넣는다"))
    bad = [a for a in hs["alts"] if len((a or "").strip()) < 5]
    metrics["img"] = len(hs["alts"])
    if bad:
        out.append(_v("SEO-B06", "warn", f"alt 없음/5자 미만 이미지 {len(bad)}장", "alt 에 5자 이상 설명을 넣는다"))
    if hs["table_after_h2"]:
        out.append(_v("SEO-B07", "warn", "지표표가 첫 h2 뒤에 있다", "표를 본문 맨 앞으로 옮긴다"))


# ---------------------------------------------------------------- 네이버 규칙
_HOOK = ("없으면", "없을 때", "불편", "안 하면", "헷갈", "고민", "실패", "낭비")
_WHY = ("왜", "이유", "때문", "원인")
_CMP = ("vs", "VS", "차이", "비교", "장단점")
_ACT = ("저장", "비교해", "확인해", "체크", "골라", "정리해")
_CAVEAT = ("아쉬", "단점", "주의", "한계", "다만")


def _sentences(paras: list[str]) -> list[tuple[int, str]]:
    out = []
    for i, p in enumerate(paras):
        for s in re.split(r"(?<=[.!?。])\s+|\n", p):
            if s.strip():
                out.append((i, s.strip()))
    return out


def _first_idx(sents, words, start=0):
    for i in range(start, len(sents)):
        if any(w in sents[i][1] for w in words):
            return i
    return None


def _check_naver(draft, slot, fb, out, metrics):
    from blog_auto import checks, slots as _slots           # 지연 import(순환 방지)
    body = draft.get("body_markdown", "")
    st = parse_markdown_structure(body)
    paras = st["paragraphs"]
    title = str(draft.get("title", ""))
    text = title + "\n" + body
    rows = draft.get("table_rows") or []
    metrics.update(chars=st["chars"], paragraphs=len(paras))
    # N01
    banned = (fb or {}).get("banned_phrases") or DEFAULT_BANNED
    hits = [p for p in banned if p in text]
    ai_n = 0
    try:
        from ai_gateway import anti_ai_check
        r = anti_ai_check.check(body, channel="blog")
        ai_n = len(r.get("warnings") or r.get("issues") or [])
    except Exception:
        pass
    metrics.update(banned_hits=len(hits), anti_ai=ai_n)
    if hits:
        out.append(_v("SEO-N01", "block", "금지 상투어: " + ", ".join(hits[:4]), "구어체로 바꿔 쓴다"))
    elif ai_n > 5:
        out.append(_v("SEO-N01", "block", f"AI 말투 지적 {ai_n}건 (5건 초과)", "문장을 짧은 구어체로 고친다"))
    elif ai_n:
        out.append(_v("SEO-N01", "warn", f"AI 말투 지적 {ai_n}건", "해당 문장을 구어체로 고친다"))
    # N02
    chk = sum(1 for ln in body.splitlines() if re.match(r"^\s*(- \[ \]|□|☑)", ln))
    if len(rows) < 2 and chk < 3:
        out.append(_v("SEO-N02", "block", "비교표(2행 이상)도 체크리스트(3줄 이상)도 없다", "table_rows 를 채우거나 체크리스트를 넣는다"))
    # N03
    sents = _sentences(paras)
    first = sents[0][1] if sents else ""
    ps = {}
    if slot == "naver_1930":
        link = bool(re.search(r"https?://|\{\{|파트너스|수수료|링크", body))
        cav = _first_idx(sents, _CAVEAT, max(0, len(sents) - 3))
        ps = {"불편 훅": 0 if any(w in first for w in _HOOK) else None,
              "비교표": -1 if len(rows) >= 2 else None,
              "아쉬운 점+링크/대가성": cav if (cav is not None and link) else None}
        missing = [k for k, v in ps.items() if v is None]
        extra = _first_idx(sents, _WHY) is None and _first_idx(sents, _ACT) is None
        if extra:
            out.append(_v("SEO-N03", "warn", "이유·행동 문장 없음(축약 3단에서는 경고만)", "여유가 되면 1줄 추가"))
    else:
        nums = checks.extract_numbers(body)
        why = _first_idx(sents, _WHY)
        cmpi = _first_idx(sents, _CMP)
        last_start = sents[-1][0] - 2 if sents else 0
        cav = None
        for i, (pi, s) in enumerate(sents):
            if pi >= last_start and any(w in s for w in _CAVEAT):
                cav = i
        ps = {"불편 훅": 0 if any(w in first for w in _HOOK) else None,
              "이유·숫자": why if (why is not None and nums) else None,
              "비교": cmpi if cmpi is not None else (-1 if len(rows) >= 2 else None),
              "행동 1줄": _first_idx(sents, _ACT),
              "아쉬운 점": cav}
        missing = [k for k, v in ps.items() if v is None]
    metrics["stages_missing"] = missing
    if len(missing) >= 2:
        out.append(_v("SEO-N03", "block", "구성 단계 누락: " + ", ".join(missing), "누락 단계를 1문장씩 채운다"))
    elif missing:
        out.append(_v("SEO-N03", "warn", "구성 단계 누락: " + ", ".join(missing), "해당 단계를 1문장 추가한다"))
    seq = [v for v in ps.values() if v is not None and v >= 0]
    if seq != sorted(seq):
        out.append(_v("SEO-N03", "warn", "구성 단계 순서가 뒤바뀜", "훅 → 이유 → 비교 → 행동 → 아쉬운 점 순으로 옮긴다"))
    # N04
    longp = [p for p in paras if len([s for s in re.split(r"(?<=[.!?。])\s+", p) if s.strip()]) >= 4
             or any(len(s) > 80 for s in re.split(r"(?<=[.!?。])\s+|\n", p))]
    if longp:
        out.append(_v("SEO-N04", "warn", f"긴 문단 {len(longp)}개(4문장 이상 또는 한 문장 80자 초과)", "문단을 나눈다"))
    # N05
    if slot in ("naver_1030", "naver_1500"):
        n = len(st["h1"]) + len(st["h2"]) + len(st["h3"])
        if n < 2:
            out.append(_v("SEO-N05", "warn", f"소제목 {n}개 (기준 2개 이상)", "소제목 2개 이상"))
    # N06
    scope = checks.SCOPE_BY_KIND.get(_slots.SLOTS[slot]["kind"], "naver_info")
    limit = ((fb or {}).get("check_params", {}).get(scope, {}) or {}).get("cta_max", checks.DEFAULT_CTA_MAX.get(scope, 0))
    try:
        c = checks.cta_count(body, scope, checks.muse_params(fb) if fb else None)["total"]
    except Exception:
        c = 0
    metrics["cta"] = c
    if c > limit:
        out.append(_v("SEO-N06", "block", f"CTA {c}개 (상한 {limit}개)", "CTA 문구를 줄인다"))


# ---------------------------------------------------------------- 진입
def check_article(draft: dict, slot: str, *, html_text: str | None = None, prev_posts: list[dict] | None = None,
                  fb: dict | None = None) -> dict:
    if fb is None:
        try:
            from blog_auto import feedback
            fb = feedback.load()
        except Exception:
            fb = {"banned_phrases": DEFAULT_BANNED, "check_params": {}}
    out: list[dict] = []
    metrics: dict = {}
    if slot in BLOGGER_SLOTS:
        _check_blogger(draft, html_text, prev_posts, out, metrics)
    elif slot in NAVER_SLOTS:
        _check_naver(draft, slot, fb, out, metrics)
    block = [v for v in out if v["severity"] == "block"]
    warn = [v for v in out if v["severity"] == "warn"]
    return {"slot": slot, "score": score_of(out), "pass": not block, "block": block, "warn": warn, "metrics": metrics}


def gate(draft: dict, slot: str, **kw) -> dict:
    r = check_article(draft, slot, **kw)
    r["pass"] = not r["block"]
    return r


# ---------------------------------------------------------------- 네트워크
def _http_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 blog-seo-gate"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def parse_feed(data: dict) -> list[dict]:
    out = []
    for e in (data.get("feed", {}).get("entry") or []):
        url = next((l.get("href", "") for l in e.get("link", []) if l.get("rel") == "alternate"), "")
        if url:
            out.append({"url": url, "title": (e.get("title") or {}).get("$t", ""),
                        "published": ((e.get("published") or {}).get("$t", ""))[:10]})
    return sorted(out, key=lambda x: x["published"], reverse=True)


def fetch_recent_posts(fetcher=None, limit: int = 5) -> list[dict]:
    data = (fetcher or _http_json)(FEED.format(n=max(limit, 10)))
    return parse_feed(data)[:limit]


# ---------------------------------------------------------------- CLI
def _draft_from_html(html_text: str) -> dict:
    hs = parse_html_structure(html_text)
    lines = []
    for k, t in hs["blocks"]:
        lines.append({"h1": "# ", "h2": "## ", "h3": "### "}.get(k, "") + t)
    return {"title": hs["title"], "body_markdown": "\n\n".join(lines)}


def _print_human(r: dict) -> None:
    print(f"slot={r['slot']} score={r['score']} pass={r['pass']}")
    print(f"block {len(r['block'])}건 / warn {len(r['warn'])}건")
    print("metrics: " + json.dumps(r["metrics"], ensure_ascii=False))
    for v in r["block"] + r["warn"]:
        print(f"- [{v['severity']}] {v['msg']}" + (f"  / 고치는 법: {v['fix']}" if v["fix"] else ""))


def selftest() -> int:
    ok_body = "## 환율이 왜 올랐나\n\n" + ("환율이 올랐어요. " * 40) + "\n\n## 배경\n\n" + ("금리 차이가 커졌어요. " * 40) + \
              "\n\n## 내 지갑엔\n\n" + ("해외결제가 부담이에요. " * 30)
    d = {"title": "환율 이야기", "body_markdown": ok_body, "table_rows": [["지표", "값"], ["환율", "1,300원"]]}
    faq = build_faq(d)
    ld = build_jsonld(d, home=HOME, date="2026-12-16", faq=faq)
    ok, why = _jsonld_check([json.dumps(ld, ensure_ascii=False)])
    assert ok, why
    assert len(faq) == 2
    assert score_of([{"severity": "block"}] * 2 + [{"severity": "warn"}]) == 65
    r = check_article(d, "blogger_0800", fb={"banned_phrases": DEFAULT_BANNED, "check_params": {}})
    assert r["metrics"]["chars"] >= 1300 and r["pass"], r
    p = parse_html_structure("<div class='post-body'><h2>a</h2><p>본문</p><img src=x alt=''></div>")
    assert p["h2"] == ["a"] and p["alts"] == [""]
    print("selftest ok")
    return 0


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="블로그 발행 전 SEO 게이트")
    ap.add_argument("--file")
    ap.add_argument("--url")
    ap.add_argument("--html")
    ap.add_argument("--slot", default="blogger_0800")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        try:
            return selftest()
        except AssertionError as e:
            print("selftest FAIL", e)
            return 1
    html_text, prev = None, None
    if a.url:
        try:
            req = urllib.request.Request(a.url, headers={"User-Agent": "Mozilla/5.0 blog-seo-gate"})
            with urllib.request.urlopen(req, timeout=20) as r:
                html_text = r.read().decode("utf-8", errors="replace")
        except Exception as e:
            print("네트워크 실패:", type(e).__name__, file=sys.stderr)
            return 4
        draft = _draft_from_html(html_text)
        try:
            prev = [p for p in fetch_recent_posts(limit=6) if p["url"].rstrip("/") != a.url.rstrip("/")]
        except Exception:
            prev = None
    elif a.file:
        try:
            draft = json.load(open(a.file, encoding="utf-8"))
            if a.html:
                html_text = open(a.html, encoding="utf-8").read()
        except Exception as e:
            print("파일 오류:", type(e).__name__, e, file=sys.stderr)
            return 2
    else:
        ap.error("--file 또는 --url 필요")
        return 2
    r = gate(draft, a.slot, html_text=html_text, prev_posts=prev)
    if a.json:
        print(json.dumps(r, ensure_ascii=False))
    else:
        _print_human(r)
    return 1 if (a.strict and not r["pass"]) else 0


if __name__ == "__main__":
    sys.exit(main())
