"""네이버 블로그 조회수·INDEXED 수치 수집 → state/status.json 의 "stats" 키.
INDEXED 는 index_health.json(index_check 결과)에서 읽는다(네트워크 0).
조회수는 집 PC 로컬 로그인 세션(naver_blog_poster.find_profile)으로만 읽는다. 세션 없으면 views=None 으로 남기고 끝(재시도·로그인 시도 없음).
python -m blog_auto.stats_collect [--dry] [--no-views]"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from . import config, index_check

STATUS = config.STATE_DIR / "status.json"
HEALTH = index_check.STATE
VIEW_RE = re.compile(r"조회\s*(?:수)?\s*[:\s]?\s*([\d,]+)")


def parse_views(text: str) -> int | None:
    m = VIEW_RE.search(text or "")
    return int(m.group(1).replace(",", "")) if m else None


def local_views(urls: list[str], profile: Path | None = None, timeout_ms: int = 15000) -> dict[str, int | None]:
    """로컬 크롬 프로필로 글 페이지를 열어 조회수를 읽는다. 로그인·playwright 없으면 전부 None."""
    out: dict[str, int | None] = {u: None for u in urls}
    try:
        import naver_blog_poster as nbp
        from playwright.sync_api import sync_playwright
        prof = profile or nbp.find_profile()
        if not prof or not Path(prof).is_dir():
            return out
        with sync_playwright() as pw:
            ctx = pw.chromium.launch_persistent_context(str(prof), headless=True)
            try:
                page = ctx.new_page()
                for u in urls:
                    try:
                        page.goto(u, timeout=timeout_ms)
                        out[u] = parse_views(page.inner_text("body"))
                    except Exception:
                        out[u] = None
            finally:
                ctx.close()
    except Exception:
        pass
    return out


def build(health: dict, views: dict[str, int | None], now_s: str) -> dict:
    posts = []
    for p in health.get("posts") or []:
        posts.append({"date": p.get("date", ""), "slot": p.get("slot", ""), "title": p.get("title", ""),
                      "url": p.get("url", ""), "indexed": p.get("verdict") == "INDEXED", "verdict": p.get("verdict", "UNKNOWN"),
                      "views": views.get(p.get("url", ""))})
    return {"collected_at": now_s, "counts": health.get("counts", {}), "posts": posts}


def collect(*, dry=False, want_views=True, viewer=local_views, status_path: Path | None = None, health_path: Path | None = None) -> dict:
    hp = health_path or HEALTH
    health = json.loads(hp.read_text(encoding="utf-8")) if hp.is_file() else {}
    urls = [p["url"] for p in health.get("posts") or [] if p.get("url")]
    views = viewer(urls) if (want_views and urls) else {}
    stats = build(health, views, config.now_kst().strftime("%Y-%m-%d %H:%M"))
    if not dry:
        sp = status_path or STATUS
        st = json.loads(sp.read_text(encoding="utf-8")) if sp.is_file() else {}
        st["stats"] = stats
        tmp = sp.with_suffix(".tmp")
        config.write_json(tmp, st)
        tmp.replace(sp)
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--no-views", action="store_true")
    a = ap.parse_args(argv)
    s = collect(dry=a.dry, want_views=not a.no_views)
    n = len(s["posts"])
    print(f"stats: {n}편, indexed {sum(p['indexed'] for p in s['posts'])}, views {sum(p['views'] is not None for p in s['posts'])}편 수집")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
