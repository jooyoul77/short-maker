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
import os
import re
import subprocess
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
OK_STATUS = ("ok", "claimed", "done")
# 로그인 풀림 표지(트리 한 줄 단위) — 보이면 약관·로그인 입력 없이 스킵
LOGIN_MARKERS = ('"로그인/회원가입"', '"로그인 해주세요"', 'Hyperlink "로그인"', "로그인하고")
TERMS_RE = re.compile(r'(Button|CheckBox)[^\n]*(약관[^\n]{0,10}동의|동의하고|동의합니다|전체\s*동의)')
# 웹 출석 사이트(9222 OFF 메인 크롬 프로필, 전용 새 창): URL·누르는 버튼 정규식·(옵션) 퀴즈 답
WEB_SITES = [
    {"name": "롯데칠성몰", "url": "https://mall.lottechilsung.co.kr/daily-check", "button": r'Button "출석체크하기"',
     "naver_login": True},  # 롯데칠성몰은 네이버 로그인(프로필 '주열' 네이버 세션)
    {"name": "G마켓", "url": "https://www.gmarket.co.kr/n/smilehome", "button": r'Button "출첵하고캐시받기"',
     "naver_login": True},  # G마켓도 '네이버로 로그인' 버튼으로 로그인 복구
    {"name": "옥션 매일플러스", "url": "https://eventv2.auction.co.kr/event3/2022/08/0822_MaeilPlus/w_point.aspx",
     "button": r'Button "정답 제출하고 캐시 20원 받기"', "answer_edit": r'Edit "정답을 입력', "answer": "베스트"},  # 퀴즈: 옥션 '베스트'(힌트=m.auction.co.kr/Best)
]
ADB = os.environ.get("ADB_PATH") or r"C:\tools\platform-tools\adb.exe"  # PATH 에 없다
ADB_SERIAL = os.environ.get("ADB_SERIAL", "192.168.219.119:5555")
ALADIN_PKG = "kr.co.aladin.third_shop"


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


def benefit_total(tree: str) -> int | None:
    """결제홈 '적립혜택 합계'. 숫자가 글자 한 칸씩 Text 노드로 쪼개져 있다
    ("12월 결제로 받은 혜택 안내 보기" 다음 Text '1','2',',','2','6','3' … Text '원').
    못 읽으면 '제휴카드/이벤트적립/결제혜택' 3칸 합으로 대체."""
    lines = tree.splitlines()
    for i, ln in enumerate(lines):
        if "혜택 안내 보기" in ln and "Button" in ln:
            digits = ""
            for nxt in lines[i + 1:i + 30]:
                m = re.search(r'Text "([^"]*)"', nxt)
                if not m:
                    continue
                t = m.group(1)
                if t == "원":
                    break
                if re.fullmatch(r"[\d,]+", t):
                    digits += t
                elif digits:
                    break
            if digits.replace(",", ""):
                return int(digits.replace(",", ""))
    parts = [int(x.replace(",", "")) for x in re.findall(r'ListItem "(?:제휴카드|이벤트적립|결제혜택)([\d,]+)원"', tree)]
    return sum(parts) if len(parts) == 3 else None


def read_balance(exe: Path, w: dict, tries: int = 4) -> int | None:
    for _ in range(tries):
        v = benefit_total(col.state(exe, w)[2])
        if v is not None:
            return v
        time.sleep(2)
    return None


def find_idx(tree: str, pattern: str) -> str | None:
    m = re.search(r"\[(\d+)\] " + pattern, tree)
    return m.group(1) if m else None


def click_idx(exe: Path, w: dict, sid: str, idx: str) -> None:
    try:
        col.cua("click", {"pid": w["pid"], "window_id": w["window_id"], "element_token": f"{sid}:{idx}",
                          "delivery_mode": "foreground"}, exe)
    except col.Stop as e:
        if "input may have been sent" not in str(e):  # 입력은 갔고 '이전 창 포커스 복원'만 실패 — 결과는 화면 문구로 검증
            raise


def is_logged_out(tree: str) -> bool:
    return any(k in tree for k in LOGIN_MARKERS)


