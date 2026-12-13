"""수익형 인벤토리: 테마 4종×3개 상품. 데일리는 소비만, --refresh 는 주 1회 수동(파트너스 브라우저 세션)."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta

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


if __name__ == "__main__":
    sys.exit(main())
