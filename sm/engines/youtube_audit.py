"""기발행 쇼츠 품절·가격변동 대응 패치안 생성기 (드라이런 전용 — 영상 삭제·라이브 수정 없음).

입력 스냅샷 JSON: [{id, number, title, description, pinned_comment, url(쿠팡), listed_price,
                    alternatives:[{name,url,number}], littly_number}]
- 품절/삭제: 영상은 유지. 제목 `[품절]` 접두 + 고정댓글 안내문 + 리틀리 `[NN번]` 대체 상품 링크 패치안.
- 가격 변동(±5% 또는 1,000원): 제목·설명란·고정댓글의 `(확인일 기준 ○○원)` 갱신 패치안.
산출물은 D:\\shared_assets\\artifacts 에 1탭 컨펌용 diff·patches.json 으로만 쓴다.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from sm.engines.blog_audit import mismatch, probe, suggest_alternatives

BADGE = "[품절]"
CONFIRM_RE = re.compile(r"\(확인일 기준\s*[\d,]+\s*원\)")
FIELDS = ("title", "description", "pinned_comment")


def _fmt(n: int) -> str:
    return f"{n:,}원"


def _date(now: datetime) -> str:
    return now.strftime("%Y-%m-%d")


def _confirm(price: int, now: datetime) -> str:
    return f"(확인일 기준 {_fmt(price)})"


def _price_patch(vid: dict, price: int, now: datetime) -> list[dict]:
    out = []
    new_tag = _confirm(price, now)
    for f in FIELDS:
        old = str(vid.get(f) or "")
        if not CONFIRM_RE.search(old):
            continue
        new = CONFIRM_RE.sub(new_tag, old)
        if new != old:
            out.append({"video": vid.get("id"), "field": f, "old": old, "new": new})
    return out


def _soldout_patches(vid: dict, alts: list[dict], now: datetime) -> list[dict]:
    vp, title = vid.get("id"), str(vid.get("title") or "")
    out = []
    if not title.startswith(BADGE):
        out.append({"video": vp, "field": "title", "old": title, "new": f"{BADGE} {title}"})
    pinned = str(vid.get("pinned_comment") or "")
    note = f"{BADGE} 이 상품은 {_date(now)} 기준 판매가 끝났어요."
    if alts:
        note += " 대체 상품은 설명란 리틀리에서 확인하세요."
    if BADGE not in pinned:
        out.append({"video": vp, "field": "pinned_comment", "old": pinned, "new": f"{note}\n{pinned}".strip()})
    if alts:
        n = vid.get("littly_number") or vid.get("number")
        a = alts[0]
        label = f"[{int(n):02d}번]" if n else "[번호 확인]"
        out.append({"video": vp, "field": "littly_link", "old": vid.get("url", ""),
                    "new": a["url"], "label": f"{label} {a.get('name', '')}".strip(), "price": a["price"]})
    return out


def audit_video(vid: dict, http=None, now: datetime | None = None) -> dict:
    now = now or datetime.now()
    cur = probe(vid.get("url") or "", http)
    f = {"video": vid.get("id"), "url": vid.get("url"), "state": cur["state"], "current_price": cur["price"], "problems": []}
    patches = []
    if cur["state"] in ("soldout", "deleted"):
        f["problems"].append(cur["state"])
        alts = suggest_alternatives(vid.get("alternatives") or [], vid.get("listed_price") or cur.get("price"), http)
        f["alternatives"] = alts
        patches = _soldout_patches(vid, alts, now)
    elif cur["state"] == "ok":
        listed = vid.get("listed_price")
        if isinstance(listed, int) and mismatch(listed, cur["price"]):
            f["problems"].append("price_change")
            f["listed_price"] = listed
            patches = _price_patch(vid, cur["price"], now)
    else:
        f["problems"].append("unknown")
    return {"finding": f if f["problems"] else None, "patches": patches}


def audit(videos: list[dict], http=None, now: datetime | None = None) -> dict:
    res = {"checked": len(videos), "findings": [], "patches": []}
    for v in videos:
        r = audit_video(v, http, now)
        if r["finding"]:
            res["findings"].append(r["finding"])
        res["patches"] += r["patches"]
    return res


def load_videos(src: str | Path) -> list[dict]:
    d = json.loads(Path(src).read_text(encoding="utf-8"))
    return d["videos"] if isinstance(d, dict) else d


def render_diff(res: dict) -> str:
    out = [f"# 유튜브 감사: 영상 {res['checked']}개 · 문제 {len(res['findings'])}건 · 패치 {len(res['patches'])}개", ""]
    for f in res["findings"]:
        out.append(f"[{f['video']}] {','.join(f['problems'])} | 현재가 {f['current_price']} | {f['url']}")
        for a in f.get("alternatives", []):
            out.append(f"   대체 후보: {a['name']} {a['price']} {a['url']}")
    out.append("")
    for p in res["patches"]:
        out += [f"--- {p['video']} :: {p['field']}", f"- {p['old']}", f"+ {p['new']}"]
    return "\n".join(out) + "\n"


def save(res: dict, out_dir: Path, stamp: str | None = None) -> dict:
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    d, p = out_dir / f"youtube_audit_{stamp}.diff.txt", out_dir / f"youtube_audit_{stamp}.patches.json"
    d.write_text(render_diff(res), encoding="utf-8")
    p.write_text(json.dumps({"confirm": "1탭 컨펌 전 라이브 반영·영상 삭제 금지", "findings": res["findings"], "patches": res["patches"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"diff": str(d), "patches": str(p)}
