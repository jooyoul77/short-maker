"""사고 글 회수·관리. 기본은 전부 읽기 전용. 비공개 전환은 `--apply --confirm <logNo>` 를 줄 때만(주열님 컨펌 후 1명령).

  python -m blog_auto.retract --status <url|logNo>                    # 공개/비공개/삭제 여부만 확인(읽기 전용)
  python -m blog_auto.retract --plan   <url|logNo> --reason "가짜 이미지"  # 무엇이 바뀔지만 출력(아무것도 안 바꿈)
  python -m blog_auto.retract --apply  <url|logNo> --reason "..." --confirm <logNo>   # 비공개 전환 + ledger/status 동기화

삭제는 이 모듈에 없다(복구 불가 → 사람이 한다). 전환 후 `--status` 로 비공개를 재확인하지 못하면 ledger/status 를 건드리지 않는다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime

from . import config, ledger

UA = {"User-Agent": "Mozilla/5.0"}
LOGNO = re.compile(r"(\d{9,})")
STATE_PUBLIC, STATE_PRIVATE, STATE_DELETED, STATE_UNKNOWN = "public", "private", "deleted", "unknown"


def log_no(s: str) -> str:
    m = LOGNO.findall(str(s))
    if not m:
        raise ValueError(f"logNo 를 못 찾음: {s}")
    return m[-1]


def post_url(no: str) -> str:
    return f"https://blog.naver.com/{config.NAVER_BLOG_ID}/{no}"


def _get(url: str, opener=urllib.request.urlopen) -> tuple[int, str]:
    try:
        with opener(urllib.request.Request(url, headers=UA), timeout=20) as r:
            return int(getattr(r, "status", 200)), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def classify(page_status: int, page_html: str, rss_xml: str, no: str) -> dict:
    """공개 페이지·RSS 두 증거로 판정. RSS 는 공개 글만 싣는다."""
    in_rss = bool(rss_xml) and no in rss_xml
    gone = page_status in (404, 410) or any(k in page_html for k in ("삭제되었거나 존재하지 않는", "존재하지 않는 포스트", "삭제된 포스트"))
    locked = any(k in page_html for k in ("비공개 포스트", "비공개 글입니다", "이 글은 비공개", "권한이 없"))
    title = (re.findall(r"<title>([^<]{0,120})", page_html) or [""])[0].replace(" : 네이버 블로그", "").strip()
    if gone:
        st = STATE_DELETED
    elif locked and not in_rss:
        st = STATE_PRIVATE
    elif page_status == 200 and title and in_rss:
        st = STATE_PUBLIC
    elif page_status == 200 and title and not locked:
        st = STATE_PUBLIC if in_rss or not rss_xml else STATE_UNKNOWN
    else:
        st = STATE_UNKNOWN
    return {"logNo": no, "state": st, "http": page_status, "in_rss": in_rss, "title": title, "checked_at": config.now_kst().strftime("%Y-%m-%d %H:%M:%S")}


def status(target: str, opener=urllib.request.urlopen) -> dict:
    """읽기 전용 GET 두 번(글 페이지·RSS). 로그인·쓰기 없음."""
    no = log_no(target)
    code, html = _get(f"https://blog.naver.com/PostView.naver?blogId={config.NAVER_BLOG_ID}&logNo={no}", opener)
    _, rss = _get(config.NAVER_RSS, opener)
    return classify(code, html, rss, no)


def find_rows(no: str, rows: list[dict] | None = None) -> list[dict]:
    rows = ledger.read() if rows is None else rows
    return [r for r in rows if no in str(r.get("url", ""))]


def plan(target: str, reason: str, *, rows=None, st=None) -> dict:
    no = log_no(target)
    return {"logNo": no, "current": st or status(no), "ledger_rows": find_rows(no, rows),
            "will": ["네이버 글 공개설정 → 비공개", f"ledger.jsonl 에 state=retracted 행 추가(사유: {reason or '미기재'})",
                     "status.json 의 해당 슬롯 entry 에 retracted 표식 + open_errors 에 retracted_post 기록", "published.md 해당 행에 ' (회수)' 표기"],
            "will_not": ["삭제", "본문 수정", "다른 글 변경"]}


def sync_state(no: str, reason: str, *, ledger_path=None, status_path=None, md_path=None, now: datetime | None = None) -> dict:
    """비공개 전환이 확인된 뒤에만 부른다. 멱등(이미 회수 행이 있으면 다시 안 쓴다)."""
    now = now or config.now_kst()
    lp = ledger_path or ledger.LEDGER
    rows = ledger.read(lp)
    src = (find_rows(no, rows) or [{}])[-1]
    done = any(r.get("state") == "retracted" and no in str(r.get("url", "")) for r in rows)
    if not done:
        ledger.append({"date": src.get("date") or now.strftime("%Y-%m-%d"), "slot": src.get("slot", ""), "state": "retracted",
                       "title": src.get("title", ""), "url": src.get("url") or post_url(no), "at": now.strftime("%H:%M"),
                       "reason": reason, "retracted_at": now.strftime("%Y-%m-%d %H:%M:%S")}, lp)
    sp = status_path or ledger.STATUS
    st = config.read_json(sp, None)
    touched = False
    if isinstance(st, dict):
        for slot, e in (st.get("slots") or {}).items():
            if isinstance(e, dict) and no in str(e.get("url", "")):
                e["retracted"] = {"at": now.strftime("%Y-%m-%d %H:%M:%S"), "reason": reason}
                touched = True
        oe = [x for x in st.get("open_errors", []) if x.get("code") != "retracted_post" or x.get("logNo") != no]
        oe.append({"code": "retracted_post", "logNo": no, "detail": reason, "at": now.strftime("%Y-%m-%d %H:%M")})
        st["open_errors"] = oe
        if (st.get("last_ok") or {}).get("slot") and touched:
            pass          # last_ok 는 이력이라 유지
        config.write_json(sp, st)
    mp = md_path or ledger.PUBLISHED_MD
    try:
        txt = mp.read_text(encoding="utf-8")
        out = "\n".join(l + " (회수)" if no in l and "(회수)" not in l else l for l in txt.split("\n"))
        mp.write_text(out, encoding="utf-8")
    except OSError:
        pass
    return {"ledger_added": not done, "status_touched": touched}


def switch_private(no: str, *, headless=True) -> dict:
    """Playwright 로 기존 글의 공개설정을 비공개로 바꾼다(미검증 선택자 — 반드시 직후 status 로 재확인한다).
    로그인 풀림이면 needs_login 으로 끝낸다(재시도 없음)."""
    from playwright.sync_api import sync_playwright
    import naver_blog_poster as nbp
    prof = nbp.find_profile(None)
    if not prof:
        return {"ok": False, "error_code": "needs_login", "error": "브라우저 프로필 없음"}
    with sync_playwright() as pw:
        ctx, _ = nbp.launch(pw, prof, headless)
        try:
            page = ctx.new_page()
            page.goto(f"https://blog.naver.com/{config.NAVER_BLOG_ID}/postwrite?logNo={no}", wait_until="domcontentloaded")
            if nbp.is_login_url(page.url):
                return {"ok": False, "error_code": "needs_login", "error": "로그인 필요"}
            fr = nbp.editor_frame(page)
            nbp.close_popups(fr)
            btn = nbp.first_visible(fr, nbp.SEL["publish_btn"])
            btn.click()                                     # 발행 설정 레이어만 연다
            for sel in ("label:has-text('비공개')", "span:has-text('비공개')"):
                try:
                    fr.locator(sel).first.click(timeout=4000)
                    break
                except Exception:
                    continue
            else:
                return {"ok": False, "error_code": "selector_missing", "error": "비공개 선택지 못 찾음"}
            fr.locator("button[class*='confirm_btn'], button:has-text('발행')").last.click()
            page.wait_for_timeout(2500)
            return {"ok": True}
        finally:
            ctx.close()


def apply(target: str, reason: str, confirm: str, *, switcher=None, checker=status, **sync_kw) -> dict:
    no = log_no(target)
    if str(confirm).strip() != no:
        return {"state": "refused", "error": f"--confirm 에 logNo({no}) 를 그대로 적어야 한다(주열님 컨펌 확인용)"}
    before = checker(no)
    if before["state"] in (STATE_PRIVATE, STATE_DELETED):
        sync = sync_state(no, reason, **sync_kw) if before["state"] == STATE_PRIVATE else {}
        return {"state": "already_" + before["state"], "before": before, "sync": sync}
    r = (switcher or switch_private)(no)
    if not r.get("ok"):
        return {"state": "switch_failed", "before": before, "error_code": r.get("error_code", ""), "error": r.get("error", "")}
    after = checker(no)
    if after["state"] != STATE_PRIVATE:
        return {"state": "unverified", "before": before, "after": after, "error": "전환 후에도 비공개로 확인되지 않아 ledger/status 를 바꾸지 않음"}
    return {"state": "retracted", "before": before, "after": after, "sync": sync_state(no, reason, **sync_kw)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--status")
    g.add_argument("--plan")
    g.add_argument("--apply")
    ap.add_argument("--reason", default="")
    ap.add_argument("--confirm", default="")
    a = ap.parse_args(argv)
    if a.status:
        out = status(a.status)
    elif a.plan:
        out = plan(a.plan, a.reason)
    else:
        out = apply(a.apply, a.reason, a.confirm)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if out.get("state") not in ("switch_failed", "unverified", "refused") else 1


if __name__ == "__main__":
    sys.exit(main())
