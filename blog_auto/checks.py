"""결정론 검사 — LLM 판단 금지. 차단(block)/경고(warn)로 나눠 돌려준다."""
from __future__ import annotations

import difflib
import json
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from . import config, feedback, slots

ZERO_WIDTH = "​‌‍⁠﻿"
COUPANG_RE = re.compile(r"link\.coupang\.com|coupang\.com/vp|coupa\.ng", re.I)
NUM_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(만\s*)?(?:(\d[\d,]*)\s*)?"
                    r"(%|원|달러|엔|℃|도씨|와트|kWh|kg|ml|W(?![A-Za-z])|g(?![A-Za-z])|L(?![A-Za-z])|평|개월|개|시간|분|초|회|년|배)")
SPEC_UNIT_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(?:cm|센티|mm|dB|데시벨|kg|L(?![A-Za-z]))")
_NOISE_RES = [re.compile(p) for p in (
    r"https?://\S+", r"\{\{[^}]*\}\}", r"(?<![\w])#\w+",
    r"(?:19|20)\d{2}\s*년(?:\s*\d{1,2}\s*월(?:\s*\d{1,2}\s*일)?)?", r"(?:19|20)\d{2}[./-]\d{1,2}(?:[./-]\d{1,2})?",
    r"\d{1,2}\s*월\s*\d{1,2}\s*일", r"\d{1,2}:\d{2}(?::\d{2})?", r"\d{1,2}/\d{1,2}")]
KNOWN_CHECKS = set(feedback.CHECKS)
DEFAULT_MUSE = {
    "title_topic_match": {"first_paragraph_chars": 300, "min_overlap": 1},
    "number_grounding": {"min_digits": 3, "allow_recomputed_totals": True},
    "link_original": {"affiliate_hosts": ["link.coupang.com", "coupa.ng"], "allow_query_params": ["subId"]},
    "cta_phrases": ["지금 확인", "여기서 확인", "여기서 보기", "아래 링크", "링크 남", "구매하세요", "주문하세요", "클릭하세요", "담아가세요",
                    "바로 가기", "프로필에서", "놓치지 마세요", "서두르세요", "한정 수량"],
    "cta_exempt": ["이 포스팅은 쿠팡 파트너스", "면책", "출처:"],
    "ai_tone_regex": [r"핵심은[^.\n]{0,40}(?:이다|입니다)"],
}
DEFAULT_CTA_MAX = {"naver_info": 0, "naver_foreign": 0, "magazine": 0, "naver_revenue": 1, "blogger_econ": 1}
SCOPE_BY_KIND = {"info": "naver_info", "foreign": "naver_foreign", "revenue": "naver_revenue", "magazine": "magazine", "econ": "blogger_econ"}
TITLE_STOP = {"추천", "비교", "정리", "총정리", "방법", "단점", "장점", "후기", "사용법", "주의점", "특가", "오늘의", "순위", "차이", "이유", "선택", "top"}
# '최고' 는 '사상 최고치·최고가' 같은 시세 표현을 오탐하지 않게 뒤따르는 글자를 본다
EXAG_SPECIAL = {"최고": re.compile(r"최고(?!치|가|점|조|위|령|기온|금리)")}
URL_RE = re.compile(r"https?://[^\s)\]}>\"'<]+")   # #389: `{{link:URL}}` 의 `}}` 는 URL 이 아니다
CAPTCHA_WORDS = ["자동입력 방지", "캡차", "보안 인증", "비정상적인 접근", "이용이 제한"]
TITLE_PATTERNS = ["단점", "비교", "vs", "VS", "차이", "사용법", "주의점", "후기", "추천", "정리", "순위", "가격", "전기세", "원가"]


def _num(s: str) -> float | None:
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return None


