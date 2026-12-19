"""구매 직전 키워드 필터 + 자기잠식 차단(감사 §4). 네트워크·발행 없음.

- 구매 직전: 추천/비교/후기/가격/단점/vs/N만원대 → priority
- 정보단독: 방법·원리·뜻 등만 있고 구매 신호가 없으면 → 제외(blocked)
- 의도어가 둘 다 없으면 허용하되 warn(제품명만 — 제목에 구매 신호를 붙이도록 권고)
- 기발행 1글=1키워드: 같은 종류의 다른 아티팩트(QA 이상)·published_keywords.json 에 같은 키워드면 차단
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

BUY = re.compile(r"(추천|비교|후기|리뷰|가격|단점|vs|VS|\d+\s*만\s*원대|\d+\s*천\s*원대|가성비|순위|top\s*\d+)", re.I)
INFO = re.compile(r"(방법|원리|뜻|의미|이란|란\?|하는\s*법|사용법|종류|정의|이유)")
LIVE_STATES = ("QA_PASSED", "APPROVED", "PROD_READY", "PUBLISHED")


def norm(kw: str) -> str:
    return re.sub(r"\s+", "", str(kw or "")).lower()


def classify(kw: str) -> dict:
    kw = str(kw or "").strip()
    if not kw:
        return {"status": "blocked", "reason": "키워드 없음"}
    buy, info = bool(BUY.search(kw)), bool(INFO.search(kw))
    if info and not buy:
        return {"status": "blocked", "reason": f"정보단독 키워드 제외(구매 신호 없음): {kw}"}
    if buy:
        return {"status": "priority", "reason": "구매 직전 키워드"}
    return {"status": "warn", "reason": "구매 신호어(추천/비교/후기/가격/단점/vs/N만원대) 없음 — 제목에 붙이세요"}


def published_keywords(kind: str, exclude_id: str | None = None, art_root: Path | None = None, extra_file: Path | None = None) -> set[str]:
    from sm.artifacts.store import root
    out: set[str] = set()
    base = Path(art_root or root())
    if base.is_dir():
        for f in base.glob("*/artifact.json"):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if d.get("id") == exclude_id or d.get("kind") != kind or d.get("state") not in LIVE_STATES:
                continue
            k = (d.get("meta") or {}).get("keyword")
            if k:
                out.add(norm(k))
    ef = extra_file or Path(os.environ.get("SM_PUBLISHED_KEYWORDS", Path(__file__).resolve().parents[2] / "state" / "published_keywords.json"))
    if ef.is_file():
        try:
            data = json.loads(ef.read_text(encoding="utf-8"))
            out |= {norm(x) for x in (data.get("keywords") if isinstance(data, dict) else data) or []}
        except (OSError, ValueError):
            pass
    return out


def check(kw: str, kind: str, exclude_id: str | None = None, **kw_args) -> dict:
    """{status: priority|warn|blocked, reason, duplicate}. blocked 면 호출측이 ValueError 로 막는다."""
    r = classify(kw)
    r["duplicate"] = norm(kw) in published_keywords(kind, exclude_id, **kw_args) if kw else False
    if r["duplicate"] and r["status"] != "blocked":
        r.update(status="blocked", reason=f"자기잠식: 이미 같은 키워드 글/시안이 있음(1글=1키워드): {kw}")
    return r


def enforce(kw: str, kind: str, exclude_id: str | None = None) -> dict:
    r = check(kw, kind, exclude_id)
    if r["status"] == "blocked":
        raise ValueError(f"키워드 차단: {r['reason']}")
    return r
