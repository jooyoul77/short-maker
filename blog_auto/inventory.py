"""수익형 인벤토리: 테마 4종×3개 상품. 데일리는 소비만, --refresh 는 주 1회 수동(파트너스 브라우저 세션)."""
from __future__ import annotations

import re
import sys
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from . import config

PATH = config.STATE_DIR / "inventory.json"
THEMES = ["청소", "주방", "스마트홈", "생활장비"]
STALE_DAYS = 8
FIELDS = ["name", "productId", "price", "rating", "reviews", "image", "shortlink", "checked_at", "theme"]


def empty() -> dict:
    return {"schema": "blog_auto_inventory_v1", "updated_at": "", "themes": {t: [] for t in THEMES}}


def load(path=None) -> dict:
    d = config.read_json(path or PATH, None)
    return d if isinstance(d, dict) and isinstance(d.get("themes"), dict) else empty()


def is_stale(inv: dict, now: datetime) -> bool:
    try:
        return now - datetime.fromisoformat(inv.get("updated_at")) > timedelta(days=STALE_DAYS)
    except (TypeError, ValueError):
        return True


def pick(inv: dict, theme: str, now: datetime, n: int = 3) -> tuple[list[dict], str | None]:
    """-> (상품들, 경고코드). 비었거나 낡았으면 ([], 'inventory_stale') → 링크 없는 특가 비교 글로 강등."""
    items = [i for i in inv.get("themes", {}).get(theme, []) if i.get("shortlink", "").startswith("https://link.coupang.com/")]
    if is_stale(inv, now) or len(items) < 3:
        return [], "inventory_stale"
    return items[:max(3, min(4, n))], None


def main(argv=None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if "--init" in a and not PATH.exists():
        config.write_json(PATH, empty())
    inv = load()
    print({t: len(v) for t, v in inv["themes"].items()}, "updated_at=", inv.get("updated_at") or "-")
    if "--refresh" in a:
        print("--refresh 는 P2: 파트너스 브라우저 세션이 필요합니다(주 1회 수동). 아직 구현 전이라 파일을 직접 채우세요.")
        return 2
    return 0


AFFILIATE_HOSTS = ("link.coupang.com", "coupa.ng")     # checks.link_original 의 affiliate_hosts 와 같다
SUBID_BY_SLOT = {"naver_1030": "nb1030", "naver_1500": "nb1500", "naver_1930": "nb1930",
                 "magazine_sat": "nbmg", "blogger_0800": "nbbl"}
URL_IN_TEXT = re.compile(r"https?://[^\s)\]}>\"'<]+")   # #389: `{{link:URL}}` 의 닫는 중괄호를 URL 에 먹지 않는다


def subid_for(slot: str) -> str:
    if slot in SUBID_BY_SLOT:
        return SUBID_BY_SLOT[slot]
    tail = re.sub(r"[^0-9A-Za-z]", "", str(slot or ""))[:8]
    return f"nb{tail}" if tail else "nb"


def with_subid(url: str, sub_id: str) -> str:
    """제휴 링크에 subId 가 없으면 붙인다. 이미 있거나 제휴 호스트가 아니면 원본 그대로."""
    u = str(url or "").strip()
    if not u or not sub_id:
        return u
    try:
        p = urlsplit(u)
    except ValueError:
        return u
    if (p.hostname or "").lower() not in AFFILIATE_HOSTS:
        return u
    if re.search(r"[?&]subId=", u):              # checks 가 허용하는 이름 그대로 본다
        return u
    base, sep, frag = u.partition("#")           # 프래그먼트 앞에 붙인다
    return f"{base}{'&' if '?' in base else '?'}subId={sub_id}" + (f"#{frag}" if sep else "")


def apply_subid(items: list[dict], slot: str) -> list[dict]:
    """상품 목록의 shortlink·url 에 슬롯 subId 를 붙인 새 목록(입력은 안 바꾼다)."""
    sub = subid_for(slot)
    out = []
    for it in items or []:
        n = dict(it)
        for k in ("shortlink", "url"):
            if n.get(k):
                n[k] = with_subid(n[k], sub)
        out.append(n)
    return out


def stamp_subids_in_draft(draft: dict, slot: str) -> int:
    """초안 본문·표의 제휴 링크 중 subId 없는 것에 붙인다(제자리 수정). 붙인 개수 반환. 두 번 불러도 0."""
    if not isinstance(draft, dict):
        return 0
    sub = subid_for(slot)
    n = 0

    def fix(text):
        nonlocal n

        def one(m):
            nonlocal n
            new = with_subid(m.group(0), sub)
            if new != m.group(0):
                n += 1
            return new
        return URL_IN_TEXT.sub(one, str(text or ""))

    if draft.get("body_markdown"):
        draft["body_markdown"] = fix(draft["body_markdown"])
    rows = draft.get("table_rows")
    if isinstance(rows, list):
        draft["table_rows"] = [[fix(c) for c in r] if isinstance(r, list) else r for r in rows]
    return n


if __name__ == "__main__":
    sys.exit(main())