def extract_numbers(text: str, spec_units: bool = False) -> list[tuple[str, float]]:
    """(원문, 값). 3자리 이상 숫자(단위 동반)만. '2만 3,800원' 은 23800."""
    out = []
    for pat in _NOISE_RES:                              # 날짜·시각·URL·태그·이미지 번호 안의 숫자는 대조하지 않는다
        text = pat.sub(" ", text)
    for m in NUM_RE.finditer(text):
        first, man, rest, unit = m.group(1), m.group(2), m.group(3), m.group(4)
        v = _num(first)
        if v is None:
            continue
        if man:
            v *= 10000
            if rest and _num(rest) is not None:
                v += _num(rest)
        digits = re.sub(r"\D", "", first + (rest or ""))
        if len(digits) < 3 and not man and unit != "%":      # 퍼센트는 한 자리도 지어내기 쉬워 대조한다
            continue
        out.append((m.group(0).strip(), v))
    if spec_units:      # #389 수익형 규격 단위는 자릿수와 상관없이 대조한다
        seen = {r for r, _ in out}
        for m in SPEC_UNIT_RE.finditer(text):
            v = _num(m.group(1))
            if v is not None and m.group(0).strip() not in seen:
                out.append((m.group(0).strip(), v))
    return out


def fact_values(facts) -> list[float]:
    """facts(dict/list/str) 안의 모든 숫자 + 만 단위 환산 + 쌍별 합·차(파생값)."""
    blob = facts if isinstance(facts, str) else __import__("json").dumps(facts, ensure_ascii=False)
    vals = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", blob):
        v = _num(m.group(0))
        if v is not None:
            vals.add(v)
    for s, v in extract_numbers(blob):
        vals.add(v)
    base = [v for v in vals if v >= 100]
    for i, a in enumerate(base[:40]):
        for b in base[:40][i + 1:]:
            vals.update((a + b, abs(a - b)))
    if len(base) >= 2:
        vals.add(sum(base[:4]))
    return sorted(vals)


def _match(v: float, vals: list[float]) -> bool:
    """형식 변형(콤마·단위)은 같은 값이라 통과. 100 이상은 ±0.5(반올림), 그 아래는 소수 1자리 반올림까지."""
    return any(abs(v - f) <= (0.5 if max(abs(v), abs(f)) >= 100 else 0.051) for f in vals)


def _dec(x) -> Decimal | None:
    try:
        return Decimal(re.sub(r"[^\d.]", "", str(x)) or "x")
    except InvalidOperation:
        return None


LIST_PRICE_KEYS = ("list_price", "original_price", "regular_price", "정가", "orig_price")


def recomputed_values(facts) -> list[Decimal]:
    """facts 상품의 구성 값으로 만든 합계·정가−판매가 차액·차액 합계 (정수/Decimal, float 회피)."""
    prods = facts.get("products") if isinstance(facts, dict) else None
    prices, diffs = [], []
    for p in prods or []:
        if not isinstance(p, dict):
            continue
        sale = _dec(p.get("price"))
        if sale is None:
            continue
        prices.append(sale)
        lp = next((d for k in LIST_PRICE_KEYS if p.get(k) is not None and (d := _dec(p.get(k))) is not None), None)
        if lp is not None and lp > sale:
            diffs.append(lp - sale)
    out = list(diffs)
    if len(prices) >= 2:
        out.append(sum(prices))
    if len(diffs) >= 2:
        out.append(sum(diffs))
    return out


def unverified_numbers(text: str, facts, params: dict | None = None) -> list[str]:
    p = {**DEFAULT_MUSE["number_grounding"], **(params or {})}
    vals = fact_values(facts)
    extra = recomputed_values(facts) if p.get("allow_recomputed_totals") else []
    bad = []
    for raw, v in extract_numbers(text, bool(p.get("spec_units"))):
        if _match(v, vals) or any(abs(Decimal(str(v)) - d) <= 1 for d in extra):
            continue
        if raw not in bad:
            bad.append(raw)
    return bad


def muse_params(fb: dict | None) -> dict:
    """룰 파일의 최상위 muse_params 를 기본값 위에 얹는다(없어도 동작)."""
    got = (fb or {}).get("muse_params") or {}
    return {k: ({**v, **got[k]} if isinstance(v, dict) and isinstance(got.get(k), dict) else got.get(k, v)) for k, v in DEFAULT_MUSE.items()}


def _norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(s)).lower()


