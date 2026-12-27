"""네이버 포인트 3종(포인트 줍줍·펫쿠키·쇼핑라이브) PC 자체 재현 — 확장 프로그램 없이 Playwright.

사용: python tools/naver_3in1_points.py --mode point|cookie|live|all [--live]
- 기본 dry-run: 브라우저를 띄우지 않고 설정·계획만 JSON 으로 출력.
- --live: 크롬 프로필 "주열" 재사용(크롬이 같은 프로필로 켜져 있으면 먼저 닫아야 함).
- 클릭 간 3~6초 랜덤 딜레이, 결제/가입/구매 류 미션은 자동 스킵. 로그인 풀림이면 재시도 없이 needs_login.
- URL·문구는 tools/naver_3in1_selectors.json 에서만 고친다.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG_PATH = Path(__file__).with_name("naver_3in1_selectors.json")
OUT_DIR = ROOT / "output" / "daily_points"
MODES = ("point", "cookie", "live")
DELAY_RANGE = (3.0, 6.0)
PROFILE_NAME = "주열"
USER_DATA = Path.home() / "AppData/Local/Google/Chrome/User Data"


def load_config(path: Path = CFG_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def is_skip(text: str, skip_words: list[str]) -> bool:
    """결제·가입 류 미션이면 True."""
    return any(w in text for w in skip_words)


def filter_candidates(items: list[str], click_texts: list[str], done_texts: list[str],
                      skip_words: list[str], max_items: int) -> tuple[list[str], list[str]]:
    """(실행 대상, 스킵 사유 목록). 완료 표시·결제미션 제외, 순서 유지, 중복 제거."""
    picked: list[str] = []
    skipped: list[str] = []
    seen: set[str] = set()
    for raw in items:
        t = re.sub(r"\s+", " ", raw).strip()
        if not t or t in seen:
            continue
        seen.add(t)
        if any(d in t.replace(" ", "") for d in done_texts):
            skipped.append(f"done:{t}")
        elif is_skip(t, skip_words):
            skipped.append(f"payment_or_signup:{t}")
        elif any(c in t for c in click_texts):
            if len(picked) < max_items:
                picked.append(t)
            else:
                skipped.append(f"over_max:{t}")
    return picked, skipped


def random_delay(rng: random.Random | None = None, lo: float = DELAY_RANGE[0], hi: float = DELAY_RANGE[1]) -> float:
    return (rng or random).uniform(lo, hi)


def parse_amount(text: str) -> int | None:
    m = re.search(r"([\d,]+)\s*원", text or "")
    return int(m.group(1).replace(",", "")) if m else None


def make_result(mode: str, status: str, **kw) -> dict:
    r = {"mode": mode, "status": status, "clicked": 0, "skipped": [], "balance_before": None,
         "balance_after": None, "gain": None}
    r.update(kw)
    if r["balance_before"] is not None and r["balance_after"] is not None:
        r["gain"] = r["balance_after"] - r["balance_before"]
    return r


def parse_result_json(text: str) -> list[dict]:
    """저장된 결과 JSON(리스트 또는 {results:[...]})을 읽어 모드별 dict 목록으로."""
    data = json.loads(text)
    rows = data.get("results", []) if isinstance(data, dict) else data
    return [r for r in rows if isinstance(r, dict) and r.get("mode") in MODES]


def plan(modes: list[str], cfg: dict) -> list[dict]:
    out = []
    for m in modes:
        c = cfg[m]
        out.append({"mode": m, "status": "dry_run" if c.get("url") else "skip_no_config",
                    "url": c.get("url", ""), "max_items": c.get("max_items"),
                    "watch_sec": c.get("watch_sec")})
    return out


# ---------------- live (Playwright) ----------------
def _is_login(page) -> bool:
    return "nid.naver.com" in page.url


def _texts(page, sel: str = "a, button") -> list[tuple[str, object]]:
    out = []
    for el in page.query_selector_all(sel):
        try:
            t = (el.inner_text() or "").strip()
        except Exception:
            continue
        if t:
            out.append((t, el))
    return out


def _scroll_all(page, rounds: int = 6) -> None:
    for _ in range(rounds):
        page.mouse.wheel(0, 1500)
        page.wait_for_timeout(600)


def _click_list(ctx, page, cfg: dict, sub: dict, skip_words: list[str], sleep, key: str) -> tuple[int, list[str]]:
    _scroll_all(page)
    pairs = _texts(page)
    names, skipped = filter_candidates([t for t, _ in pairs], sub[key], sub.get("done_texts", []),
                                       skip_words, sub.get("max_items", 20))
    n = 0
    for name in names:
        el = next((e for t, e in pairs if re.sub(r"\s+", " ", t).strip() == name), None)
        if el is None:
            continue
        try:
            before = len(ctx.pages)
            el.click(timeout=5000)
            n += 1
            sleep(random_delay())
            for p in ctx.pages[before:]:  # 새 탭이면 체류 후 닫기
                p.close()
            for ok in ("확인", "닫기"):
                b = page.query_selector(f'button:has-text("{ok}")')
                if b:
                    b.click(timeout=2000)
                    break
        except Exception as e:  # 개별 실패는 계속
            skipped.append(f"error:{name}:{type(e).__name__}")
    return n, skipped


def run_point(ctx, cfg, sleep=time.sleep) -> dict:
    sub = cfg["point"]
    page = ctx.new_page()
    page.goto(sub["url"], wait_until="domcontentloaded")
    if _is_login(page):
        return make_result("point", "needs_login")
    bal0 = parse_amount(page.inner_text("body")[:3000])
    n, skipped = _click_list(ctx, page, cfg, sub, cfg["skip_words"], sleep, "click_texts")
    page.reload(wait_until="domcontentloaded")
    bal1 = parse_amount(page.inner_text("body")[:3000])
    return make_result("point", "ok", clicked=n, skipped=skipped, balance_before=bal0, balance_after=bal1)


def run_cookie(ctx, cfg, sleep=time.sleep) -> dict:
    sub = cfg["cookie"]
    if not sub.get("url"):
        return make_result("cookie", "skip_no_config")
    page = ctx.new_page()
    page.goto(sub["url"], wait_until="domcontentloaded")
    if _is_login(page):
        return make_result("cookie", "needs_login")
    n, skipped = _click_list(ctx, page, cfg, sub, cfg["skip_words"], sleep, "mission_texts")
    claimed = 0
    for t, el in _texts(page, "button"):
        if t.strip() in sub["claim_texts"]:
            try:
                el.click(timeout=5000)
                claimed += 1
                sleep(random_delay())
            except Exception as e:
                skipped.append(f"error:claim:{type(e).__name__}")
    return make_result("cookie", "ok", clicked=n + claimed, skipped=skipped, claimed=claimed)


def run_live(ctx, cfg, sleep=time.sleep) -> dict:
    sub = cfg["live"]
    page = ctx.new_page()
    page.goto(sub["url"], wait_until="domcontentloaded")
    if _is_login(page):
        return make_result("live", "needs_login")
    _scroll_all(page, 2)
    cands = [(t, e) for t, e in _texts(page) if any(k in t for k in sub["live_texts"]) and not is_skip(t, cfg["skip_words"])]
    if not cands:
        return make_result("live", "no_live")
    cands[0][1].click(timeout=5000)
    sleep(sub.get("watch_sec", 60))
    body = ""
    for p in ctx.pages:
        try:
            body += p.inner_text("body")[:2000]
        except Exception:
            pass
    got = bool(re.search(r"적립|포인트", body))
    for p in ctx.pages[1:]:
        p.close()
    return make_result("live", "ok", clicked=1, accrual_seen=got)


RUNNERS = {"point": run_point, "cookie": run_cookie, "live": run_live}


def run_live_all(modes: list[str], cfg: dict) -> list[dict]:
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(Path(__file__).parent))
    import etoland_npay_collector as col
    prof = col.profile_dir_for(PROFILE_NAME)
    results = []
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(USER_DATA), channel="chrome", headless=False,
            args=[f"--profile-directory={prof}", "--new-window"])
        try:
            for m in modes:
                try:
                    results.append(RUNNERS[m](ctx, cfg))
                except Exception as e:
                    results.append(make_result(m, "error", error=f"{type(e).__name__}: {e}"[:200]))
        finally:
            ctx.close()
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=[*MODES, "all"], default="all")
    ap.add_argument("--live", action="store_true", help="실제 실행(기본 dry-run)")
    ap.add_argument("--config", type=Path, default=CFG_PATH)
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    modes = list(MODES) if a.mode == "all" else [a.mode]
    results = run_live_all(modes, cfg) if a.live else plan(modes, cfg)
    doc = {"ts": datetime.now().isoformat(timespec="seconds"), "live": a.live, "results": results}
    if a.live:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / f"naver_3in1_{datetime.now():%Y%m%d_%H%M}.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(doc, ensure_ascii=False, indent=2))
    return 2 if any(r["status"] == "needs_login" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
