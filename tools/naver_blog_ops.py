r"""네이버 블로그 공통 create/update/delete 래퍼 (구글 blogger_ops_adapter 와 같은 시그니처).

기본 dry_run=True — 브라우저·네트워크 0회. 실제 실행은 호출자가 dry_run=False 를 명시할 때만.
- delete/update: confirm_title 이 글 제목과 '정확히 일치'해야 진행(부분 일치 불가).
- create: 발행 결과를 verify_post_result 로 검증해 url:null(rc=0 인데 주소 없음)을 실패로 돌린다.
기존 naver_blog_poster 의 로그인 프로필·셀렉터·삭제 로직을 그대로 쓴다(재작성 없음).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / "Test" / "blog_ops"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import naver_blog_poster as nbp  # noqa: E402
from naver_post_verify import verify_post_result  # noqa: E402

BLOG_ID = "ohjooyoul"
# shortcut: 수정 화면 주소는 네이버 관례 형식을 가정, 변경되면 실화면 확인 후 갱신
EDIT_URL = "https://blog.naver.com/PostUpdateForm.naver?blogId={blog}&logNo={log_no}"


def _log_no(post_id) -> str:
    v = nbp.parse_log_no(str(post_id or ""))
    if not v or not re.fullmatch(r"\d{6,}", str(v)):
        raise ValueError("post_id 는 logNo(숫자 6자리 이상) 또는 글 주소여야 함")
    return str(v)


def _guard_title(confirm_title: str) -> str:
    t = str(confirm_title or "")
    if not t.strip() or t != t.strip():
        raise ValueError("confirm_title 이 비었거나 앞뒤 공백 포함 — 차단")
    return t


def _load(spec) -> dict:
    post = nbp.load_post(Path(spec)) if isinstance(spec, (str, Path)) else dict(spec)
    post.setdefault("mode", "")
    post.setdefault("category", "")
    post.setdefault("tags", [])
    post.setdefault("images", [])
    post.setdefault("category_no", "")
    post.setdefault("base_dir", ".")
    errs = nbp.validate_post(post)
    if errs:
        raise ValueError(f"원고 오류: {errs}")
    return post


def _session(profile=None, headless=True):
    """(playwright ctx manager, ctx, page) 대신 테스트에서 갈아끼울 수 있는 진입점."""
    prof = nbp.find_profile(profile)
    if prof is None:
        raise RuntimeError("profile_not_found: 네이버 로그인 프로필 없음")
    return prof


def create(spec, dry_run: bool = True, *, profile=None, headless: bool = True, runner=None, mode: str = "draft") -> dict:
    post = _load(spec)
    plan = {"action": "create", "title": post["title"], "dry_run": dry_run, "mode": mode}
    if dry_run:
        return {**plan, "ok": True}
    if runner is None:
        prof = _session(profile)
        with nbp._sync_playwright()() as pw:
            rep = nbp.run_one(pw, prof, post, "publish" if mode == "live" else "draft", headless)
    else:
        rep = runner(post)
    if mode != "live":  # 임시저장은 공개 url 이 없다
        return {**plan, "ok": bool(rep.get("ok")), "status": rep.get("status"), "no_url_ok": True}
    verdict = verify_post_result({"url": rep.get("url"), "title": post["title"],
                                  "rc": 0 if rep.get("ok") else 1})
    return {**plan, "ok": verdict["ok"], "reason": verdict["reason"], "url": verdict.get("url"),
            "status": rep.get("status")}


def _with_page(profile, headless, fn):
    prof = _session(profile)
    with nbp._sync_playwright()() as pw:
        ctx = None
        try:
            ctx, _ = nbp.launch(pw, prof, headless)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            return fn(page)
        except nbp.NeedsLogin as e:  # 재시도 없이 종료
            return {"ok": False, "status": "needs_login", "error": str(e)}
        finally:
            if ctx is not None:
                try:
                    ctx.close()
                except Exception:  # noqa: BLE001
                    pass


def delete(post_id, confirm_title: str, dry_run: bool = True, *, blog_id: str = BLOG_ID,
           profile=None, headless: bool = True, page_fn=None) -> dict:
    no, title = _log_no(post_id), _guard_title(confirm_title)
    plan = {"action": "delete", "post_id": no, "dry_run": dry_run}
    if dry_run:
        return {**plan, "ok": True}

    def go(page):
        loc = nbp.delete_posts(page, blog_id, [no], dry=True, expect_title=title)
        it = loc["items"][0] if loc["items"] else {}
        if it.get("status") == "already_gone":
            return {"ok": True, "status": "already_gone"}
        if it.get("status") != "located" or str(it.get("title", "")).strip() != title:
            return {"ok": False, "status": "title_mismatch", "found_title": it.get("title", "")}
        out = nbp.delete_posts(page, blog_id, [no], dry=False, expect_title=title)
        return {"ok": out["ok"], "status": out["items"][0]["status"]}

    res = (page_fn or (lambda f: _with_page(profile, headless, f)))(go)
    return {**plan, **res}


def update(post_id, spec, confirm_title: str, dry_run: bool = True, *, blog_id: str = BLOG_ID,
           profile=None, headless: bool = True, page_fn=None, mode: str = "draft") -> dict:
    no, title = _log_no(post_id), _guard_title(confirm_title)
    post = _load(spec)
    plan = {"action": "update", "post_id": no, "title": post["title"], "dry_run": dry_run, "mode": mode}
    if dry_run:
        return {**plan, "ok": True}

    def go(page):
        page.goto(EDIT_URL.format(blog=blog_id, log_no=no), wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
        nbp.check_login(page)
        fr = nbp.editor_frame(page)
        if fr is None:
            raise nbp.PostError("수정 에디터를 찾지 못함")
        nbp.close_popups(fr)
        t_el = nbp.first_visible(fr, nbp.SEL["title"], timeout=10.0)
        cur = (t_el.inner_text() if t_el is not None else "").strip()
        if cur != title:                       # 정확 일치 가드 — 다른 글 덮어쓰기 방지
            return {"ok": False, "status": "title_mismatch", "found_title": cur}
        body = nbp.first_visible(fr, nbp.SEL["body"], timeout=10.0)
        if body is None:
            raise nbp.PostError("본문 칸을 찾지 못함")
        body.click()
        page.keyboard.press("Control+A")
        page.keyboard.press("Delete")
        for kind, val in nbp.build_blocks(post):
            if kind == "text":
                nbp.type_text(page, val)
                page.keyboard.press("Enter")
            elif kind == "link":
                nbp.insert_link(page, fr, val)
            else:
                nbp.insert_image(page, fr, Path(val))
        if mode != "live":  # draft: 공개 함수 절대 호출 금지 — 임시저장만
            nbp.save_draft(page, fr)
            return {"ok": True, "status": "draft_saved", "no_url_ok": True}
        rep = nbp.publish(page, fr, post, attempts=1)
        return {"ok": bool(rep.get("url")), "status": "updated" if rep.get("url") else "publish_unconfirmed",
                "url": rep.get("url")}

    res = (page_fn or (lambda f: _with_page(profile, headless, f)))(go)
    return {**plan, **res}