def _paragraphs(body: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", body or "") if p.strip()]


def _is_skippable(p: str) -> bool:
    first = p.lstrip()
    return bool(re.match(r"(#{1,6}\s|!\[|\{\{img|\||-{3,}\s*$|\*{3,}\s*$|={3,}\s*$)", first)) or not _norm(re.sub(r"\{\{[^}]*\}\}", "", p))


def _product_links(*sources) -> set[str]:
    """facts/inventory 안의 상품 dict 에서 link·shortlink·url 을 모은다(구조를 가리지 않고 재귀)."""
    out: set[str] = set()

    def walk(x):
        if isinstance(x, dict):
            for k in ("link", "shortlink", "url"):
                if isinstance(x.get(k), str) and x[k].startswith("http"):
                    out.add(x[k])
            for v in x.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for s in sources:
        walk(s)
    return out


def _product_names(*sources) -> list[str]:
    names: list[str] = []

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("name"), str) and x["name"].strip():
                names.append(x["name"].strip())
            for v in x.values():
                if isinstance(v, (dict, list)):
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for s in sources:
        walk(s)
    return list(dict.fromkeys(names))


def _norm_link(url: str, allow: list[str]) -> str:
    u = urlsplit(url.strip().rstrip(".,;"))
    q = "&".join(sorted(p for p in u.query.split("&") if p and p.split("=")[0] not in allow))   # 허용 쿼리(subId)는 비교에서 뺀다
    return f"{u.netloc.lower()}{u.path.rstrip('/')}" + (f"?{q}" if q else "")


def _is_aff(url: str, hosts: list[str]) -> bool:
    return urlsplit(url).netloc.lower() in [h.lower() for h in hosts]


def title_tokens(title: str) -> list[str]:
    """제목 핵심 토큰: | · - , ? ! : 와 ' vs ' 로 나눈 조각 + 2자 이상 토큰(불용어 제외). 조사는 한 글자 떼어 본 형태도 함께."""
    pieces = [p.strip() for p in re.split(r"[|·\-,?!:]|\s+vs\.?\s+", title or "", flags=re.I) if p.strip()]
    toks = []
    for t in re.findall(r"[가-힣A-Za-z0-9]{2,}", title or ""):
        if t.lower() in TITLE_STOP:
            continue
        toks.append(t)
        if len(t) >= 3 and re.search(r"[가-힣]$", t) and t[-1] in "은는이가을를의에도로과와":
            toks.append(t[:-1])
    return list(dict.fromkeys([p for p in pieces if _norm(p) and _norm(p) not in TITLE_STOP] + toks))


