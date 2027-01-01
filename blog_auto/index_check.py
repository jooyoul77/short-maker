"""#289 네이버 블로그 노출 점검. LLM·브라우저 없이 urllib 만. 실패는 UNKNOWN(모드 판정에 안 쓴다).
python -m blog_auto.index_check [--dry] [--limit N] [--gap SEC] [--probe]"""
from __future__ import annotations

import argparse
import html as htmllib
import random
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from . import alert, circuit, config, ledger

STATE = circuit.STATE                                 # 커밋 대상(금떵이가 GitHub에서 읽는다)
MIRROR = config.REPORTS / "index_health.json"         # 로컬 사본(rendered/ 는 gitignore)
SEARCH_URL = "https://m.search.naver.com/search.naver?where=m_blog&query={q}"
FALLBACK_URL = "https://search.naver.com/search.naver?ssc=tab.blog.all&sm=tab_jum&query={q}"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
HEADERS = {"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9", "Referer": "https://blog.naver.com/"}
BLOCK_WORDS = ["nid.naver.com", "captcha", "자동입력 방지", "비정상적인 접근", "일시적으로 제한"]
WEAK_BLOCK = ("nid.naver.com", "captcha")   # 정상 검색 결과 페이지의 로그인 스크립트에도 들어 있다(실측 2026-12-14) → 짧은 페이지에서만 차단으로 본다
WEAK_MAX_LEN = 30000
NO_RESULT_WORDS = ["검색결과가 없습니다", "no_result", "검색 결과가 없습니다"]
LOGNO_RE = re.compile(r"blog\.naver\.com/(?:PostView\.naver\?blogId=ohjooyoul&)?(?:ohjooyoul/)?(?:logNo=)?(\d{8,})")
EXTERNAL_SLOTS = {"blogger_0800"}


def norm_title(s: str) -> str:
    return re.sub(r"\s+", " ", htmllib.unescape(str(s or ""))).strip()


def log_no_of(url: str) -> str:
    m = LOGNO_RE.search(url or "")
    return m.group(1) if m else ""


