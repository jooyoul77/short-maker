"""블로그 쿠팡 상품 가격 불일치·품절·삭제 감지기 + 패치안 생성 (드라이런 전용, 라이브 블로그 수정 없음).

입력: 발행 아티팩트 폴더(draft.md + meta.json). meta 의 `products`[{name,url,alternatives:[{name,url}]}] 와
본문 속 쿠팡 URL 을 모두 점검 대상으로 본다. 수집은 순수 urllib(`Http`, 1.5초 간격, 예외 대신 warnings).
- 품절/삭제: 제목·본문 상단·링크 줄에 `[품절 · 판매종료]` 삽입 + 정상 판매 중인 동급 대체 후보 제안.
- 가격 불일치(±5% 또는 1,000원 이상): 링크·상품명 줄의 가격을 현재가(+확인 시각)로 갱신하는 diff.
반영(`--apply`)은 1탭 컨펌 후 별도 경로 — 이 모듈은 파일만 쓴다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from sm.engines.littly_audit import PRICE_RE, prices_in

BADGE = "[품절 · 판매종료]"
PCT, ABS = 0.05, 1000
URL_RE = re.compile(r"https?://[^\s)\]>\"']*coupang\.com[^\s)\]>\"']*")
SOLD_HINTS = ("일시품절", "품절", "sold out", "currently unavailable", "판매가 종료", "판매 종료")
GONE_HINTS = ("존재하지 않는 상품", "삭제된 상품", "판매 중지", "페이지를 찾을 수 없")
PRICE_PATS = (
    re.compile(r'property="product:price:amount"\s+content="([\d.,]+)"'),
    re.compile(r'content="([\d.,]+)"\s+property="product:price:amount"'),
    re.compile(r'"(?:salePrice|lowPrice|price)"\s*:\s*"?([\d.,]+)"?'),
    re.compile(r'class="total-price"[^>]*>\s*<strong>\s*([\d,]+)'),
)


def parse_product(status: int, html: str | None) -> dict:
    """상품 페이지 → {state: ok|soldout|deleted|unknown, price}. 404/410 은 deleted."""
    if status in (404, 410):
        return {"state": "deleted", "price": None, "status": status}
    if not html:
        return {"state": "unknown", "price": None, "status": status}
    low = html.lower()
    price = None
    for pat in PRICE_PATS:
        m = pat.search(html)
        if m:
            try:
                price = int(float(m.group(1).replace(",", "")))
            except ValueError:
                continue
            break
    if any(h in low for h in GONE_HINTS):
        return {"state": "deleted", "price": price, "status": status}
    if any(h in low for h in SOLD_HINTS) and ("outofstock" in low or "품절" in low or "sold out" in low):
        # 'OutOfStock'(schema.org) 이나 화면 품절 문구가 있을 때만. InStock 단독이면 정상.
        if "instock" not in low or "outofstock" in low or "일시품절" in low:
            return {"state": "soldout", "price": price, "status": status}
    if price is None:
        return {"state": "unknown", "price": None, "status": status}
    return {"state": "ok", "price": price, "status": status}


def probe(url: str, http=None) -> dict:
    """URL 1개 점검. 네트워크 예외는 던지지 않고 warnings(Http.warnings)에 남긴다."""
    if http is None:
        from sm.collectors.web_fetch import Http, default_opener
        seen: dict = {}

        def op(u, t):
            s, body = default_opener(u, t)
            seen["status"] = s
            return s, body
        http = Http(opener=op)
        http._seen = seen  # type: ignore[attr-defined]
    seen = getattr(http, "_seen", {})
    seen.pop("status", None)
    html = http.get(url)
    return parse_product(seen.get("status", 200 if html else 0), html)


def mismatch(listed: int, current: int) -> bool:
    d = abs(listed - current)
    return d >= ABS or (listed > 0 and d / listed > PCT)


def _stamp(now: datetime) -> str:
    return now.strftime("%Y-%m-%d %H:%M")


def _fmt(n: int) -> str:
    return f"{n:,}원"


def _lines_for(lines: list[str], url: str, name: str) -> list[int]:
    return [i for i, ln in enumerate(lines) if url in ln or (name and name in ln)]


def audit_post(post: dict, http=None, now: datetime | None = None) -> dict:
    """post: {id, title, body, products:[{name,url,alternatives}]}. → {findings, patches}."""
    now = now or datetime.now()
    body, title = str(post.get("body") or ""), str(post.get("title") or "")
    prods = list(post.get("products") or [])
    known = {p.get("url") for p in prods}
    prods += [{"name": "", "url": u} for u in dict.fromkeys(URL_RE.findall(body)) if u not in known]
    lines = body.split("\n")
    findings, patches = [], []
    for p in prods:
        url, name = p.get("url") or "", p.get("name") or ""
        cur = probe(url, http)
        idx = _lines_for(lines, url, name)
        f = {"post": post.get("id"), "url": url, "name": name, "state": cur["state"], "current_price": cur["price"], "problems": []}
        if cur["state"] in ("soldout", "deleted"):
            f["problems"].append(cur["state"])
            alts = suggest_alternatives(p.get("alternatives") or [], cur.get("price"), http)
            f["alternatives"] = alts
            if not title.startswith(BADGE):
                patches.append({"post": post.get("id"), "field": "title", "old": title, "new": f"{BADGE} {title}"})
            if not lines[0:1] or BADGE not in "\n".join(lines[:3]):
                note = f"> {BADGE} {name or '해당 상품'}은(는) 현재 구매할 수 없습니다. (확인 {_stamp(now)})"
                if alts:
                    note += " 대체 후보: " + ", ".join(f"{a['name']} {_fmt(a['price'])} {a['url']}" for a in alts)
                patches.append({"post": post.get("id"), "field": "top", "line": 0, "old": "", "new": note})
            for i in idx:
                if BADGE not in lines[i]:
                    patches.append({"post": post.get("id"), "field": "link", "line": i, "old": lines[i], "new": f"{BADGE} {lines[i]}"})
        elif cur["state"] == "ok":
            for i in idx:
                listed = prices_in(lines[i])
                bad = [x for x in listed if x != cur["price"] and mismatch(x, cur["price"])]
                if not bad:
                    continue
                if "price_mismatch" not in f["problems"]:
                    f["problems"].append("price_mismatch")
                new = lines[i]
                for x in bad:
                    new = re.sub(rf"{x:,}\s*원|{x}\s*원", f"{_fmt(cur['price'])}(확인 {_stamp(now)})", new, count=1)
                f.setdefault("listed_prices", []).extend(bad)
                patches.append({"post": post.get("id"), "field": "price", "line": i, "old": lines[i], "new": new})
        else:
            f["problems"].append("unknown")
        if f["problems"]:
            findings.append(f)
    return {"checked": len(prods), "findings": findings, "patches": patches}


def suggest_alternatives(cands: list, ref_price: int | None, http=None, limit: int = 2) -> list:
    out = []
    for c in cands:
        r = probe(c.get("url", ""), http)
        if r["state"] == "ok" and r["price"]:
            out.append({"name": c.get("name", ""), "url": c["url"], "price": r["price"]})
    if ref_price:
        out.sort(key=lambda a: abs(a["price"] - ref_price))
    else:
        out.sort(key=lambda a: a["price"])
    return out[:limit]


def load_posts(root: Path) -> list[dict]:
    """아티팩트 루트 하위 폴더 중 draft.md 가 있고 쿠팡 URL/ products 가 있는 글만."""
    posts = []
    for d in sorted(Path(root).iterdir()) if Path(root).is_dir() else []:
        dm = d / "draft.md"
        if not dm.is_file():
            continue
        body = dm.read_text(encoding="utf-8")
        meta = {}
        if (d / "meta.json").is_file():
            try:
                meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
            except ValueError:
                meta = {}
        if not meta.get("products") and not URL_RE.search(body):
            continue
        posts.append({"id": d.name, "title": meta.get("title", ""), "body": body, "products": meta.get("products") or []})
    return posts


def audit(posts: list[dict], http=None, now: datetime | None = None) -> dict:
    res = {"checked": 0, "posts": len(posts), "findings": [], "patches": []}
    for p in posts:
        r = audit_post(p, http, now)
        res["checked"] += r["checked"]
        res["findings"] += r["findings"]
        res["patches"] += r["patches"]
    return res


def render_diff(res: dict) -> str:
    out = [f"# 블로그 감사: 글 {res['posts']}개 · 상품 {res['checked']}개 · 문제 {len(res['findings'])}건 · 패치 {len(res['patches'])}개", ""]
    for f in res["findings"]:
        out.append(f"[{f['post']}] {','.join(f['problems'])} | 현재가 {f['current_price']} | {f['url']}")
        for a in f.get("alternatives", []):
            out.append(f"   대체 후보: {a['name']} {a['price']} {a['url']}")
    out.append("")
    for p in res["patches"]:
        out += [f"--- {p['post']} :: {p['field']}" + (f" L{p['line']}" if "line" in p else ""), f"- {p['old']}", f"+ {p['new']}"]
    return "\n".join(out) + "\n"


def save(res: dict, out_dir: Path, stamp: str | None = None) -> dict:
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    d, p = out_dir / f"blog_audit_{stamp}.diff.txt", out_dir / f"blog_audit_{stamp}.patches.json"
    d.write_text(render_diff(res), encoding="utf-8")
    p.write_text(json.dumps({"confirm": "1탭 컨펌 전 라이브 반영 금지", "findings": res["findings"], "patches": res["patches"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"diff": str(d), "patches": str(p)}