def title_topic_match(title: str, body_markdown: str, facts=None, params: dict | None = None, inventory=None) -> dict:
    """M-003. -> {"status": pass|warn|block, "tokens", "first_paragraph", "other_products"}"""
    p = {**DEFAULT_MUSE["title_topic_match"], **(params or {})}
    first = next((x for x in _paragraphs(body_markdown) if not _is_skippable(x)), "")
    first = re.sub(r"\s+", " ", first)[: int(p["first_paragraph_chars"])]
    toks = title_tokens(title)
    para_n = _norm(first)
    hits = [t for t in toks if _norm(t) and _norm(t) in para_n]
    res = {"status": "pass", "tokens": toks, "first_paragraph": first, "other_products": []}
    if not first or not toks or len(set(map(_norm, hits))) >= int(p["min_overlap"]):
        return res
    title_n = _norm(title)
    other = []
    for name in _product_names(facts, inventory):
        n = _norm(name)
        words = [w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", name)]
        in_para = n in para_n or any(_norm(w) in para_n for w in words[:2])
        in_title = n in title_n or any(_norm(w) in title_n for w in words[:2])
        if in_para and not in_title:
            other.append(name)
    res["other_products"] = other
    res["status"] = "block" if other else "warn"
    return res


def cta_count(body_markdown: str, scope: str, params: dict | None = None, inventory=None) -> dict:
    """M-004. 총 CTA = A(CTA 문구 문단 수) + B(제휴 링크 수) + C(블로거 유튜브 앵커 수). 링크가 든 문단의 문구는 링크와 한 번으로 센다."""
    pm = {**DEFAULT_MUSE, **(params or {})}
    allow = pm["link_original"]["allow_query_params"]
    hosts = pm["link_original"]["affiliate_hosts"]
    exempt = pm["cta_exempt"]
    aff, yt, a_paras = set(), set(), 0
    for para in _paragraphs(body_markdown):
        urls = URL_RE.findall(para)
        has_link = False
        for u in urls:
            if _is_aff(u, hosts):
                aff.add(_norm_link(u, allow))
                has_link = True
            elif scope == "blogger_econ" and re.search(r"youtube\.com|youtu\.be", u, re.I):
                yt.add(_norm_link(u, allow))
                has_link = True
        text = re.sub(r"\{\{[^}]*\}\}|!\[[^\]]*\]\([^)]*\)", "", URL_RE.sub(" ", para))
        sents = [s for s in re.split(r"(?<=[.!?。])\s+|\n", text) if s.strip() and not any(e in s for e in exempt)]
        if not has_link and any(c in " ".join(sents) for c in pm["cta_phrases"]):
            a_paras += 1
    total = a_paras + len(aff) + len(yt)
    return {"total": total, "phrase_paragraphs": a_paras, "affiliate_links": len(aff), "youtube_anchors": len(yt)}


def link_original(body_markdown: str, scope: str, params: dict | None = None, inventory=None, facts=None) -> list[dict]:
    """M-002. 제휴 링크가 인벤토리·facts 상품의 원본 링크(subId 외 쿼리 제거 후)와 다른 것만 돌려준다.
    정보글·매거진의 제휴 링크 유무는 CHK-NOAFF, 수익형 0건은 CHK-AFF 가 이미 잡으므로 여기서 중복으로 내지 않는다."""
    p = {**DEFAULT_MUSE["link_original"], **(params or {})}
    allow, hosts = p["allow_query_params"], p["affiliate_hosts"]
    if scope != "naver_revenue":
        return []
    known = {_norm_link(u, allow) for u in _product_links(inventory, facts)}
    bad = []
    for u in dict.fromkeys(URL_RE.findall(body_markdown or "")):
        if _is_aff(u, hosts) and (not known or _norm_link(u, allow) not in known):
            bad.append({"url": u, "reason": "원본 목록 없음" if not known else "원본 링크와 다름"})
    return bad


def banned_hits(text: str, phrases: list[str], regexes: list[str] | None = None, skip: set[str] | None = None) -> list[tuple[str, str]]:
    """-> [(문구, 앞뒤 12자 인용)]"""
    out = []
    for ph in phrases:
        if skip and ph in skip:
            continue
        m = EXAG_SPECIAL[ph].search(text) if ph in EXAG_SPECIAL else (re.search(re.escape(ph), text))
        if m:
            out.append((ph, text[max(0, m.start() - 12): m.end() + 12].replace("\n", " ")))
    for rx in regexes or []:
        m = re.search(rx, text)
        if m:
            out.append((m.group(0), text[max(0, m.start() - 12): m.end() + 12].replace("\n", " ")))
    return out


def count_items(body: str) -> tuple[int | None, int]:
    """본문이 '3가지/4종' 처럼 말한 개수와 실제 번호·불릿 리스트 개수."""
    m = re.search(r"(\d)\s*(?:가지|종|개|선)", body)
    said = int(m.group(1)) if m else None
    listed = len(re.findall(r"^\s*(?:\d+[.)]|[-*•])\s+\S", body, re.M))
    return said, listed


def _norm_title(s: str) -> str:
    return re.sub(r"[\s\[\](){}<>\"'`|·,:;!?~\-–—+=/\\]", "", str(s or "")).lower()


def title_duplicate(title: str, facts: dict | None) -> dict:
    """#399: 상위 노출 글 제목과 너무 비슷하면 검색에서 밀린다(중복 콘텐츠). -> {status, score, match}"""
    ref = (facts or {}).get("ref") or {}
    others = [str(x) for x in (ref.get("titles") or []) if str(x).strip()]
    others += [str(p.get("title") or "") for p in (ref.get("posts") or []) if p.get("title")]
    mine = _norm_title(title)
    best, match = 0.0, ""
    for o in others:
        r = difflib.SequenceMatcher(None, mine, _norm_title(o)).ratio() if mine else 0.0
        if r > best:
            best, match = r, o
    status = "block" if best >= 0.85 else "warn" if best >= 0.6 else "ok"
    return {"status": status, "score": round(best, 2), "match": match[:60]}


def keyword_repeat(body: str, keyword: str, strict: bool = True) -> dict:
    """#399: 같은 키워드 도배 방지. 1,000~1,500자 기준 3~10회가 적정."""
    kw = re.sub(r"\s+", " ", str(keyword or "")).strip()
    text = re.sub(r"\s+", " ", str(body or ""))
    if not kw or not text:
        return {"count": 0, "token_max": 0, "status": "ok"}
    cnt = text.count(kw)
    tokens = [w for w in kw.split() if len(w) >= 2]
    token_max = max((text.count(t) for t in tokens), default=0)
    if (cnt > 15 or token_max > 20) and strict:
        status = "block"
    elif cnt < 3 or cnt > 10 or token_max > 12:
        status = "warn"
    else:
        status = "ok"
    return {"count": cnt, "token_max": token_max, "status": status}


def spec_section(body: str) -> dict:
    paras = re.split(r"\n{2,}", body or "")
    paras = [p + "\n" + paras[i + 1] if p.lstrip().startswith("#") and i + 1 < len(paras) else p for i, p in enumerate(paras)]
    has_section = any(re.search(r"규격|크기|사이즈|치수", p) and re.search(r"cm|센티|미확인", p) for p in paras)
    return {"has_section": has_section, "has_space": bool(re.search(r"주방|욕실|상판|선반|수납|벽면", body or ""))}


def run_checks(draft: dict, slot: str, fb: dict, facts=None, image_count: int | None = None, asg: dict | None = None, inventory=None,
               safe: bool = False, keyword: str = "") -> dict:
    body = str(draft.get("body_markdown") or "")
    title = str(draft.get("title") or "")
    tags = draft.get("tags") or []
    info = {**slots.SLOTS[slot], **{k: v for k, v in (asg or {}).items() if k in ("revenue", "chars", "kind")}}
    viol = []

    def add(rule_id, check, severity, msg, quote="", fix=""):
        viol.append({"rule_id": rule_id, "check": check, "severity": severity, "msg": msg, "quote": quote, "fix": fix})

    scope = SCOPE_BY_KIND.get(info.get("kind"), "naver_info")
    mp = muse_params(fb)
    cta_max = (fb.get("check_params", {}).get(scope, {}) or {}).get("cta_max", DEFAULT_CTA_MAX.get(scope, 0))

    plain = re.sub(r"!\[[^\]]*\]\([^)]*\)|\{\{[^}]*\}\}", "", body)
    plain = re.sub(r"^\|.*\|\s*$", "", plain, flags=re.M)          # 표는 글자수에서 제외
    chars = len(plain.strip())
    rng = tuple(asg["chars"]) if asg and asg.get("degraded") else (feedback.chars_range(fb, slot) or info["chars"])
    if not (rng[0] <= chars <= rng[1]):
        add("CHK-LEN", "length", "block", f"글자수 {chars}자 (허용 {rng[0]}~{rng[1]})")
    for p in fb["banned_phrases"]:
        if p in body or p in title:
            add("CHK-BAN", "banned_phrases", "block" if p in ("결론적으로", "지금 바로 확인하세요", "놀라운 성능", "완벽한") else "warn", f"금지어 '{p}'")
    if any(z in body + title for z in ZERO_WIDTH):
        add("CHK-ZW", "zero_width", "block", "제로폭·BOM 문자 포함")
    # #407: 키릴·한자·가나 등 한국어가 아닌 문자가 본문·제목에 섞였는지(모델이 흘린 외국어 토큰)
    try:
        from studio import lang_guard
        lg_hit = lang_guard.scan(body + "\n" + title)
    except Exception:
        lg_hit = {"ok": True, "hits": []}
    if not lg_hit.get("ok", True):
        where = ", ".join(f"{h['script']}:{h['text'][:12]}" for h in lg_hit["hits"][:3])
        add("CHK-LANG", "free_text", "warn", f"한국어 아닌 문자 혼입({where})",
            quote=lg_hit["hits"][0]["text"][:20], fix="그 글자가 들어간 문장을 한국어로 다시 쓴다(모델이 흘린 외국어 토큰)")
    links = len(COUPANG_RE.findall(body))
    notice = config.AFFILIATE_NOTICE in body
    if info["revenue"]:
        if links < 1:
            add("CHK-AFF", "affiliate_required", "block", "수익형인데 쿠팡 링크 0건")
        if not notice:
            add("CHK-AFF2", "affiliate_required", "block", "수익형인데 대가성 문구 없음")
    else:
        if links:
            add("CHK-NOAFF", "no_affiliate", "block", f"정보글에 쿠팡 링크 {links}건")
        if notice:
            add("CHK-NOAFF2", "no_affiliate", "block", "정보글에 대가성 문구가 있음")
    if len(tags) != 5:
        add("CHK-TAG", "tag_count", "block", f"태그 {len(tags)}개 (5개여야 함)", fix="tags 를 정확히 5개로")
    if not title or len(title) > 100:
        add("CHK-TITLE", "title_longtail", "block", f"제목 길이 {len(title)}자")
    elif info["platform"] == "naver" and not any(k in title for k in TITLE_PATTERNS):
        add("CHK-TITLE2", "title_longtail", "warn", "제목에 검색형 패턴(단점·비교·vs·차이·사용법·주의점) 없음")
    has_table = bool(draft.get("table_rows")) and len(draft["table_rows"]) >= 2
    if not has_table:
        add("CHK-TABLE", "table_required", "block", "비교표 없음", fix="facts 수치로 table_rows 2행 이상 추가")
    said, listed = count_items(body)
    if said and listed and said != listed:
        add("CHK-ITEMS", "free_text", "warn", f"본문은 {said}개라 했는데 리스트 {listed}개")
    unv = unverified_numbers(body + " " + " ".join(" ".join(map(str, r)) for r in draft.get("table_rows") or []), facts,
                             {**mp["number_grounding"], "spec_units": bool(info["revenue"] and not safe)}) if facts else []
    if unv:
        add("M-001", "number_grounding", "block", "근거 없는 숫자: " + ", ".join(unv[:6]), quote=", ".join(unv[:6]),
            fix="facts 의 원본 값으로 바꾸거나 빼기. 합계·차액은 원본 값으로 다시 계산")
    # M-002 링크 원본 일치
    for b in link_original(body, scope, mp["link_original"], inventory, facts):
        add("M-002", "link_original", "block", f"제휴 링크가 원본과 다름({b['reason']}): {b['url']}", quote=b["url"],
            fix="인벤토리에 저장된 그 상품의 원본 링크로 교체(subId 만 허용)")
    # M-003 제목·첫 문단 주제
    tt = title_topic_match(title, body, facts, mp["title_topic_match"], inventory)
    if tt["status"] != "pass":
        add("M-003", "title_topic_match", tt["status"],
            "제목 핵심어가 첫 문단에 없음" + (f" (다른 제품 {', '.join(tt['other_products'][:2])} 로 시작)" if tt["other_products"] else ""),
            quote=tt["first_paragraph"][:60], fix="첫 문단에 제목 핵심어를 한 번 넣고 다른 제품 이야기로 시작하지 않기")
    # M-004 CTA 개수
    cc = cta_count(body, scope, mp, inventory)
    if cc["total"] > cta_max:
        add("M-004", "cta_count", "block", f"CTA {cc['total']}개 (최대 {cta_max}) — 문구 문단 {cc['phrase_paragraphs']}·제휴 링크 {cc['affiliate_links']}·유튜브 {cc['youtube_anchors']}",
            fix="행동 유도는 한 개만 남기고 나머지는 지우기")
    elif cc["total"] == 0 and info["revenue"] and not any(v["rule_id"] in ("CHK-AFF",) for v in viol):
        add("M-004", "cta_count", "block", "수익형인데 링크·CTA 가 하나도 없음", fix="인벤토리 링크 1개를 넣기")
    if info["revenue"] and not safe:      # #389 수익형 상세 규격
        ss = spec_section(body)
        if not (ss["has_section"] and ss["has_space"]):
            add("CHK-SPEC", "spec_section", "block", "실측 규격·배치 공간 문단 없음",
                fix="## 실측 규격·배치 공간 가이드 문단을 넣고, 값이 없으면 '규격 미확인'으로 쓴다")
        head = " ".join(map(str, (draft.get("table_rows") or [[]])[0]))
        if not re.search(r"cm|크기|규격|용량", head):
            add("CHK-SPEC2", "spec_section", "warn", "표에 규격·용량 열 없음")
    if safe:      # #289 안전모드: 링크·CTA·대가성 문구 0
        n_url = len(re.findall(r"https?://\S+", body + " " + title))
        n_cta = cc["phrase_paragraphs"] + (1 if config.AFFILIATE_NOTICE in body else 0)
        if n_url or n_cta:
            add("CHK-SAFE-LINK", "safe_links", "block", f"안전모드인데 본문 링크 {n_url}건·CTA/대가성 {n_cta}건", fix="링크·CTA 전부 제거")
    kw_label = f"'{keyword}'"
    kws = [w for w in str(keyword or "").split() if w]
    if kws and sum(1 for w in kws if w in title) < min(2, len(kws)):
        add("CHK-KWLONG", "title_longtail", "warn", "제목에 초세부 키워드 어절 부족")
    # #399 제목 중복(상위 글과 유사) — 검색 누락 위험
    td = title_duplicate(title, facts)
    if td["status"] != "ok":
        add("CHK-TDUP", "title_duplicate", td["status"],
            f"상위 글 제목과 유사도 {int(td['score'] * 100)}% ('{td['match']}')",
            quote=td["match"], fix="숫자·상황·대상을 바꿔 제목을 다르게 만든다(예: 마감일·대상·주의점을 앞세우기)")
    # #399 핵심 키워드 반복 3~10회
    strict = info.get("kind") in ("info", "foreign") or info.get("platform") == "blogger"   # 정보글이 도배 기준 대상
    kr = keyword_repeat(body, keyword or str((facts or {}).get("keyword") or ""), strict=strict)
    if kr["status"] != "ok":
        add("CHK-KWREP", "keyword_repeat", kr["status"],
            f"핵심 키워드 {kw_label} 반복 {kr['count']}회 (같은 낱말 최대 {kr['token_max']}회)",
            fix="3~10회로 맞춘다(소제목·문장마다 같은 키워드를 붙이지 않기)")
    # M-005 AI 말투 / M-006 과장
    exag = list(fb.get("exaggeration_phrases") or [])
    for ph, q in banned_hits(body + " " + title, fb["banned_phrases"], mp["ai_tone_regex"], skip=set(exag)):
        add("M-005", "banned_phrases", "block", f"AI 말투·금지어 '{ph}'", quote=q, fix="구어체(~해요)로 바꾸거나 빼기")
    for ph, q in banned_hits(body + " " + title, exag):
        add("M-006", "banned_phrases", "block", f"과장 표현 '{ph}'", quote=q, fix="확인된 수치로 말하기")
    for r in fb.get("rules", []):
        if r.get("check") not in KNOWN_CHECKS:
            add(r.get("id", "?"), str(r.get("check")), "warn", f"unknown_check:{r.get('check')}")
    if image_count is not None and not (4 <= image_count <= 8):
        add("CHK-IMG", "free_text", "warn", f"이미지 {image_count}장 (4~8)")
    if info["kind"] == "foreign" and re.search(r"\d[\d,]*\s*(엔|달러)", body) and not re.search(r"\d[\d,]*\s*원", body):
        add("CHK-FX", "free_text", "warn", "외화만 있고 원화 환산이 없음")
    warn_ai = []
    try:
        from ai_gateway import anti_ai_check
        r = anti_ai_check.check(body, channel="blog")
        warn_ai = [str(x) for x in (r.get("warnings") or r.get("issues") or [])][:5] if isinstance(r, dict) else []
    except Exception:
        pass
    return {"violations": viol, "block": [v for v in viol if v["severity"] == "block"],
            "warn": [v for v in viol if v["severity"] == "warn"], "chars": chars, "links": links,
            "unverified_numbers": unv, "anti_ai_warnings": warn_ai}
