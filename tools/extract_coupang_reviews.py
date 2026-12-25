"""로컬 저장 쿠팡 상품 HTML 에서 실구매 리뷰를 JSON 으로 추출한다 (0토큰, 네트워크 없음).

사용: python tools/extract_coupang_reviews.py 파일.html [--top 10] [--out out.json]
정렬: 도움이 돼요 수 → 별점 → 본문 길이. 외부 요청·차단 우회 없음.
"""
from __future__ import annotations

import argparse
import html as _html
import json
import re
import sys
from pathlib import Path

ART = re.compile(r"<article\b.*?</article>", re.S)
BODY = re.compile(r'<span[^>]*translate="no"[^>]*>(.*?)</span>', re.S)
FULL_STAR = re.compile(r"<i\b[^>]*bg-full-star")
DATE = re.compile(r"\b(\d{4}\.\d{2}\.\d{2})\b")
HELP = re.compile(r"(\d+)\s*명에게 도움")
SELLER_TITLE = re.compile(r"판매자:[^<]*</div>\s*</div></div><div[^>]*>(.*?)</div>", re.S)

# 체감 키워드(장점) / 아쉬움 키워드. 대본 재료 힌트용, 단순 포함 검사.
PRO_KW = ["따뜻", "편하", "편리", "가볍", "조용", "빠르", "튼튼", "만족", "추천", "극락",
          "훈훈", "오래", "간편", "깔끔", "부드럽", "시원", "좋아"]
CON_KW = ["소음", "윙", "시끄", "작", "무겁", "냄새", "아쉽", "불편", "약해", "고장", "비싸", "가격이"]


def _text(raw: str) -> str:
    raw = re.sub(r"<br\s*/?>", "\n", raw)
    raw = re.sub(r"<[^>]+>", "", raw)
    raw = _html.unescape(raw).replace("\xa0", " ")
    return re.sub(r"\n{2,}", "\n", re.sub(r"[ \t]+", " ", raw)).strip()


def _key_sentences(body: str, n: int = 2) -> list[str]:
    parts = [p.strip() for p in re.split(r"[\n.!?]+", body) if len(p.strip()) >= 8]
    scored = sorted(parts, key=lambda p: -(sum(k in p for k in PRO_KW + CON_KW)))
    return scored[:n]


def extract(html_text: str) -> list[dict]:
    start = html_text.find('id="sdpReview"')
    scope = html_text[start:] if start >= 0 else html_text
    out = []
    for art in ART.findall(scope):
        m = BODY.search(art)
        if not m:
            continue
        body = _text(m.group(1))
        if not body:
            continue
        h = HELP.search(art)
        d = DATE.search(art)
        out.append({
            "rating": len(FULL_STAR.findall(art)) or None,
            "date": d.group(1) if d else None,
            "helpful": int(h.group(1)) if h else 0,
            "text": body,
            "key_sentences": _key_sentences(body),
            "pro_keywords": [k for k in PRO_KW if k in body],
            "con_keywords": [k for k in CON_KW if k in body],
            "photo_count": len(re.findall(r"<img[^>]+_files/[0-9a-f-]{20,}", art)),
        })
    return out


def top_reviews(items: list[dict], n: int) -> list[dict]:
    return sorted(items, key=lambda r: (-r["helpful"], -(r["rating"] or 0), -len(r["text"])))[:n]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    p = Path(a.html)
    items = extract(p.read_text(encoding="utf-8", errors="replace"))
    res = {"source": p.name, "total_found": len(items), "reviews": top_reviews(items, a.top)}
    if not items:
        res["note"] = "리뷰 본문 없음(동적 로딩 미저장 추정) — gui_agent_v1 이 리뷰 탭 클릭 후 저장 필요"
    s = json.dumps(res, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(s, encoding="utf-8")
    else:
        sys.stdout.buffer.write((s + "\n").encode("utf-8"))
    return 0 if items else 3


if __name__ == "__main__":
    raise SystemExit(main())
