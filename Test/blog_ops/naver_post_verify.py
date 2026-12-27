"""네이버 포스터 결과 검증: url:null 오탐 차단 + RSS 로 logNo URL 확정."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

_LOGNO_RE = re.compile(r"(?:logNo=|/)(\d{6,})(?:\D|$)")


def verify_post_result(result: dict) -> dict:
    """result: {url, title, rc}. url 이 None/빈 값이면 rc=0 이어도 실패."""
    url = result.get("url")
    if not isinstance(url, str) or not url.strip():
        return {"ok": False, "reason": "missing_url"}
    if not _LOGNO_RE.search(url.strip()):
        return {"ok": False, "reason": "no_logno"}
    if result.get("rc", 0) != 0:
        return {"ok": False, "reason": "nonzero_rc"}
    return {"ok": True, "reason": "ok", "url": url.strip()}


def find_post_in_rss(xml_text: str, title: str, max_age_sec: int = 600,
                     now: datetime | None = None) -> list[dict]:
    """RSS 에서 제목이 같고 max_age_sec 이내인 글 목록(최신순) 반환: {url, logNo, title, age_sec}."""
    now = now or datetime.now(timezone.utc)
    want = title.strip()
    found = []
    for item in ET.fromstring(xml_text).iter("item"):
        t = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        m = _LOGNO_RE.search(link)
        if t != want or not m:
            continue
        try:
            pub = parsedate_to_datetime(item.findtext("pubDate") or "")
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        age = (now - pub).total_seconds()
        if 0 <= age <= max_age_sec:
            found.append({"url": link, "logNo": m.group(1), "title": t, "age_sec": age})
    return sorted(found, key=lambda d: d["age_sec"])


def resolve_url(xml_text: str, title: str, max_age_sec: int = 600,
                now: datetime | None = None) -> dict:
    """0건=not_found, 2건 이상=duplicate(중복 발행 의심), 1건=ok."""
    hits = find_post_in_rss(xml_text, title, max_age_sec, now)
    if not hits:
        return {"ok": False, "reason": "not_found"}
    if len(hits) > 1:
        return {"ok": False, "reason": "duplicate", "count": len(hits), "urls": [h["url"] for h in hits]}
    return {"ok": True, "reason": "ok", "url": hits[0]["url"], "logNo": hits[0]["logNo"]}
