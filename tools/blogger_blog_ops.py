"""블로거 공통 create/update/delete 래퍼 (네이버 blog_ops 와 같은 시그니처).

spec: {"title": str, "html": str, "label": str(선택)}
기본 dry_run=True — 외부 변경 없음. 실제 실행은 dry_run=False 일 때만.
재사용: blog_auto.publish_blogger, tools.update_blogger_post.update_post.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from blog_auto import config  # noqa: E402

_POST_ID = re.compile(r"^\d{6,}$")


def _spec(spec: dict) -> tuple[str, str, str]:
    s = spec or {}
    return str(s.get("title", "")).strip(), str(s.get("html", "")), str(s.get("label", ""))


def create(spec: dict, dry_run: bool = True, *, driver=None, mode: str = "draft") -> dict:
    title, html_body, _ = _spec(spec)
    if not title or "<" not in html_body:
        return {"state": "failed", "error": "제목이 비었거나 본문이 HTML 이 아님", "dry_run": dry_run}
    if dry_run:
        return {"state": "dry_run", "dry_run": True, "title": title, "html_chars": len(html_body), "mode": mode}
    from blog_auto import publish_blogger as pb
    r = pb.publish(title, html_body, do_publish=(mode == "live"), driver=driver)
    return {**r, "dry_run": False, "mode": mode}


def update(post_id: str, spec: dict, confirm_title: str, dry_run: bool = True, *, driver=None, rows=None,
           mode: str = "live") -> dict:
    title, html_body, label = _spec(spec)
    if str(confirm_title or "").strip() != title:
        return {"state": "failed", "error": "confirm_title 이 새 제목과 다름", "dry_run": dry_run}
    from tools.update_blogger_post import _real_driver, update_post
    if mode == "draft" and driver is None:   # 초안은 게시 버튼을 절대 누르지 않는다
        driver = lambda pid, t, h, lb: _real_driver(pid, t, h, lb, allow_publish=False)  # noqa: E731
    elif mode == "live" and driver is None:  # 공개글 수정은 공식 API 우선(Chrome 잠금 대기 없음), 불가하면 화면 조작 폴백
        def driver(pid, t, h, lb):  # noqa: E306
            r = _api_update_driver(pid, t, h)
            return r if r is not None else _real_driver(pid, t, h, lb)
    return update_post(post_id, title, html_body, apply=not dry_run, confirm=str(post_id).strip(),
                       label=label, driver=driver, rows=rows)


def _api_update_driver(post_id: str, title: str, html_body: str) -> dict | None:
    """공개글 본문 수정 — 공식 Blogger API. 현재 제목이 spec 제목과 정확히 같을 때만(제목 변경 금지, 가드 유지).
    사용 불가·예외면 None → 화면 조작 폴백. 삭제 쪽 `_api_delete_driver` 와 같은 방식."""
    import os
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return None
    try:
        from tools import google_official_api as g
        svc, st = g._svc("blogger", None)
        if st:
            return None
        bid = str(config.BLOGGER_ID)
        cur = svc.posts().get(blogId=bid, postId=post_id).execute().get("title", "")
        res = g.blogger_update(bid, post_id, cur, title, html=html_body)
    except Exception as e:  # noqa: BLE001
        print(f"[blogger_update] API 폴백: {type(e).__name__}")
        return None
    if res.get("ok"):
        return {"state": "updated", "url": res.get("url") or f"https://www.blogger.com/blog/post/edit/{bid}/{post_id}",
                "error": "", "via": "api"}
    return {"state": "failed", "url": "", "error": str(res.get("reason") or res.get("status") or "api 차단"), "via": "api"}


def _title_matches(text: str, confirm_title: str) -> bool:
    """공백·줄바꿈 정규화 후 전체 또는 한 줄이 confirm_title 과 정확 일치/포함."""
    norm = lambda s: re.sub(r"\s+", " ", str(s or "")).strip()  # noqa: E731
    want = norm(confirm_title)
    if not want:
        return False
    if want in norm(text):
        return True
    return any(norm(ln) == want for ln in str(text or "").splitlines())


def _find_trash_btn(scope):
    """aria-label·data-tooltip·title·텍스트에 휴지통/삭제 가 든 요소(숨김 포함)."""
    for sel in ('[aria-label*="휴지통"]', '[data-tooltip*="휴지통"]', '[title*="휴지통"]',
                '[aria-label*="삭제"]', '[data-tooltip*="삭제"]', '[title*="삭제"]',
                ':text("휴지통으로 이동")', '[role=menuitem]:has-text("삭제")'):
        el = scope.query_selector(sel)
        if el:
            return el
    return None


def _drive_delete(page, post_id: str, confirm_title: str) -> dict:
    """글 목록에서 postId 행을 찾아 제목 정확 일치일 때만 삭제."""
    from blog_auto.publish_blogger import is_login_screen
    page.goto(f"https://www.blogger.com/blog/posts/{config.BLOGGER_ID}", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    if is_login_screen(page.url, page.inner_text("body") if page.query_selector("body") else ""):
        return {"state": "needs_login", "url": page.url, "error": ""}
    link = page.query_selector(f'a[href*="/edit/{config.BLOGGER_ID}/{post_id}"]')
    if not link:
        return {"state": "failed", "url": page.url, "error": "postId 글을 목록에서 못 찾음"}
    row = link.evaluate_handle("e=>e.closest('div[role=listitem],[role=row],li,tr')").as_element()
    # postId 는 이미 정확 일치한 행 — 제목은 링크·행 텍스트 정규화 후 판정(초안 라벨·공백 혼입 허용)
    if not (_title_matches(link.inner_text(), confirm_title)
            or (row is not None and _title_matches(row.inner_text(), confirm_title))):
        return {"state": "failed", "url": page.url, "error": "제목 불일치 — 삭제 안 함"}
    # 실측: 삭제 = '이 글을 휴지통으로 이동' (aria-label 또는 텍스트)
    if row is None:
        return {"state": "failed", "url": page.url, "error": "삭제 버튼 없음"}
    row.scroll_into_view_if_needed()
    row.hover()
    page.wait_for_timeout(300)
    btn = _find_trash_btn(row)
    if not btn:  # 옵션 더보기 메뉴 안에 있을 수 있음
        more = row.query_selector('[aria-label*="더보기"], [aria-label*="옵션"], [data-tooltip*="더보기"], [title*="더보기"]')
        if more:
            more.click(timeout=3000)
            page.wait_for_timeout(300)
            btn = _find_trash_btn(row) or _find_trash_btn(page)
    if not btn:
        return {"state": "failed", "url": page.url, "error": "삭제 버튼 없음"}
    btn.click(timeout=5000, force=True)
    page.wait_for_timeout(500)
    shot = Path(r"D:\shorts_preview\blogger_delete_dialog.png")
    try:
        shot.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(shot))
    except Exception as e:  # 스샷 실패는 삭제 흐름을 막지 않는다
        print(f"[blogger_delete] 스샷 실패: {type(e).__name__}")
    try:
        texts = [t.strip() for t in page.locator('button, [role="button"]').all_inner_texts()
                 if t.strip() and not re.fullmatch(r"[\ue000-\uf8ff\s]+", t)]
    except Exception:
        texts = []
    print(f"[blogger_delete] 버튼 목록: {texts}")
    name_re = re.compile(r"^\s*(휴지통으로 이동|글 삭제|삭제|확인|Move to trash|Delete|OK)\s*$")
    # 실측: 확인 버튼 = '글 삭제'(대화상자 '글을 삭제하시겠습니까?'). 보이는 버튼만, force 없음
    cand = page.locator('button, [role="button"]').filter(has_text=name_re)
    target = None
    for i in range(cand.count()):
        if cand.nth(i).is_visible():
            target = cand.nth(i)
    if target is None:
        return {"state": "failed", "url": page.url, "error": f"확인 버튼 없음: {texts}"}
    print(f"[blogger_delete] 클릭: {target.inner_text().strip()!r}")
    target.click(timeout=8000)
    page.wait_for_timeout(3000)
    page.goto(f"https://www.blogger.com/blog/posts/{config.BLOGGER_ID}", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(3000)
    if page.query_selector(f'a[href*="/edit/{config.BLOGGER_ID}/{post_id}"]'):
        return {"state": "failed", "url": page.url, "error": "클릭 후에도 글이 목록에 남음"}
    return {"state": "deleted", "url": page.url, "error": ""}


def _api_delete_driver(post_id: str, confirm_title: str) -> dict | None:
    """공식 Blogger API 우선(Chrome 프로필 충돌 TargetClosedError 회피). 사용 불가·예외면 None → Playwright 폴백.
    제목은 API 로 실제 글을 조회해 confirm_title 과 정확 일치할 때만 삭제한다."""
    import os
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return None   # 테스트가 실계정 API 를 건드리지 않게
    try:
        from tools import google_official_api as g
        svc, st = g._svc("blogger", None)
        if st:
            return None
        bid = str(config.BLOGGER_ID)
        cur = svc.posts().get(blogId=bid, postId=post_id).execute().get("title", "")
        res = g.blogger_delete(bid, post_id, cur, confirm_title)
    except Exception as e:  # noqa: BLE001
        print(f"[blogger_delete] API 폴백: {type(e).__name__}")
        return None
    if res.get("ok"):
        return {"state": "deleted", "url": "", "error": "", "via": "api"}
    return {"state": "failed", "url": "", "error": str(res.get("reason") or res.get("status") or "api 차단"), "via": "api"}


def _real_delete_driver(post_id: str, confirm_title: str) -> dict:
    r = _api_delete_driver(post_id, confirm_title)
    if r is not None:
        return r
    import naver_blog_poster as nb
    sp = nb._sync_playwright()
    prof = nb.find_profile(None)
    if not prof:
        return {"state": "failed", "url": "", "error": "크롬 프로필 없음"}
    with sp() as pw:
        ctx, _ = nb.launch(pw, prof, False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            return _drive_delete(page, post_id, confirm_title)
        finally:
            ctx.close()


def delete(post_id: str, confirm_title: str, dry_run: bool = True, *, driver=None) -> dict:
    pid = str(post_id or "").strip()
    if not _POST_ID.match(pid):
        return {"state": "failed", "error": "postId 는 숫자 6자리 이상", "dry_run": dry_run}
    if not str(confirm_title or "").strip():
        return {"state": "failed", "error": "confirm_title 필요", "dry_run": dry_run}
    if dry_run:
        return {"state": "dry_run", "dry_run": True, "post_id": pid, "confirm_title": confirm_title}
    try:
        r = (driver or _real_delete_driver)(pid, confirm_title)
    except Exception as e:  # 재시도 0회
        r = {"state": "failed", "url": "", "error": type(e).__name__}
    if r.get("state") == "needs_login":
        return {"state": "needs_login", "error": "", "dry_run": False, "url": r.get("url", "")}
    return {**r, "dry_run": False, "post_id": pid}