def open_site_window(exe: Path, url: str, timeout: float = 25.0) -> dict:
    """사이트별 전용 새 창(연속 navigate 가 막히는 사이트 회피). 실행 전에 없던 창만 반환."""
    before = set(col.chrome_windows(exe, ""))
    subprocess.Popen(col.launch_cmd(col.profile_dir_for(), url), creationflags=col.NOWIN)
    end = time.time() + timeout
    while time.time() < end:
        time.sleep(2)
        new = [w for i, w in col.chrome_windows(exe, "").items() if i not in before]
        if new:
            time.sleep(5)  # 로드 대기
            return new[0]
    raise col.Stop("site window did not appear")


def click_popup_ok(exe: Path, w: dict) -> str:
    """클릭적립 페이지의 안내 팝업 문구를 읽고 '확인' 버튼을 누른다. 반환: 팝업 문구('' 이면 팝업 없음)."""
    sid, _, tree = col.state(exe, w)
    msg = " ".join(dict.fromkeys(re.findall(r'Text "([^"]*(?:적립|원|참여|완료)[^"]*)"', tree)))[:120]
    idx = find_idx(tree, r'Button "확인"')
    if idx:
        click_idx(exe, w, sid, idx)
        time.sleep(1)
    return msg


NAVER_BTN_RE = r'(?:Button|Hyperlink|Link|Image)[^\n]*(?:네이버\s*(?:아이디\s*)?로그인|네이버로\s*(?:시작|로그인)|NAVER|naver)'
BLOCK_WORDS = ("자동입력 방지", "캡차", "captcha", "2단계 인증", "인증번호", "새로운 환경에서 로그인", "비밀번호")


def find_naver_btn(tree: str) -> str | None:
    """간편 로그인 영역: ListItem "네이버" 아래 이름 없는 Button(롯데칠성몰) 또는 '네이버 로그인' 이름 버튼."""
    m = re.search(r'ListItem "네이버"\s*\n\s*- \[(\d+)\] Button', tree)
    return m.group(1) if m else find_idx(tree, NAVER_BTN_RE)


def naver_login(exe: Path, w: dict) -> tuple[bool, str]:
    """로그인 화면에서 '네이버 로그인' 버튼만 클릭. 캡차·2차인증·비밀번호 요구가 보이면 우회 없이 중단."""
    sid, _, tree = col.state(exe, w)
    idx = find_naver_btn(tree)
    if not idx:  # 로그인 진입 버튼('로그인/회원가입')부터 눌러 로그인 화면으로
        entry = find_idx(tree, r'(?:Button|Hyperlink) "로그인(?:/회원가입)?"')
        if not entry:
            return False, "로그인 진입 버튼 없음"
        click_idx(exe, w, sid, entry); time.sleep(4)
        sid, _, tree = col.state(exe, w)
        idx = find_naver_btn(tree)
        if not idx:
            return False, "네이버 로그인 버튼 없음"
    click_idx(exe, w, sid, idx); time.sleep(6)
    for _ in range(8):  # 콜백 '로그인 진행 중입니다.' 이 끝날 때까지(도중에 이동하면 로그인이 끊긴다)
        _, _, tree = col.state(exe, w)
        if "로그인 진행 중" not in tree:
            break
        time.sleep(3)
    else:
        return False, "네이버 로그인 콜백이 '로그인 진행 중'에서 멈춤(사이트 측) — 우회 안 함, 중단"
    low = tree.lower()
    hit = next((k for k in BLOCK_WORDS if k != "비밀번호" and k.lower() in low), "")
    if hit:
        return False, f"추가 인증 요구({hit}) — 우회 안 함, 중단"
    # 네이버 동의/계속하기 화면: '로그인' 단순 확인 버튼만(비밀번호 입력칸이 없을 때)
    if "nid.naver.com" in tree.lower() or "네이버 로그인" in tree:
        sid, _, tree = col.state(exe, w)
        if re.search(r'Edit[^\n]*(비밀번호|password)', tree, re.I):
            return False, "비밀번호 입력 요구 — 우회 안 함, 중단"
        ok = find_idx(tree, r'Button "(?:로그인|동의하고 계속하기|계속하기|확인)"')
        if ok:
            click_idx(exe, w, sid, ok); time.sleep(6)
    return True, "네이버 로그인 진행"


