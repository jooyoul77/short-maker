from __future__ import annotations

import json
import os
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SERVICES: List[Dict[str, Any]] = [
    {
        "key": "naver_blog",
        "label": "네이버 블로그",
        "url": "https://blog.naver.com/MyBlog.naver",
        "login_url_markers": ["nid.naver.com", "nidlogin", "ServiceLogin", "signin", "login"],
        "login_body_markers": ["로그인", "회원가입"],
        "ok_body_markers": ["로그아웃", "내 블로그", "대시보드", "이웃블로그"],
    },
    {
        "key": "naver_clip",
        "label": "네이버 클립",
        "url": "https://clipcreators.naver.com/",
        "login_url_markers": ["nid.naver.com", "nidlogin", "ServiceLogin", "signin", "login"],
        "login_body_markers": ["로그인", "회원가입"],
        "ok_body_markers": ["로그아웃", "채널", "크리에이터", "내 클립", "대시보드"],
    },
    {
        "key": "blogger",
        "label": "블로거",
        "url": "https://www.blogger.com/",
        "login_url_markers": ["accounts.google.com", "signin", "login"],
        "login_body_markers": ["로그인", "Sign in"],
        "ok_body_markers": ["로그아웃", "새 글", "새 블로그", "게시물", "통계"],
        "require_ok": True,
    },
    {
        "key": "youtube",
        "label": "유튜브 스튜디오",
        "url": "https://studio.youtube.com/",
        "login_url_markers": ["accounts.google.com", "signin", "login"],
        "login_body_markers": ["로그인", "Sign in"],
        "ok_body_markers": ["로그아웃", "채널 콘텐츠", "콘텐츠", "YouTube 스튜디오", "채널 대시보드", "동영상 업로드"],
        "require_ok": True,
    },
    {
        "key": "coupang_partners",
        "label": "쿠팡 파트너스",
        "url": "https://partners.coupang.com/",
        "login_url_markers": ["signin", "login"],
        "login_body_markers": ["로그인", "회원가입"],
        "ok_body_markers": ["로그아웃", "파트너스", "수익", "정산"],
    },
]


# 다이브(창 모드, 실제 Chrome 프로필) 로 점검할 서비스 — headless 는 차단·탐지됨 (주열님 2026-12-28)
WINDOW_MODE_KEYS = ("coupang_partners", "blogger")


def classify(key: str, url: str, body: str) -> str:
    svc = next((s for s in SERVICES if s["key"] == key), None)
    if not svc:
        return "needs_login"

    lower_url = url.lower()
    for m in svc.get("login_url_markers", []):
        if m.lower() in lower_url:
            return "needs_login"

    if any(b.lower() in body.lower() for b in ("access denied", "접근이 거부", "찾을 수 없")):
        return "needs_login"   # 차단·오류 화면은 로그인된 증거가 아니다 → 다이브 복구 대상

    if key == "coupang_partners":
        has_login = any(bm in body for bm in ["로그인", "회원가입"])
        has_logout = any(om in body for om in ["로그아웃"])
        if has_login and not has_logout:
            return "needs_login"
        return "ok"

    has_login_body = any(bm in body for bm in svc.get("login_body_markers", []))
    has_ok_body = any(om in body for om in svc.get("ok_body_markers", []))

    if has_login_body and not has_ok_body:
        return "needs_login"
    if svc.get("require_ok") and not has_ok_body:
        return "needs_login"

    return "ok"


def reason_from_body(body: str) -> str:
    """needs_login 정확 사유 1개: captcha / 2fa / no_saved_password / unknown."""
    b = body or ""
    if any(m in b for m in ("자동입력 방지", "캡차", "captcha", "보안문자")):
        return "captcha"
    if any(m in b for m in ("2단계 인증", "인증번호", "OTP", "새로운 환경에서 로그인", "기기 인증")):
        return "2fa"
    if any(m in b for m in ("아이디", "비밀번호", "Password")):
        return "no_saved_password"  # 로그인 폼이 빈 채로 남음 = Chrome 저장 비번 없음
    return "unknown"


def check_all(fetch: Callable[[Dict[str, Any]], Tuple[str, str]]) -> Dict[str, str]:
    results: Dict[str, str] = {}
    for svc in SERVICES:
        key = svc["key"]
        try:
            url, body = fetch(svc)
            status = classify(key, url, body)
            results[key] = status
        except Exception:
            results[key] = "error"
    return results


