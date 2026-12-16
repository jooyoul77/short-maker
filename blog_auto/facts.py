"""실측 수집: 제미나이 검색 그라운딩 → 실패 시 Google News RSS. 쿠팡 재고·가격은 슬롯당 최대 3건."""
from __future__ import annotations

import json
import random
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import config

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
QUERY = {
    "info": "{kw} 국내 가격·사용법·단점·주의점 (오늘 기준 확인된 사실만)",
    "foreign": "{kw} 일본·미국에서 뜬 이유, 현지 가격, 한국 판매가, 오늘 원/엔·원/달러 환율",
    "revenue": "{kw} 가격대 비교 (정가, 전력, 크기 등 확인된 스펙)",
    "magazine": "{kw} 이번 시즌 추천 아이템 정보와 가격",
    "econ": "어제 미국 증시 마감 지수(다우·S&P500·나스닥), 미 10년물 금리, 원/달러 환율, 국제유가, 금값, 이번 주 주요 경제 일정, 그리고 오늘 시장의 핵심 이슈 1개 ({kw} 관련)",
}


def _mask(s: str) -> str:
    return re.sub(r"(key=)[^&\s\"']+", r"\1***", str(s))


def gemini_grounded(query: str, *, api_key: str | None = None, model: str = "gemini-2.5-flash", opener=urllib.request.urlopen,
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
    err = ""
    for m in chain:
        req = urllib.request.Request(GEMINI_URL.format(model=m), data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": key})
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
    return {"ok": False, "text": "", "urls": [], "error": err}


def news_rss(keyword: str, *, opener=urllib.request.urlopen, limit: int = 8) -> dict:
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": keyword, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    try:
        with opener(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
            root = ET.fromstring(r.read())
        items = root.findall(".//item")[:limit]
        lines = [f"{i.findtext('title', '')}" for i in items]
        return {"ok": bool(lines), "text": "\n".join(lines), "urls": [i.findtext("link", "") for i in items], "error": None}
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


def collect(slot: str, kind: str, keyword: str, day: str, *, grounder=gemini_grounded, rss=news_rss,
            products: list[dict] | None = None, stock=stock_check, extra: dict | None = None) -> dict:
    warnings = []
    q = QUERY.get(kind, QUERY["info"]).format(kw=keyword)
    g = grounder(q)
    source = "grounding"
    if not g.get("ok"):
        g = rss(keyword)
        source = "rss"
        if not g.get("ok"):
            source = "none"
            warnings.append("facts_empty")
    facts = {"slot": slot, "day": day, "keyword": keyword, "source": source, "summary": g.get("text", ""),
             "sources": [u for u in g.get("urls", []) if u][:10], "products": [], "warnings": warnings}
    if extra:
        facts.update(extra)
    if products:
        ok, blocked = stock(products)
        facts["products"] = ok
        if blocked >= 2:
            warnings.append("coupang_blocked")
            facts["products"] = []
    if kind == "revenue":
        facts["install_ref"] = dict(INSTALL_REF)
    if kind == "revenue" and facts["products"]:
        sp = spec_grounded(facts["products"], grounder=grounder)
        facts["spec_text"], facts["spec_ok"] = sp["text"], sp["ok"]
        if not sp["ok"]:
            warnings.append("spec_missing")
    config.write_json(config.FACTS / f"{day}_{slot}_facts.json", facts)
    return facts