def run_web_site(exe: Path, site: dict, day_dir: Path) -> dict:
    r = {"kind": "web", "name": site["name"], "url": site["url"], "slot": ""}
    w = open_site_window(exe, site["url"])
    try:
        sid, _, tree = col.state(exe, w)
        if site.get("naver_login") and is_logged_out(tree):
            ok, why = naver_login(exe, w)
            if not ok:
                return {**r, "status": "skip_login", "reason": why}
            col.navigate(exe, w, site["url"]); time.sleep(5)
            sid, _, tree = col.state(exe, w)
        if is_logged_out(tree):
            return {**r, "status": "skip_login", "reason": "로그인 풀림(트리에 로그인 버튼) — 입력 없이 스킵"}
        if TERMS_RE.search(tree):
            return {**r, "status": "skip_terms", "reason": "약관 동의 필요 — 자동 동의 안 함"}
        if "answer_edit" in site:
            ai = find_idx(tree, site["answer_edit"])
            if not ai:
                return {**r, "status": "fail", "reason": "퀴즈 입력칸 없음"}
            col.cua("set_value", {"pid": w["pid"], "window_id": w["window_id"], "element_token": f"{sid}:{ai}", "value": site["answer"]}, exe)
            sid, _, tree = col.state(exe, w)
        bi = find_idx(tree, site["button"])
        if not bi:
            done = any(k in tree for k in ("출석완료", "출석 완료", "참여완료", "이미"))
            return {**r, "status": "done" if done else "fail", "reason": "버튼 없음" + (" (이미 완료 표시)" if done else "")}
        click_idx(exe, w, sid, bi)
        time.sleep(4)
        st = col.cua("get_window_state", {"pid": w["pid"], "window_id": w["window_id"], "include_screenshot": True}, exe)
        _save_shot(st, day_dir / "shots" / f"web_{site['name']}.png")
        tree2 = st.get("tree_markdown", "")
        txt = " ".join(re.findall(r'(?:Text|Alert|Dialog|ListItem) "([^"]*(?:완료|이미|성공|오답|실패|적립|지급|캐시)[^"]*)"', tree2))[:150]
        bad = any(k in txt for k in ("오답", "실패", "틀"))
        return {**r, "status": "fail" if bad else "done", "reason": txt or "클릭함(결과 문구 미확인)"}
    finally:
        col.close_window(exe, w)


