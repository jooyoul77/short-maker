"""매일 포인트 적립 러너 (0토큰). 규칙: docs/notes/points_rules.md

1) etoland 당일 '적립' 글 HTML 파싱 → click-point 전체(pointdraw_ 포함) + 시간대(자정/08/10/14시) 일일적립 링크
2) 기존 로그인 크롬(프로필 "주열", 9222 OFF, --new-window)을 cua 드라이버로 순회.
   페이지마다 끝까지 스크롤하며 트리·캡처를 저장하고, 전체를 본 뒤에만 '미확인'으로 판정한다.
3) 결제홈 15초 스크롤 유지, 시작/끝 네이버페이 잔액 비교.
4) 실패/미확인만 텔레그램 OPS 방 1줄.
사용:
  python tools/daily_points_runner.py --dry-run [--html-file f.html | --post-url URL]   # 파싱만, 크롬·텔레그램 없음
  python tools/daily_points_runner.py --live                                        # 실제 순회(07:00 스케줄)
  python tools/daily_points_runner.py --print-schedule                              # schtasks 등록 명령 출력
결제·인증·로그인 입력은 하지 않는다(보이면 미확인으로만 기록).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import sys
import time
import urllib.parse
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import etoland_npay_collector as col  # noqa: E402  (fetch/today_post/cua/open_pay_window/points 재사용)

OUT_DIR = ROOT / "output" / "daily_points"
SLOT_RE = re.compile(r"(자정|\d{1,2}\s*시)")
# 일일적립 링크 판별(호스트/경로 키워드)
DAILY_KEYS = ("home.pay", "historybenefit", "quickreward", "mycar", "insurance", "ofw.adison.co", "adison")
BUTTON_WORDS = ("적립", "받기", "출석", "룰렛", "참여", "확인", "클릭", "포인트")
LOGIN_WORDS = ("로그인", "nid.naver.com", "sign in")
PAY_HOLD_SEC = 15


def is_click_point(u: str) -> bool:
    p = urllib.parse.urlparse(u)
    return bool(col.ALLOW_HOST.search(p.hostname or "")) and p.path.startswith(col.ALLOW_PATH)


def is_daily(u: str) -> bool:
    return any(k in u for k in DAILY_KEYS) and not is_click_point(u)


def slot_before(page: str, pos: int) -> str:
    """링크 직전 200자 텍스트에서 가장 가까운 시간대 라벨(없으면 '')."""
    seg = re.sub(r"<[^>]+>", " ", page[max(0, pos - 400):pos])[-200:]
    ms = SLOT_RE.findall(seg)
    return re.sub(r"\s+", "", ms[-1]) if ms else ""


def parse_post(page: str) -> dict:
    """글 HTML → {click_points:[url], daily:[{url,slot}]}. pointdraw_ 도 click-point 에 포함."""
    cps: list[str] = []
    daily: list[dict] = []
    seen: set[str] = set()
    for m in re.finditer(r'href="(https?://[^"]+)"', page):
        u = html.unescape(m.group(1))
        if u in seen:
            continue
        if is_click_point(u):
            seen.add(u); cps.append(u)
        elif is_daily(u):
            seen.add(u); daily.append({"url": u, "slot": slot_before(page, m.start())})
    return {"click_points": cps, "daily": daily}


def classify_tree(trees: list[str]) -> tuple[str, list[str]]:
    """전체 스크롤 후 트리 모음 → (상태, 발견 버튼 단어). 상태: ok | login_suspect | no_button."""
    blob = "\n".join(trees)
    found = [w for w in BUTTON_WORDS if w in blob]
    if any(w.lower() in blob.lower() for w in LOGIN_WORDS) and not found:
        return "login_suspect", found
    return ("ok" if found else "no_button"), found


def _save_shot(resp: dict, path: Path) -> bool:
    """get_window_state 응답에서 스크린샷을 찾아 저장(경로·base64 키를 모두 허용)."""
    for k, v in resp.items():
        if not isinstance(v, str) or "screenshot" not in k.lower() and k.lower() not in ("image", "png"):
            continue
        try:
            if len(v) < 400 and Path(v).is_file():
                path.write_bytes(Path(v).read_bytes()); return True
            path.write_bytes(base64.b64decode(v.split(",")[-1], validate=False))
            return path.stat().st_size > 1000
        except Exception:
            continue
    return False


def scroll_capture(exe: Path, w: dict, name: str, out: Path, max_pages: int = 12, cua=col.cua) -> dict:
    """맨 위부터 끝까지 페이지 단위 스크롤. 매 화면 캡처, 트리가 2번 연속 같으면 바닥으로 본다."""
    out.mkdir(parents=True, exist_ok=True)
    trees, shots, last, same = [], [], "", 0
    for i in range(max_pages + 1):
        st = cua("get_window_state", {"pid": w["pid"], "window_id": w["window_id"], "include_screenshot": True}, exe)
        tree = st.get("tree_markdown", "")
        trees.append(tree)
        f = out / f"{name}_{i:02d}.png"
        if _save_shot(st, f):
            shots.append(f.name)
        h = hashlib.md5(tree.encode("utf-8", "replace")).hexdigest()
        same = same + 1 if h == last else 0
        last = h
        if same >= 2:
            break
        cua("scroll", {"pid": w["pid"], "window_id": w["window_id"], "by": "page", "amount": 1, "direction": "down"}, exe)
        time.sleep(1.2)
    status, found = classify_tree(trees)
    return {"screens": len(trees), "captures": shots, "status": status, "buttons": found,
            "no_capture": not shots}


def hold_scroll(exe: Path, w: dict, secs: int = PAY_HOLD_SEC, cua=col.cua) -> None:
    """결제홈 체류: 아래·위로 천천히 스크롤하며 secs 초 유지."""
    end, down = time.time() + secs, True
    while time.time() < end:
        cua("scroll", {"pid": w["pid"], "window_id": w["window_id"], "by": "line",
                       "amount": 5, "direction": "down" if down else "up"}, exe)
        down = not down
        time.sleep(1.5)


def build_targets(parsed: dict) -> list[dict]:
    t = [{"kind": "click-point", "url": u, "slot": ""} for u in parsed["click_points"]]
    t += [{"kind": "daily", "url": d["url"], "slot": d["slot"]} for d in parsed["daily"]]
    return t


def run_live(targets: list[dict], day_dir: Path) -> dict:
    exe = next(ROOT.glob(col.CUA_GLOB), None)
    if exe is None:
        raise col.Stop("cua-driver.exe missing")
    w = col.open_pay_window(exe, "네이버페이")
    res: list[dict] = []
    bal0 = bal1 = None
    try:
        _, _, tree0 = col.state(exe, w)
        bal0 = col.points(tree0)
        hold_scroll(exe, w)
        for i, t in enumerate(targets):
            r = {**t}
            try:
                col.navigate(exe, w, t["url"])
                time.sleep(4)
                r.update(scroll_capture(exe, w, f"{i:02d}_{t['kind']}", day_dir / "shots"))
            except Exception as e:  # 한 항목 실패가 전체를 막지 않게 — 이유를 기록
                r.update(status="error", error=str(e)[:150])
            res.append(r)
        col.navigate(exe, w, col.HOME_URL); time.sleep(4)
        hold_scroll(exe, w)
        bal1 = col.points(col.state(exe, w)[2])
    finally:
        col.close_window(exe, w)
    return {"results": res, "balance_before": bal0, "balance_after": bal1}


def problems(results: list[dict]) -> list[dict]:
    return [r for r in results if r.get("status") != "ok" or r.get("no_capture")]


def ops_line(day: str, results: list[dict], bal0, bal1) -> str | None:
    bad = problems(results)
    if not bad:
        return None
    names = ", ".join(f"{r['kind']}:{(r.get('slot') or urllib.parse.urlparse(r['url']).netloc)}={r.get('status')}"
                      for r in bad[:5])
    return f"[포인트 {day}] 미확인 {len(bad)}/{len(results)}건: {names} (잔액 {bal0}→{bal1}, 캡처 output/daily_points/{day})"


def notify_ops(text: str) -> bool:
    import telegram_notify as tn
    env = tn._read_env()
    tid = env.get("TG_TOPIC_OPS", "")
    return tn.send_text(text, thread_id=int(tid) if tid.isdigit() else None)


SCHEDULE_CMD = (r'schtasks /Create /SC DAILY /ST 07:00 /TN "DailyPoints" /F /TR '
                r'"D:\shorts-maker\studio\.venv\Scripts\python.exe D:\shorts-maker\tools\daily_points_runner.py --live"')


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--live", action="store_true")
    ap.add_argument("--print-schedule", action="store_true")
    ap.add_argument("--post-url"); ap.add_argument("--html-file")
    ap.add_argument("--limit", type=int, default=60)
    a = ap.parse_args(argv)
    if a.print_schedule:
        print(SCHEDULE_CMD); return 0
    if not (a.dry_run or a.live):
        ap.error("--dry-run 또는 --live 필요")
    day = date.today().isoformat()
    if a.html_file:
        page = Path(a.html_file).read_text(encoding="utf-8")
    else:
        url = a.post_url or col.today_post(col.LIST_URL)
        if not url:
            line = f"[포인트 {day}] 당일 일일적립 글을 못 찾음"
            print(line)
            if a.live:
                notify_ops(line)
            return 1
        page = col.fetch(url)
    targets = build_targets(parse_post(page))[: a.limit]
    day_dir = OUT_DIR / day
    day_dir.mkdir(parents=True, exist_ok=True)
    if a.dry_run:
        (day_dir / "targets.json").write_text(json.dumps(targets, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"dry-run: click-point {sum(t['kind']=='click-point' for t in targets)}개, daily {sum(t['kind']=='daily' for t in targets)}개")
        return 0
    try:
        out = run_live(targets, day_dir)
    except col.Stop as e:
        line = f"[포인트 {day}] 중단: {str(e)[:120]}"
        print(line); notify_ops(line); return 2
    (day_dir / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    line = ops_line(day, out["results"], out["balance_before"], out["balance_after"])
    print(line or f"전부 확인 {len(out['results'])}건, 잔액 {out['balance_before']}→{out['balance_after']}")
    if line:
        notify_ops(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
