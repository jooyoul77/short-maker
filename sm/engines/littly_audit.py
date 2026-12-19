"""리틀리 가격 불일치 감지기 + 신규 등록 가격 제거 게이트 (드라이런 전용, 라이브 수정 없음).

규칙(2026-12-18 확정): 블록 대표문구는 `[NN] 이모지 제품명` — 가격은 링크 메타 배지(price 필드)만 보여 준다.
- clean_title(): 등록 payload 제목에서 가격 패턴을 제거하고 공백을 정리한다.
- gate_payload(): 신규 등록 payload 의 title 을 clean 하게 만든다(번호·이모지·제품명은 보존).
- audit(): 블록 스냅샷에서 제목 내 하드코딩 가격 / 유튜브 제목 가격 ↔ 배지 가격 불일치를 찾고 패치 목록을 만든다.
"""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime
from pathlib import Path

PRICE_RE = re.compile(r"\d[\d,]*\s*원")                       # 11,520원 / 9800 원
PAREN_PRICE_RE = re.compile(r"\s*[\[(][^\])]*?\d[\d,\s]*원[^\])]*[\])]")  # (11,520원) (최저 9,800원~)
NUM_RE = re.compile(r"^\[(\d{1,3})\]")
NEXT_DATA_RE = re.compile(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
PUBLIC_URL = "https://litt.ly/livingpick26"


def prices_in(text: str) -> list[int]:
    return [int(re.sub(r"\D", "", m.group())) for m in PRICE_RE.finditer(str(text or ""))]


def clean_title(title: str) -> str:
    """제목에서 괄호 가격 → 남은 `N원` 순으로 지운다. `(2개입)` 같은 가격 없는 괄호는 건드리지 않는다."""
    t = PAREN_PRICE_RE.sub("", str(title or ""))
    t = PRICE_RE.sub("", t)
    t = re.sub(r"\s*[-–·|:,~]+\s*$", "", " ".join(t.split()))
    return t.strip()


def gate_payload(payload: dict) -> tuple[dict, list[str]]:
    """신규 등록 payload 게이트. (clean 복사본, 변경 내역) — 변경이 없으면 내역은 빈 리스트."""
    out = copy.deepcopy(payload)
    old = str(out.get("title") or "")
    new = clean_title(old)
    notes = []
    if new != old:
        out["title"] = new
        notes.append(f"제목 가격 제거: {old!r} → {new!r}")
    return out, notes


def _num(block: dict) -> int | None:
    m = NUM_RE.match(str(block.get("title") or ""))
    return int(m.group(1)) if m else None


def audit(blocks: list, yt_titles: dict | None = None) -> dict:
    """blocks: 리틀리 블록 스냅샷. yt_titles: {"28": "유튜브 제목", ...} (선택)."""
    yt_titles = {str(int(k)): v for k, v in (yt_titles or {}).items()}
    findings, patches = [], []
    for b in blocks:
        n = _num(b)
        if n is None:
            continue
        title, badge = str(b.get("title") or ""), b.get("price")
        problems = []
        tp = prices_in(title)
        if tp:
            problems.append("title_price")
            if isinstance(badge, int) and badge not in tp:
                problems.append("title_vs_badge_mismatch")
        yp = prices_in(yt_titles.get(str(n), ""))
        if yp and isinstance(badge, int) and badge not in yp:
            problems.append("youtube_vs_badge_mismatch")
        if not problems:
            continue
        new = clean_title(title)
        findings.append({"number": n, "key": b.get("key"), "title": title, "badge_price": badge,
                         "title_prices": tp, "youtube_prices": yp, "problems": problems})
        if new != title:
            patches.append({"number": n, "key": b.get("key"), "field": "title", "old": title, "new": new})
    return {"checked": sum(1 for b in blocks if _num(b) is not None), "findings": findings, "patches": patches}


def render_diff(result: dict) -> str:
    lines = [f"# 리틀리 가격 감사: 점검 {result['checked']}개 · 불일치 {len(result['findings'])}개 · 패치 {len(result['patches'])}개", ""]
    for f in result["findings"]:
        lines.append(f"[{f['number']:02d}] {', '.join(f['problems'])} | 배지 {f['badge_price']} | 제목가 {f['title_prices']} | 유튜브가 {f['youtube_prices']}")
    lines.append("")
    for p in result["patches"]:
        lines += [f"--- [{p['number']:02d}] {p['key']}", f"- {p['old']}", f"+ {p['new']}"]
    return "\n".join(lines) + "\n"


def blocks_from_page_html(html: str) -> list:
    """공개 페이지 HTML 의 __NEXT_DATA__ 에서 blocks 배열을 찾는다. 없으면 빈 리스트."""
    m = NEXT_DATA_RE.search(html or "")
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return []

    def walk(o):
        if isinstance(o, dict):
            if isinstance(o.get("blocks"), list):
                return o["blocks"]
            for v in o.values():
                r = walk(v)
                if r:
                    return r
        elif isinstance(o, list):
            for v in o:
                r = walk(v)
                if r:
                    return r
        return None
    return walk(data) or []


def load_blocks(src: str | None, http=None) -> list:
    """src: 스냅샷 JSON 경로(page 객체 또는 {data:{blocks}}) 또는 None=공개 페이지 조회."""
    if src:
        d = json.loads(Path(src).read_text(encoding="utf-8"))
        if isinstance(d, list):
            return d
        for c in (d, d.get("data") if isinstance(d, dict) else None, d.get("page") if isinstance(d, dict) else None):
            if isinstance(c, dict) and isinstance(c.get("blocks"), list):
                return c["blocks"]
        raise ValueError("스냅샷에서 blocks 를 찾지 못했습니다.")
    if http is None:
        from sm.collectors.web_fetch import Http
        http = Http()
    html = http.get(PUBLIC_URL)
    blocks = blocks_from_page_html(html or "")
    if not blocks:
        raise RuntimeError("공개 페이지에서 블록을 읽지 못했습니다(--src 스냅샷 사용): " + "; ".join(http.warnings))
    return blocks


def save(result: dict, out_dir: Path, stamp: str | None = None) -> dict:
    stamp = stamp or datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    d, p = out_dir / f"littly_audit_{stamp}.diff.txt", out_dir / f"littly_audit_{stamp}.patches.json"
    d.write_text(render_diff(result), encoding="utf-8")
    p.write_text(json.dumps({"confirm": "1탭 컨펌 전 라이브 반영 금지", "patches": result["patches"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"diff": str(d), "patches": str(p)}