def recover(key: str, runner: Callable[[str], Dict[str, Any]], dry_run: bool) -> Dict[str, Any]:
    if dry_run:
        return {"ok": False, "skipped": "dry_run"}
    try:
        res = runner(key)
        if isinstance(res, dict):
            return res
        return {"ok": bool(res)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def build_alert(results: Dict[str, str]) -> Optional[str]:
    non_ok = {k: v for k, v in results.items() if v != "ok"}
    if not non_ok:
        return None

    parts = []
    svc_map = {s["key"]: s for s in SERVICES}
    for k, status in non_ok.items():
        svc = svc_map.get(k, {"label": k, "url": ""})
        label = svc.get("label", k)
        url = svc.get("url", "")
        parts.append(f"{status}: {label} {url}")

    return " ".join(parts)


# 다이브 점검: 플레이라이트 프로필엔 로그인이 없는 서비스 → 실제 로그인된 PC Chrome 탭을 UIA 로 읽는다
DIVE_TITLES = {"coupang_partners": ["Coupang Partners", "쿠팡 파트너스"]}


def dive_fetch(svc: Dict[str, Any], settle: float = 7.0) -> Tuple[str, str]:
    import time
    repo_root = Path(__file__).resolve().parent.parent
    gui = str(repo_root / "Test" / "gui_agent_v1")
    if gui not in sys.path:
        sys.path.insert(0, gui)
    import bg_backend as bb

    subprocess.run(["cmd", "/c", "start", "", "chrome", svc["url"]], check=False, timeout=20)
    time.sleep(settle)
    for title in DIVE_TITLES.get(svc["key"], ["Chrome"]):
        snap = bb.uia_snapshot(title)
        if snap.get("found"):
            names = [e["name"] for e in snap.get("elements", []) if e.get("name") and "TabItem" not in str(e.get("type")) and "음소거" not in e["name"]]  # 탭 줄 제외(다른 탭 제목 오탐 방지)
            return svc["url"], " ".join(names)[:6000]
    raise RuntimeError(f"dive window not found: {svc['key']}")


def default_fetch(svc: Dict[str, Any]) -> Tuple[str, str]:
    if svc["key"] in DIVE_TITLES:
        return dive_fetch(svc)
    from playwright.sync_api import sync_playwright

    repo_root = Path(__file__).resolve().parent.parent
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    try:
        import naver_blog_poster as nbp
    except ImportError as e:
        raise RuntimeError(f"Failed to import naver_blog_poster: {e}")

    key = svc["key"]
    url = svc["url"]

    profile = None
    if hasattr(nbp, "find_profile"):
        profile = nbp.find_profile()

    if not profile and key in ("naver_blog", "naver_clip", "coupang_partners"):
        raise RuntimeError("No browser profile found via naver_blog_poster")

    if key in ("youtube", "blogger"):
        yt_profile = repo_root / "chrome_youtube_profile"
        if yt_profile.exists():
            profile = str(yt_profile)
        elif not profile:
            raise RuntimeError("No profile for google services")

    profile = Path(profile)
    with sync_playwright() as pw:
        browser_context = None
        if hasattr(nbp, "launch"):
            try:
                browser_context = nbp.launch(pw, profile, key not in WINDOW_MODE_KEYS)[0]  # 쿠팡·블로거는 headless 차단 → 창 모드(다이브)
            except Exception:
                pass

        if browser_context is not None:
            if hasattr(browser_context, "pages") and browser_context.pages:
                page = browser_context.pages[0]
            else:
                page = browser_context.new_page()
            try:
                page.goto(url, timeout=20000)
                try:
                    page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    pass
                final_url = page.url
                body = page.inner_text("body")[:3000]
                return final_url, body
            finally:
                try:
                    browser_context.close()
                except Exception:
                    pass
        else:
            if key in WINDOW_MODE_KEYS:
                raise RuntimeError(f"window mode launch failed: {key}")  # headless 폴백 금지 → error(복구 대상)
            browser = pw.chromium.launch_persistent_context(
                user_data_dir=str(profile) if profile else "",
                headless=True,
            )
            page = browser.new_page()
            try:
                page.goto(url, timeout=20000)
                try:
                    page.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    pass
                final_url = page.url
                body = page.inner_text("body")[:3000]
                return final_url, body
            finally:
                browser.close()


def default_runner(key: str) -> Dict[str, Any]:
    repo_root = Path(__file__).resolve().parent.parent
    skill_json = repo_root / "Test" / "gui_agent_v1" / "skills" / f"login_{key}.json"
    if not skill_json.exists():
        return {"ok": False, "error": "no_skill"}

    cmd = [
        sys.executable,
        str(repo_root / "Test" / "gui_agent_v1" / "skill_runner.py"),
        "run",
        f"login_{key}",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if proc.returncode == 0:
            return {"ok": True}
        return {"ok": False, "error": proc.stderr or proc.stdout}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def default_notify(text: str) -> None:
    try:
        from tools.telegram_notify import send_text
        send_text(text)
    except Exception:
        pass


def run(
    dry_run: bool = False,
    do_recover: bool = False,
    fetch: Optional[Callable[[Dict[str, Any]], Tuple[str, str]]] = None,
    runner: Optional[Callable[[str], Dict[str, Any]]] = None,
    notify: Optional[Callable[[str], None]] = None,
    out_path: Optional[str] = None,
) -> Tuple[Dict[str, Any], int]:
    if fetch is None:
        fetch = default_fetch
    if runner is None:
        runner = default_runner
    if notify is None:
        notify = default_notify

    results = check_all(fetch)
    service_reports: Dict[str, Dict[str, Any]] = {}
    for k, st in results.items():
        service_reports[k] = {"status": st, "recovered": False}

    if not dry_run and do_recover:
        for k, st in list(results.items()):
            if st != "ok":
                rec_res = recover(k, runner, dry_run=False)
                if rec_res.get("ok"):
                    try:
                        svc = next(s for s in SERVICES if s["key"] == k)
                        u, b = fetch(svc)
                        new_st = classify(k, u, b)
                        results[k] = new_st
                        service_reports[k]["status"] = new_st
                        if new_st == "ok":
                            service_reports[k]["recovered"] = True
                    except Exception:
                        pass
                else:
                    try:
                        svc = next(s for s in SERVICES if s["key"] == k)
                        u, b = fetch(svc)
                        new_st = classify(k, u, b)
                        results[k] = new_st
                        service_reports[k]["status"] = new_st
                        if new_st == "ok":
                            service_reports[k]["recovered"] = True
                    except Exception:
                        pass

    all_ok = all(v == "ok" for v in results.values())
    rc = 0 if all_ok else 2

    if not dry_run and not all_ok:
        alert_text = build_alert(results)
        if alert_text:
            notify(alert_text)

    report = {
        "services": service_reports,
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "dry_run": dry_run,
    }

    if out_path is None:
        out_path = "output/login_preflight_latest.json"

    if out_path:
        p = Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

    return report, rc


def ensure_login(
    key: str,
    fetch: Optional[Callable[[Dict[str, Any]], Tuple[str, str]]] = None,
    runner: Optional[Callable[[str], Dict[str, Any]]] = None,
    notify: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """실행 전 사전 확인 훅: 1서비스만 점검 → 아니면 다이브 복구 1회 → 재점검.
    반환 {ok, status, reason}. 실패 시 needs_login 1줄만 알림(재시도 없음). 무음: 성공이면 알림 0."""
    fetch = fetch or default_fetch
    runner = runner or default_runner
    notify = notify or default_notify
    svc = next(s for s in SERVICES if s["key"] == key)

    def probe() -> Tuple[str, str]:
        try:
            u, b = fetch(svc)
            return classify(key, u, b), b
        except Exception as e:  # noqa: BLE001
            return "error", str(e)

    st, body = probe()
    if st == "ok":
        return {"ok": True, "status": "ok", "recovered": False}
    rec = recover(key, runner, dry_run=False)
    st, body = probe()
    if st == "ok":
        return {"ok": True, "status": "ok", "recovered": True}
    reason = "error" if st == "error" else reason_from_body(body)
    if not rec.get("ok") and rec.get("error") and reason == "unknown":
        reason = "recover_failed"
    notify(f"needs_login: {svc['label']} 사유={reason} {svc['url']}")
    return {"ok": False, "status": "needs_login", "reason": reason, "recovered": False}


def main(argv: Optional[List[str]] = None) -> None:
    if argv is None:
        argv = sys.argv[1:]

    dry_run = "--dry-run" in argv
    do_recover = "--recover" in argv
    if do_recover:  # `--recover naver_blog` = 해당 서비스만 점검·복구 1회
        i = argv.index("--recover")
        if i + 1 < len(argv) and not argv[i + 1].startswith("--"):
            key = argv[i + 1]
            if key not in {s["key"] for s in SERVICES}:
                print(f"unknown service: {key}", file=sys.stderr)
                sys.exit(1)
            notify_one = (lambda _: None) if "--no-notify" in argv else default_notify
            res = ensure_login(key, notify=notify_one)
            print(json.dumps(res, ensure_ascii=False))
            sys.exit(0 if res["ok"] else 2)
    no_notify = "--no-notify" in argv

    out_path = "output/login_preflight_latest.json"
    if "--out" in argv:
        try:
            idx = argv.index("--out")
            if idx + 1 < len(argv):
                out_path = argv[idx + 1]
        except Exception:
            pass

    notify_func = default_notify
    if no_notify:
        notify_func = lambda _: None

    _, rc = run(
        dry_run=dry_run,
        do_recover=do_recover,
        notify=notify_func,
        out_path=out_path,
    )
    sys.exit(rc)


if __name__ == "__main__":
    main()