def fetch(url: str, timeout: int = 12) -> tuple[int, str]:
    """-> (status, html). 예외는 (0, '') 로 돌려 UNKNOWN 이 되게 한다."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def _visible_text(page: str) -> str:
    """검색창 value·<title>·스크립트에 들어 있는 질의 문자열이 제목 일치로 오인되지 않게 걷어낸다."""
    t = re.sub(r"<(script|style|title)\b.*?</\1>|<input\b[^>]*>", " ", page, flags=re.S | re.I)
    return norm_title(re.sub(r"<[^>]+>", "", t))


def judge(page: str, status: int, log_no: str, title: str) -> tuple[str, str, str]:
    """7단계 판정 -> (verdict, reason, evidence)"""
    if status != 200:
        r = "fetch_failed" if status == 0 else f"http_{status}"
        return "UNKNOWN", r, f"요청 실패({r})"
    low = page.lower()
    if any(w.lower() in low for w in BLOCK_WORDS if w not in WEAK_BLOCK or len(page) < WEAK_MAX_LEN):
        return "UNKNOWN", "blocked", "차단·캡차 문구 감지"
    if len(page) < 2000:
        return "UNKNOWN", "empty_response", f"응답이 너무 짧음({len(page)}자)"
    if log_no and (f"/ohjooyoul/{log_no}" in page or f"logNo={log_no}" in page):
        return "INDEXED", "log_no_found", f"1페이지에서 logNo {log_no} 발견"
    if not log_no and norm_title(title) and norm_title(title) in _visible_text(page):
        return "INDEXED", "title_found", "1페이지에서 제목 완전일치 발견"
    if any(w in page for w in NO_RESULT_WORDS):
        return "MISSING", "no_result", "검색결과 없음 문구 확인"
    return "MISSING", "not_in_page1", ("1페이지에 logNo 미발견(결과 페이지 정상)" if log_no else "1페이지에 제목 완전일치 없음(결과 페이지 정상)")


def rss_items(xml_text: str, limit: int = 5) -> list[dict]:
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for it in root.iter("item"):
        title, link, pub = (it.findtext(k) or "" for k in ("title", "link", "pubDate"))
        try:
            dt = parsedate_to_datetime(pub)
            dt = dt.astimezone(config.KST).replace(tzinfo=None) if dt.tzinfo else dt
            stamp = dt.strftime("%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            stamp = ""
        out.append({"date": stamp[:10], "sort": stamp, "slot": "", "title": norm_title(title), "url": link.strip()})
        if len(out) >= limit:
            break
    return out


def is_test_title(title) -> bool:
    """[TEST] 접두 글은 노출 판정·정보글 집계에서 뺀다(2027-01-01 주열님 지시)."""
    return str(title or "").lstrip().upper().startswith("[TEST]")


def count_info_posts(rows=None) -> int:
    """safe 기간에 낸 실제 네이버 정보글 수(발행 성공, [TEST]·외부 슬롯 제외)."""
    return sum(1 for r in (ledger.read() if rows is None else rows)
               if r.get("state") == "published" and str(r.get("slot", "")).startswith("naver")
               and r.get("slot") not in EXTERNAL_SLOTS and not is_test_title(r.get("title", "")))


def collect(limit: int = 5, rows=None, rss_text: str | None = None) -> list[dict]:
    """ledger published + RSS 를 합쳐 최신순 limit 편. 제목 정규화로 중복 제거."""
    posts = []
    for r in (ledger.read() if rows is None else rows):
        if r.get("state") == "published" and r.get("slot") not in EXTERNAL_SLOTS and not is_test_title(r.get("title", "")):
            posts.append({"date": r.get("date", ""), "sort": f"{r.get('date', '')} {r.get('at', '')}".strip(), "slot": r.get("slot", ""),
                          "title": norm_title(r.get("title", "")), "url": r.get("url", ""), "keyword": r.get("keyword", "")})
    if rss_text is None:
        st, rss_text = fetch(config.NAVER_RSS)
        rss_text = rss_text if st == 200 else ""
    posts += [p for p in rss_items(rss_text, limit) if not is_test_title(p.get("title", ""))]
    posts.sort(key=lambda p: p["sort"], reverse=True)
    seen, out = set(), []
    for p in posts:
        k = norm_title(p["title"]) or p["url"]
        if k in seen:
            continue
        seen.add(k)
        out.append(p)
    return out[:limit]


def _query(p: dict) -> str:
    return quote((p.get("title") or p.get("keyword") or "")[:60])


def check_post(p: dict, fetcher=fetch) -> dict:
    """한 글 점검(요청 1~2건). 모바일 → 200 아니거나 2000자 미만이면 PC 1회."""
    q, log_no = _query(p), log_no_of(p.get("url", ""))
    st, page = fetcher(SEARCH_URL.format(q=q))
    if st != 200 or len(page) < 2000:
        st2, page2 = fetcher(FALLBACK_URL.format(q=q))
        if st2 == 200 and len(page2) >= len(page):
            st, page = st2, page2
    v, reason, ev = judge(page, st, log_no, p.get("title", ""))
    return {"date": p.get("date", ""), "slot": p.get("slot", ""), "title": p.get("title", ""), "log_no": log_no,
            "url": p.get("url", ""), "query": p.get("title") or p.get("keyword", ""), "verdict": v, "reason": reason,
            "evidence": ev, "html_len": len(page), "_page": page}


def _summary(posts: list[dict], mode: str, why: str) -> list[str]:
    c = {k: sum(1 for p in posts if p["verdict"] == k) for k in circuit.VERDICTS}
    word = "안전모드" if mode == "safe" else "정상모드"
    return [f"최근 {len(posts)}편 중 노출 {c['INDEXED']} · 누락 {c['MISSING']} · 미확인 {c['UNKNOWN']} → {word} 유지/적용 ({why})"]


def refresh(cfg=None, path=None, *, dry=False, limit=None, gap=None, fetcher=fetch, sleep=time.sleep, rows=None,
            rss_text=None, now: datetime | None = None, mirror=None) -> dict:
    """점검 → circuit.decide → 저장 → 모드 변경 알림. 반환은 저장될 상태 dict."""
    cfg = cfg if cfg is not None else config.load_schedule()
    ic = cfg.get("index_check") or {}
    limit = int(limit or ic.get("limit", 5))
    gap = float(ic.get("gap_sec", 15) if gap is None else gap)
    now = now or config.now_kst()
    path = path or STATE
    st = circuit.load(path)
    pol = circuit.policy(cfg)
    posts = []
    for i, p in enumerate(collect(limit, rows, rss_text)):
        if i and gap > 0:
            sleep(max(1.0, gap + random.uniform(-3, 3)))
        r = check_post(p, fetcher)
        r.pop("_page", None)
        r["checked_at"] = circuit.iso(now)
        posts.append(r)
    old = st.get("mode") if st.get("mode") in ("safe", "normal") else "safe"
    new, why = circuit.decide(posts, old, pol, manual_until=st.get("manual_until", ""), now=now,
                          info_posts=count_info_posts(rows))
    streak_i = next((i for i, p in enumerate(posts) if p["verdict"] != "INDEXED"), len(posts))
    streak_m = 0
    for p in posts:
        if p["verdict"] != "MISSING":
            break
        streak_m += 1
    cnt = {k.lower(): sum(1 for p in posts if p["verdict"] == k) for k in circuit.VERDICTS}
    hist = list(st.get("history") or [])
    out = {**st, "schema": "blog_index_health_v1", "updated_at": circuit.iso(now), "checked_at": circuit.iso(now),
           "blog_id": config.NAVER_BLOG_ID, "mode": new, "counts": cnt,
           "streak": {"indexed_from_newest": streak_i, "missing": streak_m}, "posts": posts,
           "summary": _summary(posts, new, why),
           "action_hint": "MISSING 2편 이상이면 안전모드 유지 / 최신 3편 연속 INDEXED 면 normal 복귀"}
    out.setdefault("mode_changed_at", circuit.iso(now))
    out.setdefault("mode_reason", "")
    out.setdefault("manual_until", "")
    if new != old:
        out["mode_changed_at"], out["mode_reason"] = circuit.iso(now), why
        hist.append({"at": circuit.iso(now), "from": old, "to": new, "reason": why})
    out["history"] = hist[-20:]
    if dry:
        return out
    tmp = path.with_suffix(".tmp")
    config.write_json(tmp, out)
    tmp.replace(path)
    try:
        config.write_json(mirror or MIRROR, out)
    except OSError:
        pass
    if new != old:
        try:
            alert.raise_error("index_drop", "index", now.strftime("%Y-%m-%d"), f"{old}→{new} {why}", now_s=now.strftime("%Y-%m-%d %H:%M"))
        except Exception:
            pass
    return out


def probe(fetcher=fetch, rows=None, rss_text=None) -> dict:
    """첫 1편만 1요청(모바일). 판정 근거 4개만 돌려준다. HTML 은 output/blog_auto/logs 에 저장."""
    ps = collect(1, rows, rss_text)
    if not ps:
        return {"error": "점검할 글 없음"}
    p = ps[0]
    q, log_no = _query(p), log_no_of(p.get("url", ""))
    st, page = fetcher(SEARCH_URL.format(q=q))
    config.LOGS.mkdir(parents=True, exist_ok=True)
    f = config.LOGS / f"index_probe_{datetime.now():%Y%m%d_%H%M%S}.html"
    f.write_text(page, encoding="utf-8")
    v, reason, ev = judge(page, st, log_no, p.get("title", ""))
    low = page.lower()
    return {"title": p.get("title"), "status": st, "verdict": v, "reason": reason, "file": str(f),
            "logNo등장": bool(log_no and (f"/ohjooyoul/{log_no}" in page or f"logNo={log_no}" in page)),
            "결과없음문구": any(w in page for w in NO_RESULT_WORDS),
            "차단문구": [w for w in BLOCK_WORDS if w.lower() in low and (w not in WEAK_BLOCK or len(page) < WEAK_MAX_LEN)], "html_len": len(page)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="블로그 노출 점검(LLM 0원)")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--gap", type=float)
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.probe:
            r = probe()
            print(f"logNo등장={r.get('logNo등장')} 결과없음문구={r.get('결과없음문구')} 차단문구={r.get('차단문구')} html_len={r.get('html_len')}")
            print(f"판정={r.get('verdict')}/{r.get('reason')} status={r.get('status')} 저장={r.get('file')}")
            return 0
        out = refresh(dry=a.dry, limit=a.limit, gap=a.gap)
        print(out["summary"][0], "| mode =", out["mode"])
    except Exception as e:                              # 점검 실패가 아무것도 막지 않는다
        print("index_check 실패:", type(e).__name__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
