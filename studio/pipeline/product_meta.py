"""리틀리 [번호]·제품별 설명란/고정댓글 메타 자동 생성 (작업 지시서 #193).

표준 라이브러리만 쓴다 (youtube_uploader 가 가볍게 import — youtube_uploader 를 import 하지 않는다).

  python -m studio.pipeline.product_meta 주문서.json [--out DIR]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

SCHEMA = "product_meta_v1"
LITTLY_URL = "litt.ly/livingpick26"
DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
PRICE_NOTICE = "※ 가격과 할인율은 판매 시점에 따라 달라질 수 있습니다."
TITLE_MAX, DESC_MAX, COMMENT_MAX = 100, 5000, 10000
MAX_BENEFITS = 3
_DIRECT_LINK = re.compile(r"(?:https?://)?(?:[\w-]+\.)*coupang\.com\S*", re.I)


def _one_line(v) -> str:
    return " ".join(str(v if v is not None else "").split())


def _clean(text: str) -> str:
    """쿠팡 직링크와 유튜브가 거부하는 '<' '>' 를 뺀다."""
    return _DIRECT_LINK.sub("", str(text or "")).replace("<", "").replace(">", "").strip()


def _price_int(v) -> int | None:
    if isinstance(v, bool) or v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v) if v > 0 else None
    m = re.fullmatch(r"\s*₩?\s*(\d[\d,]*)\s*원?\s*", str(v))
    n = int(m.group(1).replace(",", "")) if m else 0
    return n or None


def format_price(v) -> str | None:
    n = _price_int(v)
    return f"{n:,}원" if n else None


def littly_number(order: dict) -> str:
    for key in ("littly_no", "product_number"):
        n = str(order.get(key) or "").strip().strip("[]").removesuffix("번").strip()
        if n:
            return n
    return ""


def _title(order: dict) -> str:
    cands = order.get("title_candidates")
    first = cands[0] if isinstance(cands, list) and cands else ""
    return _one_line(order.get("title") or first)


def product_name(order: dict) -> str:
    """product_name, 없으면 title 에서 #해시태그·이모지를 뺀 것."""
    name = _one_line(order.get("product_name"))
    if name:
        return name
    text = re.sub(r"#\S+", " ", _title(order))
    text = "".join(c for c in text if unicodedata.category(c) not in ("So", "Sk", "Cf", "Mn"))
    return _one_line(text)


def apply_order_defaults(order: dict) -> dict:
    out = dict(order)
    no = littly_number(order)
    if no:
        for key in ("littly_no", "product_number"):
            if not str(out.get(key) or "").strip():
                out[key] = no
    price = _price_int(order.get("price"))
    if price:
        out["price"] = price
    name = product_name(order)
    if name:
        out["product_name"] = name
    return out


def note_block(no, product: str | None = None, price=None, benefits=()) -> str:
    """설명란·고정댓글 공통 링크 안내 한 줄 (대가성 문구는 별도). benefits 는 안내 줄에 넣지 않는다."""
    no = str(no or "").strip()
    if not no:
        return ""
    info = " ".join(x for x in (f"'{_one_line(product)}'" if _one_line(product) else "",
                                format_price(price) or "") if x)
    if not info:
        return f"👉 구매 링크는 채널 프로필({LITTLY_URL}) → [{no}번]에서 바로 보실 수 있어요!"
    return f"👉 채널 프로필({LITTLY_URL}) → [{no}번] {info}에서 바로 보실 수 있어요!"


def _list(v) -> list[str]:
    if isinstance(v, str):
        v = [v]
    return [x for x in (_clean(_one_line(i)) for i in (v or [])) if x]


def _hashtags(v) -> list[str]:
    items = v.split() if isinstance(v, str) else [str(x).strip() for x in (v or [])]
    return [x for x in items if x.startswith("#") and len(x) > 1]


def _intro(order: dict) -> str:
    if str(order.get("description_intro") or "").strip():
        return str(order["description_intro"]).strip()
    lines = order.get("description_lines")
    if isinstance(lines, list) and lines:
        return "\n".join(_one_line(x) for x in lines[:4] if _one_line(x))
    script = order.get("script")
    if isinstance(script, list) and script:
        sents = [_one_line(x) for x in script if _one_line(x)]
    else:
        text = str(script if isinstance(script, str) and script.strip() else order.get("narration") or "")
        sents = [x.strip() for x in re.split(r"(?<=[.!?？])\s+|\n+", text) if x.strip()]
    return " ".join(sents[:2])


def build_meta(order: dict) -> dict:
    order = apply_order_defaults(order)
    no = littly_number(order)
    name = _clean(order.get("product_name") or "")
    price = format_price(order.get("price"))
    benefits = _list(order.get("benefits"))[:MAX_BENEFITS]
    caution = _clean(_one_line(order.get("caution")))
    hashtags = _hashtags(order.get("hashtags"))
    joined = " · ".join(benefits)

    head = [_clean(_intro(order)),
            f"✔ 상품명: {name}" if name else "",
            f"✔ 가격: {price}\n{PRICE_NOTICE}" if price else "",
            f"✔ 핵심: {joined}" if joined else "",
            f"※ 주의: {caution}" if caution else ""]
    tail = [note_block(no, name, price), DISCLOSURE, " ".join(hashtags)]
    description = "\n\n".join(x for x in ("\n".join(h for h in head if h), "\n".join(t for t in tail if t)) if x)

    if no:
        pinned = "\n".join(x for x in (
            f"👉 [{no}번] " + " · ".join(p for p in (name, price) if p) if name else "",
            f"· {joined}" if joined else "",
            f"👉 채널 프로필({LITTLY_URL})에서 [{no}번] 바로 보기",
            DISCLOSURE) if x)
    else:
        pinned = _clean(order.get("pinned_comment") or "")

    return {"schema": SCHEMA, "title": _clean(_title(order))[:TITLE_MAX], "description": description[:DESC_MAX],
            "pinned_comment": pinned[:COMMENT_MAX], "product_number": no, "littly_no": no,
            "coupang_link": str(order.get("coupang_link") or "").strip(), "tags": _list(order.get("tags")),
            "hashtags": hashtags, "language": str(order.get("language") or "").strip(), "fallback": not no}


def sections(meta: dict) -> str:
    """youtube_uploader.parse_meta 가 읽는 형식."""
    blocks = [("제목", meta["title"]), ("설명", meta["description"]), ("고정댓글", meta["pinned_comment"]),
              ("상품번호", meta["product_number"]), ("쿠팡링크", meta["coupang_link"]),
              ("태그", ", ".join(meta["tags"])), ("해시태그", " ".join(meta["hashtags"])),
              ("언어", meta["language"])]
    keep = ("제목", "설명", "고정댓글")
    return "\n\n".join(f"[{k}]\n{v}".rstrip() for k, v in blocks if v or k in keep) + "\n"


def write_file(order: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(sections(build_meta(order)), encoding="utf-8")
    os.replace(tmp, path)
    return path


def write_meta(order: dict, out_dir: Path, name: str) -> Path:
    return write_file(order, Path(out_dir) / f"{name}_meta.txt")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("order")
    ap.add_argument("--out", help="이 폴더에 {이름}_meta.txt 저장")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    order = json.loads(Path(a.order).read_text(encoding="utf-8-sig"))
    meta = build_meta(order)
    print(f"# fallback: {str(meta['fallback']).lower()}")
    print(sections(meta), end="")
    if a.out:
        print(f"# 저장: {write_meta(order, Path(a.out), str(order.get('output_name') or order.get('kit') or 'product'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
