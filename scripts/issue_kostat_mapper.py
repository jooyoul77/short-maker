"""#291 이슈 키워드 허브 — 1등 블로거 RSS · Google Trends · 떡상 레이더 DB · 블로그 키워드 → 통계청 후보(#288) 매핑.

수집(0원) → 키워드 병합 → data/brief/kostat_candidates.json 후보와 매핑 → mapped_topics.json/.md + 레이더 DB 허브 테이블.
렌더·TTS·업로드·발행·큐 투입은 하지 않는다. 표준 라이브러리 + 기존 모듈(kostat_topics.LLMClient, blog_auto.keywords.rank) 재사용.

  python -m scripts.issue_kostat_mapper [--dry-run] [--offline DIR] [--limit 20] [--days 3] [--per-blog 10]
                                       [--no-llm] [--no-trends] [--no-db] [--longtail] [--probe] [--selftest]

종료 코드: 0 정상 / 2 인자 오류 / 3 입력 없음(후보 파일 없음·4소스 전부 실패) / 4 파일 저장 실패 / 5 DB 오류
규칙·산출물: docs/issue-kostat-mapper.md
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date as _date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BLOGS = [("메르 (금융 1등)", "ranto28"), ("마린스토리 (리빙·가전)", "ganet0306"), ("헤이두 (쿠팡 살림템)", "hejdoo")]
RSS_URL = "https://rss.blog.naver.com/{id}.xml"
TRENDS = [("KR", "https://trends.google.com/trending/rss?geo=KR"), ("US", "https://trends.google.com/trending/rss?geo=US")]
GEO_WEIGHT = {"KR": 1.0, "US": 0.5}
HT_NS = "https://trends.google.com/trending/rss"
BRIEF_JSON = ROOT / "data" / "brief" / "kostat_candidates.json"
BRIEF_ARCHIVE = ROOT / "data" / "brief" / "kostat"
MAP_JSON = ROOT / "data" / "brief" / "mapped_topics.json"
MAP_MD = ROOT / "data" / "brief" / "mapped_topics.md"
STATE = ROOT / "data" / "issue_hub_state.json"
LOG_DIR = ROOT / "output" / "issue_hub"
FACTS_DIR = ROOT / "output" / "blog_auto" / "facts"
FIXTURES = ROOT / "tests" / "fixtures" / "issue_hub"
MAP_SCHEMA = "issue_kostat_map_v1"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) shorts-maker/issue-hub"
TIMEOUT, RETRY_SLEEP = 20, (1, 3)
KST = timezone(timedelta(hours=9))
SOURCES = ("naver_blog", "google_trends", "radar_db", "blog_keywords")
SOURCE_CAP = {"radar_db": 3.0}      # 한 소스가 상위를 독점하지 못하게(레이더는 비경제 키워드가 많다)
DEFAULT_CAP = 8.0
LLM_TOP = 5

SPORT_RE = re.compile(r"경기|중계|선발|득점|골(?![가-힣])|리그|\bvs\b|\bfc\b|f\.c\.|\bcup\b|\bmatch\b|standings|"
                      r"결혼|열애|이혼|컴백|콘서트|드라마|영화 개봉|아이돌|배우|가수|(?:^|\s)대(?:\s|$)")
LEXICON_RE = re.compile(
    r"물가|집값|전세|월세|금리|환율|주가|증시|반도체|수출|가계|소득|소비|고용|실업|출생|인구|난방|가스|전기|공과금|"
    r"(?<![가-힣])약(?![가-힣])|장바구니|식품|축산|원자재|관세|배달|통신|보험|대출|부동산|약값|의약|건강|병원|연금|세금|주택|아파트|월급|임금|경기침체")
EN_LEXICON_RE = re.compile(r"inflation|tariff|\bfed\b|interest rate|stock|oil price|gdp|jobs|unemployment|\bcpi\b|recession|"
                           r"mortgage|housing|layoff|dollar|economy|bitcoin|nvidia|micron|tesla")
STOPWORDS = {"그리고", "하지만", "이번", "오늘", "정말", "어떻게", "무엇", "있다면", "한가지", "이야기", "관련", "대한", "feat",
             "때문", "그냥", "너무", "진짜", "에서", "으로", "에게", "하는", "있는", "없는"}


class FetchError(Exception):
    pass


# ───────────────────────── 로그 ─────────────────────────
_LOG: list[str] = []
_SCRUB = [(re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<email>"), (re.compile(r"\b0\d{1,2}-\d{3,4}-\d{4}\b"), "<tel>"),
          (re.compile(r"(?i)(api[_-]?key|secret|token)=\S+"), r"\1=<hidden>")]


def log(msg: str) -> None:
    for rx, rep in _SCRUB:
        msg = rx.sub(rep, msg)
    _LOG.append(msg)
    print(msg, file=sys.stderr)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def now_iso() -> str:
    return datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00")


# ───────────────────────── 정규화·네트워크 ─────────────────────────
def norm(kw) -> str:
    s = unicodedata.normalize("NFKC", str(kw or "")).lower()
    s = re.sub(r"[^\w\s.%+&-]", " ", s).replace("_", " ")
    return re.sub(r"\s+", " ", s).strip(" .-")


def _valid_kw(k: str) -> bool:
    return len(k) >= 2 and not re.fullmatch(r"[\d\s.,%-]+", k) and k not in STOPWORDS


def fetch_bytes(url: str) -> bytes:
    last = "unknown"
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = f"http {e.code}"
        except Exception as e:  # noqa: BLE001 — URL·키가 메시지에 섞이지 않게 형식만 남긴다
            last = type(e).__name__
        if i < 2:
            time.sleep(RETRY_SLEEP[i])
    raise FetchError(last)


def _xml_root(raw: bytes):
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        raise FetchError("bad_xml") from None


# ───────────────────────── 소스 ①: 네이버 블로그 RSS ─────────────────────────
def _parse_dt(s: str):
    try:
        d = parsedate_to_datetime((s or "").strip())
        return d.astimezone(KST) if d.tzinfo else d.replace(tzinfo=KST)
    except (TypeError, ValueError):
        return None


def parse_naver_rss(xml_bytes: bytes) -> list[dict]:
    out = []
    for it in _xml_root(xml_bytes).iter("item"):
        g = lambda t: (it.findtext(t) or "").strip()  # noqa: E731
        out.append({"title": g("title"), "link": g("link"), "description": g("description"), "pubDate": g("pubDate"),
                    "published": _parse_dt(g("pubDate")), "category": g("category"), "tag": g("tag")})
    return out


def link_key(link: str) -> str:
    return (link or "").split("?")[0]


def title_keywords(title: str) -> list[str]:
    """tag 가 없을 때의 결정론 규칙: 한글·영문 어절 1개 + 연속 2~3어절 구."""
    toks = [t for t in re.findall(r"[가-힣A-Za-z0-9]+", unicodedata.normalize("NFKC", title or "")) if len(t) >= 2]
    toks = [t.lower() for t in toks if t.lower() not in STOPWORDS and not t.isdigit()]
    out = list(toks)
    for n in (2, 3):
        out += [" ".join(toks[i:i + n]) for i in range(len(toks) - n + 1)]
    seen, res = set(), []
    for k in out:
        if k not in seen:
            seen.add(k)
            res.append(k)
    return res[:12]


def naver_post_keywords(post: dict) -> list[tuple[str, float]]:
    """tag 2.0 · title 부분일치 +1.0 · category 토큰 0.5. 같은 글의 중복 키워드는 합산."""
    acc: dict[str, float] = {}
    title_n = norm(post["title"])
    tags = [norm(t) for t in re.split(r"[,#]", post.get("tag") or "")]
    tags = [t for t in tags if _valid_kw(t)][:12]
    for t in tags:
        acc[t] = acc.get(t, 0) + 2.0
        if t in title_n:
            acc[t] += 1.0
    if not tags:
        for t in title_keywords(post["title"]):
            t = norm(t)
            if _valid_kw(t):
                acc[t] = acc.get(t, 0) + 1.0
    for c in re.split(r"[/,]", post.get("category") or ""):
        c = norm(c)
        if _valid_kw(c):
            acc[c] = acc.get(c, 0) + 0.5
    return list(acc.items())


# ───────────────────────── 소스 ②: Google Trends RSS ─────────────────────────
def traffic_weight(s) -> float:
    m = re.search(r"([\d][\d,\.]*)\s*([만천kKmM]?)", str(s or ""))
    if not m:
        return 0.5
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return 0.5
    v *= {"만": 1e4, "천": 1e3, "k": 1e3, "m": 1e6}.get(m.group(2).lower(), 1)
    return 3.0 if v >= 10000 else 1.5 if v >= 2000 else 1.0 if v >= 1000 else 0.5


def parse_trends(xml_bytes: bytes, geo: str) -> list[dict]:
    q = lambda t: "{%s}%s" % (HT_NS, t)  # noqa: E731
    out = []
    for it in _xml_root(xml_bytes).iter("item"):
        news = it.find(q("news_item"))
        out.append({"geo": geo, "title": (it.findtext("title") or "").strip(),
                    "approx_traffic": (it.findtext(q("approx_traffic")) or "").strip(),
                    "news_title": ((news.findtext(q("news_item_title")) or "").strip() if news is not None else ""),
                    "news_url": ((news.findtext(q("news_item_url")) or "").strip() if news is not None else ""),
                    "pubDate": (it.findtext("pubDate") or "").strip()})
    return out


def classify_trend(title: str) -> tuple[bool, str]:
    """(통과 여부, 사유). 스포츠·연예 → sport, 외국어·음역 → foreign, 생활·경제 렉시콘 0개 → no_lexicon."""
    t = unicodedata.normalize("NFKC", title or "").lower()
    if SPORT_RE.search(t):
        return False, "sport"
    if not re.search(r"[가-힣]", t):
        return (True, "ok") if EN_LEXICON_RE.search(t) else (False, "foreign")
    if not LEXICON_RE.search(t):
        return False, "no_lexicon"
    return True, "ok"


# ───────────────────────── 소스 ③: 떡상 레이더 DB (읽기 전용) ─────────────────────────
def read_radar(db_file: Path | str | None, today: _date) -> tuple[list[dict], str]:
    """-> (rows, status). status: ok | no_db | error. 쓰기·log_search 호출 없음."""
    if db_file is None or not Path(db_file).exists():
        return [], "no_db"
    from studio import radar_db
    old = os.environ.get("RADAR_DB")
    os.environ["RADAR_DB"] = str(db_file)
    rows: list[dict] = []
    try:
        cut14 = (today - timedelta(days=14)).isoformat()
        counts: dict[str, int] = {}
        for s in radar_db.recent_searches(limit=200):
            if str(s.get("searched_at") or "")[:10] >= cut14:
                k = norm(s.get("keyword"))
                if _valid_kw(k):
                    counts[k] = counts.get(k, 0) + 1
        for k, n in counts.items():
            rows.append({"source": "radar_db", "source_key": "searches", "keyword": k, "weight": 1.0 + 0.5 * min(n, 3)})
        for v in radar_db.top_videos(limit=50):
            if str(v.get("collected_at") or "")[:10] < cut14:
                continue
            kw = None
            try:
                kw = json.loads(v.get("raw_json") or "{}").get("keyword")
            except (ValueError, AttributeError):
                kw = None
            k = norm(kw or v.get("title"))
            if _valid_kw(k):
                rows.append({"source": "radar_db", "source_key": str(v["video_id"]), "keyword": k,
                             "weight": 1.0 + min(float(v.get("viral_score") or 0) / 100, 3.0),
                             "title": v.get("title"), "published": v.get("published_at")})
        return rows, "ok"
    except Exception:  # noqa: BLE001 — sqlite 오류 등: 키·경로를 남기지 않고 형식만
        return [], "error"
    finally:
        if old is None:
            os.environ.pop("RADAR_DB", None)
        else:
            os.environ["RADAR_DB"] = old


# ───────────────────────── 소스 ④: 블로그 키워드 연계 ─────────────────────────
def read_blog_keywords(max_files: int = 6, facts_dir: Path | None = None) -> tuple[list[dict], int]:
    d = facts_dir or FACTS_DIR
    files = sorted(d.glob("*_keywords.json"), key=lambda p: p.name, reverse=True)[:max_files] if d.exists() else []
    rows = []
    for p in files:
        try:
            j = json.loads(p.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        day = p.name[:10]
        k = norm(j.get("keyword"))
        if _valid_kw(k):
            rows.append({"source": "blog_keywords", "source_key": p.name, "keyword": k, "weight": 1.5, "published": day})
        for c in j.get("candidates") or []:
            k = norm(c.get("keyword"))
            if _valid_kw(k):
                try:
                    m = float(c.get("monthly") or 0)
                except (TypeError, ValueError):
                    m = 0.0
                rows.append({"source": "blog_keywords", "source_key": p.name, "keyword": k,
                             "weight": 1.0 + min(m / 10000, 1.0), "published": day})
    return rows, len(files)


def longtail_keywords(seeds: list[str], exclude: set[str]) -> tuple[list[dict], str]:
    """네이버 검색광고 API 확장. blog_auto.keywords.rank() 재사용, select() 는 호출하지 않는다(파일을 쓴다)."""
    try:
        from blog_auto import config, keywords as bk
        names = ("NAVER_AD_CUSTOMER_ID", "NAVER_AD_ACCESS_LICENSE", "NAVER_AD_SECRET_KEY")
        if not config.has_env(*names):
            return [], "keyword_api_off"
        from scripts import sa_keywords
        e = {**config.env_file()}
        env = {k: e.get(k, "") for k in names}
        pool = []
        for seed in seeds[:3]:
            with contextlib.redirect_stderr(io.StringIO()):          # fetch() 가 stderr 에 식별자를 찍을 수 있다
                pool += sa_keywords.fetch(seed, env) or []
        ranked = bk.rank(pool, 6, exclude=exclude)
        rows = [{"source": "blog_keywords", "source_key": "longtail", "keyword": norm(r["keyword"]), "weight": 1.2}
                for r in ranked if _valid_kw(norm(r["keyword"]))]
        return rows, "ok" if rows else "keyword_api_off"
    except Exception as e:  # noqa: BLE001
        return [], f"keyword_api_off:{type(e).__name__}"


# ───────────────────────── 병합 ─────────────────────────
class Collector:
    """(source, source_key, keyword) 단위로 가중치를 합산해 DB 행의 유일성과 맞춘다."""

    def __init__(self, day: str):
        self.day, self.rows = day, {}

    def add(self, source, source_key, keyword, weight, title=None, url=None, published=None, extra=None):
        k = norm(keyword)
        if not _valid_kw(k):
            return
        key = (source, source_key, k)
        r = self.rows.get(key)
        if r is None:
            self.rows[key] = {"day": self.day, "source": source, "source_key": source_key, "keyword": k,
                              "weight": float(weight), "title": title, "url": url, "published": published,
                              "extra_json": json.dumps(extra, ensure_ascii=False) if extra else None}
        else:
            r["weight"] += float(weight)
            r["title"], r["url"] = r["title"] or title, r["url"] or url

    def list(self) -> list[dict]:
        return list(self.rows.values())


def merge_keywords(rows: list[dict]) -> list[dict]:
    by: dict[str, dict] = {}
    for r in rows:
        e = by.setdefault(r["keyword"], {"keyword": r["keyword"], "per_source": {}, "titles": [], "urls": []})
        e["per_source"][r["source"]] = e["per_source"].get(r["source"], 0.0) + r["weight"]
        if r.get("title") and r["title"] not in e["titles"] and len(e["titles"]) < 3:
            e["titles"].append(r["title"])
        if r.get("url") and r["url"] not in e["urls"] and len(e["urls"]) < 3:
            e["urls"].append(r["url"])
    out = []
    for e in by.values():
        w = sum(min(v, SOURCE_CAP.get(s, DEFAULT_CAP)) for s, v in e["per_source"].items())
        if len(e["per_source"]) >= 3:
            w += 1.0
        out.append({"keyword": e["keyword"], "weight": round(w, 3), "sources": sorted(e["per_source"]),
                    "titles": e["titles"], "urls": e["urls"]})
    out.sort(key=lambda x: (-x["weight"], x["keyword"]))
    return out


# ───────────────────────── 매핑 ─────────────────────────
def load_candidates(offline: Path | None) -> tuple[list[dict] | None, str]:
    paths = [offline / "kostat_candidates.json"] if offline else [BRIEF_JSON]
    if not offline and BRIEF_ARCHIVE.exists():
        paths += sorted(BRIEF_ARCHIVE.glob("*.json"), reverse=True)[:1]
    for p in paths:
        if p.exists():
            try:
                return list(json.loads(p.read_text(encoding="utf-8-sig")).get("candidates") or []), p.name
            except (OSError, ValueError):
                continue
    return None, ""


def cand_text(c: dict) -> str:
    s = c.get("source") or {}
    parts = [c.get("title", ""), *(c.get("hook") or []), c.get("why_crisis", ""),
             *[n.get("label", "") for n in c.get("numbers") or []], s.get("title", ""), s.get("label", "")]
    return norm(" ".join(str(p) for p in parts))


def score_candidate(c: dict, kws: list[dict], today: _date) -> tuple[float, list[dict]]:
    text = cand_text(c)
    hits, score = [], 0.0
    for k in kws:
        kw = k["keyword"]
        if len(kw) < 2:
            continue
        toks = [t for t in kw.split() if len(t) >= 2]
        if kw in text:
            score += k["weight"] * 1.5
            hits.append(k)
        elif len(toks) >= 2 and all(t in text for t in toks):
            score += k["weight"] * 1.0
            hits.append(k)
    if not hits:
        return 0.0, []
    try:
        d = (today - _date.fromisoformat(str((c.get("source") or {}).get("published", ""))[:10])).days
        if 0 <= d <= 7:
            score += 1.0
    except ValueError:
        pass
    tier = (c.get("quality") or {}).get("tier")
    score += 0.5 if tier == "crisis" else -0.5 if tier == "calm" else 0.0
    score += 0.5 * (len(hits) - 1)
    return round(score, 3), hits


def map_topics(cands: list[dict], kws: list[dict], today: _date):
    topics, unmatched = [], []
    for c in cands:
        sc, hits = score_candidate(c, kws, today)
        if not hits:
            unmatched.append({"kostat_id": c.get("id"), "title": c.get("title")})
            continue
        s = c.get("source") or {}
        topics.append({"kostat_id": c.get("id"), "title": c.get("title"), "kostat_title": s.get("title"), "url": s.get("url"),
                       "published": s.get("published"), "numbers": c.get("numbers") or [],
                       "keywords": [h["keyword"] for h in sorted(hits, key=lambda h: -h["weight"])],
                       "keyword_sources": {h["keyword"]: h["sources"] for h in hits},
                       "score": sc, "why_now": c.get("why_crisis", ""), "tier": (c.get("quality") or {}).get("tier"),
                       "llm": "fallback:none"})
    topics.sort(key=lambda t: -t["score"])
    return topics, unmatched


LLM_SYSTEM = ("너는 통계 쇼츠 편집자다. 숫자를 새로 만들지 마라. 주어진 이슈 키워드 중 이 통계청 후보와 실제로 관련 있는 것만 고르고, "
              "'왜 지금 이 통계를 봐야 하는지'를 한 줄(40자 안팎)로 써라. 입력에 없는 숫자는 쓰지 마라. "
              '출력은 JSON 하나: {"keywords":["..."],"why_now":"..."}')


def _nums(s: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", s or ""))


def llm_assist(topics: list[dict], cands: dict, llm, dropped: list[dict]) -> str:
    from scripts import kostat_topics as kt
    used = "fallback:none"
    for t in topics[:LLM_TOP]:
        user = json.dumps({"후보": t["title"], "출처 제목": t["kostat_title"], "숫자": t["numbers"], "이유": t["why_now"],
                           "이슈 키워드": t["keywords"]}, ensure_ascii=False)
        try:
            txt, model = llm.ask(LLM_SYSTEM, user)
        except kt.LLMError:
            log("llm_fail: no_llm — 결정론 폴백")
            break
        res = kt.parse_llm_json(txt)
        if not res or not isinstance(res.get("why_now"), str):
            dropped.append({"reason": "llm_bad_output", "detail": t["kostat_id"]})
            continue
        chosen = [norm(k) for k in (res.get("keywords") or []) if isinstance(k, str)]
        chosen = [k for k in chosen if k in set(t["keywords"])]            # 입력 집합에 있는 것만
        allowed = _nums(json.dumps(t["numbers"], ensure_ascii=False) + " " + str(t["kostat_title"]))
        bad = (_nums(res["why_now"]) | _nums(" ".join(map(str, res.get("keywords") or [])))) - allowed
        if bad:
            dropped.append({"reason": "llm_number_not_in_source", "detail": f"{t['kostat_id']}: {', '.join(sorted(bad))}"})
            continue
        if not res["why_now"].strip() or len(res["why_now"]) > 80:
            dropped.append({"reason": "llm_bad_output", "detail": t["kostat_id"]})
            continue
        t["why_now"], t["llm"] = res["why_now"].strip(), model
        if chosen:
            t["keywords"] = chosen
        used = model
    return used


# ───────────────────────── 산출물 ─────────────────────────
def render_md(out: dict) -> str:
    r = out["run"]
    S = r["sources"]
    esc = lambda s: str(s if s is not None else "").replace("|", "/").replace("\n", " ")  # noqa: E731
    L = [f"# 이슈 × 통계청 매핑 — {r['date']}",
         f"소스: 블로그 {S['naver_blog'].get('items', 0)} · 트렌드 {S['google_trends'].get('kept', 0)}/{S['google_trends'].get('items', 0)} · "
         f"레이더 {S['radar_db'].get('keywords', 0)} · 블로그키워드 {S['blog_keywords'].get('files', 0)} · LLM {r['llm']}",
         '다음: `python -m scripts.generate_issue_script --topic "<제목>" --facts data/brief/kostat_facts/<id>.json --dry-run`',
         "", "| # | 이슈 키워드 | 통계청 후보 | 핵심 숫자 | 왜 지금 | 링크 | 점수 |", "|---|---|---|---|---|---|---|"]
    for i, t in enumerate(out["topics"], 1):
        nums = ", ".join(f"{n.get('label', '')} {n.get('value', '')}{n.get('unit', '')}" for n in t["numbers"][:3])
        L.append(f"| {i} | {esc(', '.join(t['keywords'][:4]))} | {esc(t['title'])} ({esc(t['kostat_title'])}) | {esc(nums)} | "
                 f"{esc(t['why_now'])} | [원문]({t['url']}) | {t['score']} |")
    if not out["topics"]:
        L.append("| - | (매칭된 후보 없음) | | | | | |")
    L += ["", "## 걸러진 검색어(offtopic)", ""]
    L += [f"- {o['keyword']} ({o['source']}·{o['reason']})" for o in out["offtopic"]] or ["- 없음"]
    L += ["", "## 매칭 안 된 키워드", ""]
    L += [f"- {u['keyword']} ({u['weight']})" for u in out["unmatched"]] or ["- 없음"]
    L += ["", "## 매칭 안 된 통계청 후보", ""]
    L += [f"- {u['kostat_id']} — {u['title']}" for u in out["unmatched_candidates"]] or ["- 없음"]
    L += ["", "## 버린 응답", ""] + ([f"- {d['reason']} — {d['detail']}" for d in out["dropped"]] or ["- 없음"])
    L += ["", "## 소스 상태", ""]
    for k in SOURCES:
        v = S[k]
        L.append(f"- {k}: {'ok' if v.get('ok') else ('건너뜀' if v.get('skipped') else '실패')} "
                 + " ".join(f"{a}={b}" for a, b in v.items() if a not in ("ok", "skipped")))
    L.append(f"- longtail: {r['longtail']}")
    return "\n".join(L) + "\n"


# ───────────────────────── 실행 ─────────────────────────
def _fetch_or_read(offline: Path | None, fname: str, url: str) -> bytes:
    if offline is not None:
        p = offline / fname
        if not p.exists():
            raise FetchError("no_fixture")
        return p.read_bytes()
    return fetch_bytes(url)


def _load_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def run(a) -> int:  # noqa: C901
    day = a.date or datetime.now(KST).strftime("%Y-%m-%d")
    try:
        today = _date.fromisoformat(day)
    except ValueError:
        print("--date 는 YYYY-MM-DD", file=sys.stderr)
        return 2
    offline = Path(a.offline) if a.offline else None
    if offline is not None and not offline.is_dir():
        print("--offline 폴더가 없습니다", file=sys.stderr)
        return 2
    _LOG.clear()
    col = Collector(day)
    st: dict[str, dict] = {k: {"ok": False} for k in SOURCES}
    offtopic: list[dict] = []
    dropped: list[dict] = []
    state = _load_state()
    last_links = dict(state.get("last_links") or {})

    # ① 네이버 블로그
    n_items = n_new = n_ok = 0
    for label, bid in BLOGS:
        try:
            posts = parse_naver_rss(_fetch_or_read(offline, f"naver_{bid}.xml", RSS_URL.format(id=bid)))
        except FetchError as e:
            log(f"naver_blog {bid}: fail {e}")
            continue
        n_ok += 1
        recent = [p for p in posts if p["published"] and (today - p["published"].date()).days <= a.days][:a.per_blog]
        prev = last_links.get(bid)
        seen = [link_key(p["link"]) for p in recent]
        n_new += seen.index(prev) if prev in seen else len(recent)
        if posts:
            last_links[bid] = link_key(posts[0]["link"])
        for p in recent:
            for k, w in naver_post_keywords(p):
                col.add("naver_blog", bid, k, w, p["title"], link_key(p["link"]), p["published"].strftime("%Y-%m-%d"))
        n_items += len(recent)
        log(f"naver_blog {bid}: posts={len(posts)} recent={len(recent)}")
    st["naver_blog"] = {"ok": n_ok > 0, "items": n_items, "new": n_new, "blogs_ok": n_ok}

    # ② Google Trends
    if a.no_trends:
        st["google_trends"] = {"ok": False, "skipped": True}
    else:
        n_items = kept = n_ok = 0
        for geo, url in TRENDS:
            try:
                items = parse_trends(_fetch_or_read(offline, f"trends_{geo}.xml", url), geo)
            except FetchError as e:
                log(f"google_trends {geo}: fail {e}")
                continue
            n_ok += 1
            for it in items:
                n_items += 1
                ok, why = classify_trend(it["title"])
                if not ok:
                    offtopic.append({"keyword": norm(it["title"]) or it["title"], "source": f"google_trends:{geo}", "reason": why})
                    continue
                kept += 1
                col.add("google_trends", geo, it["title"], traffic_weight(it["approx_traffic"]) * GEO_WEIGHT.get(geo, 0.5),
                        it["news_title"], it["news_url"], None, {"traffic": it["approx_traffic"]})
        st["google_trends"] = {"ok": n_ok > 0, "items": n_items, "kept": kept, "offtopic": n_items - kept}
        log(f"google_trends: items={n_items} kept={kept}")

    # ③ 떡상 레이더 DB (읽기 전용)
    radar_file: Path | None
    tmp_copy = None
    if offline is not None:
        src_db = next((offline / n for n in ("radar.db", "radar_sample.db") if (offline / n).exists()), None)
        if src_db is not None:
            tmp_copy = Path(tempfile.mkdtemp(prefix="hub_radar_")) / "r.db"
            shutil.copyfile(src_db, tmp_copy)       # 읽기 시 WAL 부산물이 픽스처 폴더에 남지 않게
        radar_file = tmp_copy
    else:
        from studio import radar_db
        radar_file = radar_db.db_path()
    try:
        rrows, rstat = read_radar(radar_file, today)
    finally:
        if tmp_copy is not None:
            shutil.rmtree(tmp_copy.parent, ignore_errors=True)
    for r in rrows:
        col.add(r["source"], r["source_key"], r["keyword"], r["weight"], r.get("title"), None, r.get("published"))
    st["radar_db"] = {"ok": rstat == "ok", "keywords": len(rrows), "status": rstat}
    log(f"radar_db: status={rstat} keywords={len(rrows)}")

    # ④ 블로그 키워드 (blog_auto 가 이미 고른 키워드 파일)
    brows, nfiles = read_blog_keywords(facts_dir=(offline / "facts") if offline is not None else None)
    for r in brows:
        col.add(r["source"], r["source_key"], r["keyword"], r["weight"], None, None, r.get("published"))
    st["blog_keywords"] = {"ok": nfiles > 0, "files": nfiles, "keywords": len(brows)}
    log(f"blog_keywords: files={nfiles} keywords={len(brows)}")

    active = [k for k in SOURCES if not st[k].get("skipped")]
    if not any(st[k]["ok"] for k in active):
        print("4개 소스 전부 실패", file=sys.stderr)
        return 3

    merged = merge_keywords(col.list())
    # 장기 키워드 확장(선택)
    longtail = "off"
    if a.longtail:
        if offline is not None:
            longtail = "keyword_api_off:offline"
        else:
            lrows, longtail = longtail_keywords([m["keyword"] for m in merged[:3]], {m["keyword"] for m in merged})
            for r in lrows:
                col.add(r["source"], r["source_key"], r["keyword"], r["weight"])
            if lrows:
                merged = merge_keywords(col.list())
                st["blog_keywords"]["longtail"] = len(lrows)
    top = merged[:a.limit]
    cands, cand_src = load_candidates(offline)
    if cands is None:
        print("kostat_candidates.json 없음 — 먼저 python -m scripts.kostat_topics", file=sys.stderr)
        return 3
    topics, unmatched_c = map_topics(cands, top, today)
    matched = {k for t in topics for k in t["keywords"]}
    unmatched_kw = [{"keyword": m["keyword"], "weight": m["weight"]} for m in merged[:a.limit] if m["keyword"] not in matched]

    llm_name = "fallback:none"
    if not a.no_llm and offline is None and topics:
        try:
            from scripts import kostat_topics as kt
            llm_name = llm_assist(topics, {c.get("id"): c for c in cands}, kt.LLMClient(), dropped)
        except Exception as e:  # noqa: BLE001
            log(f"llm_skip {type(e).__name__}")

    out = {"schema": MAP_SCHEMA, "generated_at": now_iso(),
           "run": {"date": day, "days": a.days, "limit": a.limit, "llm": llm_name, "longtail": longtail, "sources": st,
                   "candidates_file": cand_src, "db": {"ok": None, "inserted_keywords": 0, "mapped_topics": 0}},
           "keywords": [{"keyword": m["keyword"], "weight": m["weight"], "sources": m["sources"]} for m in top],
           "topics": topics, "offtopic": offtopic, "unmatched": unmatched_kw, "unmatched_candidates": unmatched_c,
           "dropped": dropped}
    log(f"mapped topics={len(topics)} unmatched_candidates={len(unmatched_c)} offtopic={len(offtopic)} dropped={len(dropped)}")

    if a.dry_run:
        out["run"]["db"] = {"ok": None, "skipped": "dry_run"}
        print(json.dumps({"run": out["run"], "topics": [{k: t[k] for k in ("kostat_id", "title", "keywords", "score", "llm")}
                                                       for t in topics], "offtopic": len(offtopic)}, ensure_ascii=False, indent=1))
        return 0

    rc = 0
    # DB (offline 은 RADAR_DB 가 명시됐을 때만 — 실DB 접근 0)
    if a.no_db:
        out["run"]["db"] = {"ok": None, "skipped": "no_db"}
    elif offline is not None and not os.environ.get("RADAR_DB"):
        out["run"]["db"] = {"ok": None, "skipped": "offline_no_RADAR_DB"}
    else:
        try:
            from studio import radar_db
            n1 = radar_db.upsert_hub_keywords(col.list())
            n2 = radar_db.upsert_hub_topics([{"day": day, "kostat_id": t["kostat_id"], "title": t["title"],
                                              "kostat_title": t["kostat_title"], "url": t["url"], "published": t["published"],
                                              "keywords_json": t["keywords"], "numbers_json": t["numbers"], "score": t["score"],
                                              "why_now": t["why_now"], "tier": t["tier"]} for t in topics])
            out["run"]["db"] = {"ok": True, "inserted_keywords": n1, "mapped_topics": n2}
        except Exception as e:  # noqa: BLE001
            log(f"db_fail {type(e).__name__}")
            out["run"]["db"] = {"ok": False, "error": type(e).__name__}
            rc = 5
    try:
        _atomic_write(MAP_JSON, json.dumps(out, ensure_ascii=False, indent=1))
        _atomic_write(MAP_MD, render_md(out))
    except OSError as e:
        print(f"파일 저장 실패: {type(e).__name__}", file=sys.stderr)
        return 4
    if offline is None:
        try:
            state.update({"schema": "issue_hub_state_v1", "last_links": last_links, "updated": now_iso(),
                          "sources": {k: {"ok": v.get("ok"), "items": v.get("items", v.get("keywords", v.get("files")))}
                                      for k, v in st.items()}})
            _atomic_write(STATE, json.dumps(state, ensure_ascii=False, indent=1))
            _atomic_write(LOG_DIR / f"run_{day}.log", "\n".join(_LOG) + "\n")
        except OSError:
            pass
    return rc


# ───────────────────────── probe / selftest / CLI ─────────────────────────
def probe() -> int:
    ok_any = False
    for label, bid in BLOGS:
        try:
            n = len(parse_naver_rss(fetch_bytes(RSS_URL.format(id=bid))))
            print(f"[OK ] naver {bid}: item {n}")
            ok_any = True
        except FetchError as e:
            print(f"[FAIL] naver {bid}: {e}")
    for geo, url in TRENDS:
        try:
            print(f"[OK ] trends {geo}: item {len(parse_trends(fetch_bytes(url), geo))}")
            ok_any = True
        except FetchError as e:
            print(f"[FAIL] trends {geo}: {e}")
    from studio import radar_db
    p = radar_db.db_path()
    print(f"[{'OK ' if p.exists() else 'FAIL'}] radar_db: {'있음' if p.exists() else '없음'}")
    c, name = load_candidates(None)
    print(f"[{'OK ' if c is not None else 'FAIL'}] 후보 파일: {name or '없음'} ({len(c or [])}건)")
    return 0 if ok_any or c is not None else 3


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="#291 이슈 키워드 허브 → 통계청 후보 매핑")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--days", type=int, default=3)
    p.add_argument("--per-blog", dest="per_blog", type=int, default=10)
    p.add_argument("--date", default=None, help="기준일 YYYY-MM-DD(기본 오늘 KST)")
    p.add_argument("--dry-run", dest="dry_run", action="store_true")
    p.add_argument("--offline", default=None, metavar="DIR")
    p.add_argument("--no-llm", dest="no_llm", action="store_true")
    p.add_argument("--no-trends", dest="no_trends", action="store_true")
    p.add_argument("--no-db", dest="no_db", action="store_true")
    p.add_argument("--longtail", action="store_true")
    p.add_argument("--probe", action="store_true")
    p.add_argument("--selftest", action="store_true")
    return p


def selftest() -> int:
    ok = True

    def chk(name, cond, extra=""):
        nonlocal ok
        print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}".rstrip())
        ok = ok and bool(cond)

    g = globals()
    keep = {k: g[k] for k in ("MAP_JSON", "MAP_MD", "STATE", "LOG_DIR")}
    old_db = os.environ.get("RADAR_DB")
    try:
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            g.update(MAP_JSON=td / "m.json", MAP_MD=td / "m.md", STATE=td / "s.json", LOG_DIR=td / "log")
            os.environ["RADAR_DB"] = str(td / "t.db")
            chk("픽스처 존재", (FIXTURES / "trends_KR.xml").exists() and (FIXTURES / "kostat_candidates.json").exists())
            posts = parse_naver_rss((FIXTURES / "naver_ranto28.xml").read_bytes())
            chk("parse_naver_rss", len(posts) >= 3 and len(posts[0]["tag"].split(",")) >= 4, f"{len(posts)}건")
            chk("norm", norm('  "ＡＩ"   반도체  수출 ') == "ai 반도체 수출")
            tr = parse_trends((FIXTURES / "trends_KR.xml").read_bytes(), "KR")
            chk("parse_trends", len(tr) == 10, f"{len(tr)}건")
            chk("traffic_weight", [traffic_weight(x) for x in ("500+", "1000+", "1만+")] == [0.5, 1.0, 3.0])
            chk("노이즈 필터", classify_trend("arsenal f.c. vs afc bournemouth")[1] == "sport" and classify_trend("약")[0]
                and classify_trend("부동산")[0])
            a = build_parser().parse_args(["--offline", str(FIXTURES), "--date", "2026-12-14", "--no-llm"])
            rc = run(a)
            chk("offline 실행 rc=0", rc == 0, f"rc={rc}")
            chk("산출물 생성", g["MAP_JSON"].exists() and g["MAP_MD"].exists())
            n1 = __import__("studio.radar_db", fromlist=["x"]).hub_stats()
            run(a)
            n2 = __import__("studio.radar_db", fromlist=["x"]).hub_stats()
            chk("DB 멱등(행 수 불변)", n1["hub_topics"] == n2["hub_topics"] and n1["hub_keywords"] == n2["hub_keywords"], str(n1["hub_topics"]))
            empty = td / "empty"
            empty.mkdir()
            chk("후보 없음 -> rc=3", run(build_parser().parse_args(["--offline", str(empty), "--date", "2026-12-14"])) == 3)
    finally:
        g.update(keep)
        if old_db is None:
            os.environ.pop("RADAR_DB", None)
        else:
            os.environ["RADAR_DB"] = old_db
    print("ALL PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    p = build_parser()
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if a.limit < 1 or a.days < 0 or a.per_blog < 1:
        print("--limit·--per-blog 는 1 이상, --days 는 0 이상", file=sys.stderr)
        return 2
    if a.selftest:
        return selftest()
    if a.probe:
        return probe()
    return run(a)


if __name__ == "__main__":
    raise SystemExit(main())
