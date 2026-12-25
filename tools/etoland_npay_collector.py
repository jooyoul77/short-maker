"""etoland 일일적립 글 → 네이버페이 클릭적립 공식 링크 수집 + bg_backend(Cua, 포커스·마우스 비간섭) 클릭.

흐름: 글 HTML 읽기 전용 수집 → 공식 도메인·경로 allowlist 로만 추출 → dedup(output/etoland_npay_done.json)
      → (--live) 로그인 유지 크롬 창 주소창에 set_value+Enter, 3~6초 랜덤 대기 후 읽기 → 원래 주소로 복귀.
안전: *.naver.com / *.pay.naver.com 이면서 /npay/v2/click-point/ 경로만. 외부 단축 URL·광고(adison·pincrux 등)·가입·결제 제외.
      결제·구매·장바구니·본인인증·캡차·로그인 풀림 감지 시 재시도 없이 즉시 중단(exit 2).
사용: python tools/etoland_npay_collector.py [--post-url URL | --list-url URL] [--live] [--limit N] [--title 네이버페이]
기본은 dry-run(추출·dedup 확인만). 정기 실행: --live 만 붙여 스케줄러에 등록.
"""
from __future__ import annotations
import argparse, html, json, random, re, subprocess, sys, time, urllib.parse, urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DONE = ROOT / "output" / "etoland_npay_done.json"
LIST_URL = ("https://etoland.co.kr/hit/list?filter=latest&page=1&search_type=subject_content&search_keyword="
            + urllib.parse.quote("적립"))
UA = {"User-Agent": "Mozilla/5.0"}
ALLOW_HOST = re.compile(r"(^|\.)naver\.com$")
ALLOW_PATH = "/npay/v2/click-point/"
BLOCK_WORDS = ("결제", "구매", "주문", "장바구니", "본인인증", "인증번호", "캡차", "captcha", "로그인", "sign in", "nid.naver.com", "2단계")
CUA_GLOB = "Test/gui_engines/cua/bin/*/cua-driver.exe"
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Stop(RuntimeError): ...


def fetch(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def today_post(list_url: str) -> str | None:
    """목록에서 오늘 날짜(YYYY-MM-DD) 일일적립 글 URL."""
    t = date.today().isoformat()
    for m in re.finditer(r'href="(/hit/hotdeal/view/[^"]+)"', fetch(list_url)):
        u = html.unescape(m.group(1))
        if t in urllib.parse.unquote(u) and "적립" in urllib.parse.unquote(u):
            return "https://etoland.co.kr" + u
    return None


def extract(page: str) -> list[str]:
    out = []
    for m in re.finditer(r'href="(https://[^"]+)"', page):
        u = html.unescape(m.group(1)); p = urllib.parse.urlparse(u)
        if ALLOW_HOST.search(p.hostname or "") and p.path.startswith(ALLOW_PATH) and "eventId=" in p.query and u not in out:
            out.append(u)
    return out


def load_done() -> dict:
    return json.loads(DONE.read_text(encoding="utf-8")) if DONE.exists() else {}


def event_id(u: str) -> str:
    return urllib.parse.parse_qs(urllib.parse.urlparse(u).query)["eventId"][0]


# ── Cua(bg_backend 와 같은 드라이버) ──
def cua(tool: str, args: dict, exe: Path, timeout=30) -> dict:
    args = {**args, "session": "etoland_npay"} if tool in ("get_window_state", "set_value", "press_key", "list_windows") else args
    r = subprocess.run([str(exe), "call", tool, json.dumps(args)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout, creationflags=NOWIN)
    if r.returncode != 0:
        raise Stop(f"cua {tool} rc={r.returncode}: {(r.stdout + r.stderr)[-200:]}")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"raw": r.stdout}


def find_window(exe: Path, title: str) -> dict:
    d = cua("list_windows", {}, exe)
    for w in d.get("windows", d):
        if w.get("app_name") == "chrome.exe" and title in (w.get("title") or ""):
            return w
    raise Stop(f"chrome window with {title!r} not found")


def state(exe, w) -> tuple[str, str, str]:
    st = cua("get_window_state", {"pid": w["pid"], "window_id": w["window_id"], "include_screenshot": False}, exe)
    tree = st.get("tree_markdown", "")
    omni = re.search(r'\[(\d+)\] Edit "주소창[^"]*" \[value="([^"]*)"', tree)
    return st["snapshot_id"], (omni.group(1) if omni else ""), tree


def check_blocked(tree: str):
    head = "\n".join(tree.splitlines()[:2])  # 창 제목
    doc = re.search(r'Document "[^"]*" \[value="([^"]*)"', tree)
    blob = (head + " " + (doc.group(1) if doc else "")).lower()
    for w in BLOCK_WORDS:
        if w.lower() in blob:
            raise Stop(f"blocked signal {w!r}: {head.strip()[:60]}")


def points(tree: str) -> int | None:
    m = re.search(r'포인트[^\n]{0,30}?([\d,]{1,9})\s*원', tree)
    return int(m.group(1).replace(",", "")) if m else None


def navigate(exe, w, url: str) -> str:
    sid, idx, tree = state(exe, w)
    if not idx:
        raise Stop("omnibox not found")
    tok = f"{sid}:{idx}"
    cua("set_value", {"pid": w["pid"], "window_id": w["window_id"], "element_token": tok, "value": url}, exe)
    cua("press_key", {"pid": w["pid"], "window_id": w["window_id"], "key": "Return"}, exe)
    return tree


def click_all(links: list[str], title: str, limit: int) -> dict:
    exe = next(ROOT.glob(CUA_GLOB), None)
    if exe is None:
        raise Stop("cua-driver.exe missing")
    w = find_window(exe, title)
    _, _, tree0 = state(exe, w)
    check_blocked(tree0)
    home = re.search(r'Document "[^"]*" \[value="([^"]*)"', tree0)
    home_url = home.group(1) if home else "https://pay.naver.com/home"
    p0 = points(tree0)
    done, results = load_done(), []
    try:
        for u in links[:limit]:
            navigate(exe, w, u)
            time.sleep(random.uniform(3, 6))
            _, _, tree = state(exe, w)
            check_blocked(tree)
            done[event_id(u)] = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "title": tree.splitlines()[0][:60]}
            DONE.parent.mkdir(parents=True, exist_ok=True)
            DONE.write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
            results.append(event_id(u))
    finally:  # 복귀(중단 시에도). 로그인 풀림 등에서도 재시도 없음.
        try:
            navigate(exe, w, home_url); time.sleep(4)
            p1 = points(state(exe, w)[2])
        except Exception:
            p1 = None
    return {"clicked": results, "points_before": p0, "points_after": p1}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-url"); ap.add_argument("--list-url", default=LIST_URL)
    ap.add_argument("--live", action="store_true"); ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--title", default="네이버페이")
    a = ap.parse_args()
    post = a.post_url or today_post(a.list_url)
    if not post:
        print("no today post"); return 1
    links = extract(fetch(post)); done = load_done()
    fresh = [u for u in links if event_id(u) not in done]
    print(f"post={post}\nextracted={len(links)} new={len(fresh)} already_done={len(links) - len(fresh)}")
    for u in fresh: print(" ", u)
    if not a.live:
        print("dry-run (클릭 없음). --live 로 실행"); return 0
    try:
        res = click_all(fresh, a.title, a.limit)
    except Stop as e:
        print(f"STOPPED: {e}"); return 2
    print(json.dumps(res, ensure_ascii=False)); return 0


if __name__ == "__main__":
    sys.exit(main())