def adb(*args: str, timeout: int = 30) -> str:
    r = subprocess.run([ADB, "-s", ADB_SERIAL, *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=col.NOWIN,
                       env={**os.environ, "MSYS_NO_PATHCONV": "1"})
    return r.stdout


def ui_nodes() -> list[tuple[str, tuple[int, int]]]:
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml")
    x = adb("exec-out", "cat", "/sdcard/ui.xml")
    out = []
    for n in re.findall(r"<node [^>]*>", x):
        t = (re.search(r' text="([^"]*)"', n) or [0, ""])[1] or (re.search(r'content-desc="([^"]*)"', n) or [0, ""])[1]
        b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
        if t and b:
            x1, y1, x2, y2 = map(int, b.groups())
            if x2 > x1 and y2 > y1 and y1 < 3000:
                out.append((t, ((x1 + x2) // 2, (y1 + y2) // 2)))
    return out


def tap_text(words: tuple[str, ...]) -> bool:
    for t, (x, y) in ui_nodes():
        if any(t.replace(" ", "") == w.replace(" ", "") for w in words):
            adb("shell", "input", "tap", str(x), str(y)); return True
    return False


def run_aladin() -> dict:
    """S10+ 알라딘 앱: 실행 → (팝업 닫기) → '출석체크' 진입 → '출석 완료' 문구로 판정."""
    r = {"kind": "app", "name": "알라딘(S10+)", "url": ALADIN_PKG, "slot": ""}
    if not Path(ADB).is_file():
        return {**r, "status": "fail", "reason": f"adb 없음({ADB})"}
    if ADB_SERIAL not in adb("devices"):
        adb("connect", ADB_SERIAL)
        if ADB_SERIAL not in adb("devices") or "offline" in adb("devices"):
            return {**r, "status": "fail", "reason": "S10+ adb 연결 실패"}
    adb("shell", "am", "force-stop", ALADIN_PKG)  # 항상 홈에서 시작(이전 화면 잔류 방지)
    adb("shell", "monkey", "-p", ALADIN_PKG, "-c", "android.intent.category.LAUNCHER", "1")
    time.sleep(8)
    texts = [t for t, _ in ui_nodes()]
    if any("로그인" == t for t in texts) and "로그아웃" not in texts:
        return {**r, "status": "skip_login", "reason": "앱 로그인 풀림"}
    tap_text(("닫기",)); time.sleep(1.5)
    if not tap_text(("출석체크", "출석 체크")):
        return {**r, "status": "fail", "reason": "홈에서 '출석체크' 타일을 못 찾음"}
    time.sleep(6)
    texts = [t for t, _ in ui_nodes()]
    if any("출석 완료" in t or "출석완료" in t for t in texts):
        return {**r, "status": "done", "reason": next(t for t in texts if "출석" in t and "완료" in t)}
    return {**r, "status": "fail", "reason": "출석 완료 문구 미확인: " + " / ".join(t for t in texts if "출석" in t)[:100]}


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
        bal0 = read_balance(exe, w)
        hold_scroll(exe, w)
        for i, t in enumerate(targets):
            r = {**t}
            try:
                col.navigate(exe, w, t["url"])
                time.sleep(4)
                if t["kind"] == "click-point":  # 로드 자체가 적립 — 안내 팝업을 읽고 '확인'(약관 없음)
                    r["popup"] = click_popup_ok(exe, w)
                r.update(scroll_capture(exe, w, f"{i:02d}_{t['kind']}", day_dir / "shots"))
            except Exception as e:  # 한 항목 실패가 전체를 막지 않게 — 이유를 기록
                r.update(status="error", error=str(e)[:150])
            res.append(r)
    finally:
        col.close_window(exe, w)
    for site in WEB_SITES:  # 사이트별 전용 창 — 한 곳 실패가 다른 곳을 막지 않는다
        try:
            res.append(run_web_site(exe, site, day_dir))
        except Exception as e:
            res.append({"kind": "web", "name": site["name"], "url": site["url"], "slot": "", "status": "fail", "reason": str(e)[:120]})
    try:
        res.append(run_aladin())
    except Exception as e:
        res.append({"kind": "app", "name": "알라딘(S10+)", "url": ALADIN_PKG, "slot": "", "status": "fail", "reason": str(e)[:120]})
    w = col.open_pay_window(exe, "네이버페이")  # 마지막: 결제홈 체류 후 잔액 재측정
    try:
        time.sleep(3)
        hold_scroll(exe, w)
        bal1 = read_balance(exe, w)
    finally:
        col.close_window(exe, w)
    return {"results": res, "balance_before": bal0, "balance_after": bal1}


def problems(results: list[dict]) -> list[dict]:
    return [r for r in results if r.get("status") not in OK_STATUS or r.get("no_capture")]


def ops_line(day: str, results: list[dict], bal0, bal1) -> str | None:
    bad = problems(results)
    if not bad:
        return None
    names = ", ".join(f"{r['kind']}:{r.get('name') or r.get('slot') or urllib.parse.urlparse(r['url']).netloc}={r.get('status')}"
                      for r in bad[:5])
    return f"[포인트 {day}] 미확인 {len(bad)}/{len(results)}건: {names} (잔액 {bal0}→{bal1}, 캡처 output/daily_points/{day})"


def notify_ops(text: str) -> bool:
    import telegram_notify as tn
    env = tn._read_env()
    tid = env.get("TG_TOPIC_OPS", "")
    return tn.send_text(text, thread_id=int(tid) if tid.isdigit() else None)


SCHEDULE_CMD = (r'schtasks /Create /SC DAILY /ST 07:00 /TN "DailyPoints" /F /TR '
                r'"D:\shorts-maker\studio\.venv\Scripts\python.exe D:\shorts-maker\tools\daily_points_runner.py --live"')


def only_web(key: str, day_dir: Path) -> int:
    exe = next(ROOT.glob(col.CUA_GLOB), None)
    if exe is None:
        print("cua-driver.exe missing"); return 2
    for site in [x for x in WEB_SITES if key in x["name"]]:
        try:
            r = run_web_site(exe, site, day_dir)
        except Exception as e:
            r = {"name": site["name"], "status": "fail", "reason": str(e)[:150]}
        print(f"{r.get('name')} {r.get('status')} {r.get('reason', '')}")
    return 0


def summarize_3in1(rc, stdout, error: str | None = None) -> dict:
    """3in1 실행 결과를 로그·result.json 용 요약으로. 파싱 실패해도 rc 는 남긴다."""
    info = {"ran": error is None, "rc": rc, "modes": [], "clicked_total": 0, "balance_change": "미확인"}
    if error:
        info["error"] = error
    try:
        text = stdout.decode("utf-8", "replace") if isinstance(stdout, bytes) else (stdout or "")
        rows = json.loads(text).get("results", []) if text.strip() else []
    except Exception:
        rows = []
        info["parse"] = "fail"
    for r in rows:
        info["modes"].append({"mode": r.get("mode"), "status": r.get("status"),
                              "reason": r.get("reason") or r.get("popup") or "", "clicked": r.get("clicked", 0)})
        info["clicked_total"] += r.get("clicked") or 0
        if r.get("gain") is not None:
            info["balance_change"] = f"{r['gain']:+d}"
    return info


def run_naver_3in1(day_dir: Path | None = None) -> int:
    """기존 사이트 적립 뒤 순차 실행. 실패해도 본 러너 결과는 바꾸지 않고 rc!=0 만 알림.
    성공이든 실패든 결과를 로그와 day_dir/result.json["naver_3in1"] 에 남긴다."""
    script = Path(__file__).parent / "naver_3in1_points.py"
    stdout, err = b"", None
    try:
        p = subprocess.run([sys.executable, str(script), "--mode", "all", "--live"],
                           timeout=900, capture_output=True)
        rc, stdout = p.returncode, getattr(p, "stdout", b"")
    except Exception as e:
        rc, err = 1, f"{type(e).__name__}"
        print(f"naver_3in1 실행 오류 {err}")
    info = summarize_3in1(rc, stdout, err)
    modes = " ".join(f"{m['mode']}={m['status']}" + (f"({m['reason']})" if m["reason"] else "") for m in info["modes"])
    print(f"naver_3in1 rc={rc} {modes or '모드 결과 없음'} 적립 {info['clicked_total']}건 잔액변화 {info['balance_change']}")
    if day_dir is not None:
        try:
            f = Path(day_dir) / "result.json"
            doc = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
            doc["naver_3in1"] = info
            f.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            print(f"naver_3in1 결과 저장 실패 {type(e).__name__}")
    if rc != 0:
        notify_ops(f"[포인트 {date.today().isoformat()}] naver_3in1 rc={rc}")
    return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--live", action="store_true")
    ap.add_argument("--print-schedule", action="store_true")
    ap.add_argument("--post-url"); ap.add_argument("--html-file")
    ap.add_argument("--limit", type=int, default=60)
    ap.add_argument("--only-web", help="웹 출석 사이트 이름 일부만 실행(예: 롯데칠성몰) — 결제홈·알라딘 생략")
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
    if a.only_web:
        return only_web(a.only_web, day_dir)
    try:
        out = run_live(targets, day_dir)
    except col.Stop as e:
        line = f"[포인트 {day}] 중단: {str(e)[:120]}"
        print(line); notify_ops(line); return 2
    (day_dir / "result.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    line = ops_line(day, out["results"], out["balance_before"], out["balance_after"])
    for r in out["results"]:
        print(f"{r['kind']:11} {(r.get('name') or r.get('slot') or urllib.parse.urlparse(r['url']).netloc)[:22]:22} "
              f"{r.get('status')}  {r.get('popup') or r.get('reason') or ''}"[:140])
    b0, b1 = out["balance_before"], out["balance_after"]
    print(f"네이버페이 적립혜택 합계 {b0}→{b1}" + (f" ({b1 - b0:+d}원)" if b0 is not None and b1 is not None else " (측정 실패)"))
    if not line:
        print(f"전부 확인 {len(out['results'])}건")
    else:
        print(line)
    if line:
        notify_ops(line)
    run_naver_3in1(day_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
