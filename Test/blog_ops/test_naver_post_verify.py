import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from naver_post_verify import find_post_in_rss, resolve_url, verify_post_result

NOW = datetime(2026, 12, 27, 12, 0, 0, tzinfo=timezone.utc)


def _rss(*items):
    body = "".join(
        f"<item><title>{t}</title><link>https://blog.naver.com/u/{n}</link><pubDate>{d}</pubDate></item>"
        for t, n, d in items)
    return f"<rss><channel>{body}</channel></rss>"


def test_url_null_blocked():
    for u in (None, "", "  "):
        r = verify_post_result({"url": u, "title": "t", "rc": 0})
        assert r == {"ok": False, "reason": "missing_url"}


def test_valid_url_passes():
    r = verify_post_result({"url": "https://blog.naver.com/u/223999999999", "title": "t", "rc": 0})
    assert r["ok"] and r["url"].endswith("223999999999")


def test_rss_match_and_age():
    x = _rss(("제목A", "223000000001", "Sun, 27 Dec 2026 11:58:00 +0000"),
             ("제목A", "223000000000", "Sun, 27 Dec 2026 10:00:00 +0000"),
             ("다른글", "223000000002", "Sun, 27 Dec 2026 11:59:00 +0000"))
    r = resolve_url(x, "제목A", 600, NOW)
    assert r["ok"] and r["logNo"] == "223000000001"
    assert len(find_post_in_rss(x, "제목A", 99999, NOW)) == 2


def test_duplicate_and_not_found():
    x = _rss(("T", "223000000001", "Sun, 27 Dec 2026 11:58:00 +0000"),
             ("T", "223000000002", "Sun, 27 Dec 2026 11:59:00 +0000"))
    d = resolve_url(x, "T", 600, NOW)
    assert not d["ok"] and d["reason"] == "duplicate" and d["count"] == 2
    assert resolve_url(x, "없음", 600, NOW)["reason"] == "not_found"
