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
    if str(post.get("mode") or "").strip().lower() == "live":  # live 는 update/create 의 mode 인자로만 판단. 원고 mode 검증 값 아님
        post["mode"] = ""
    post.setdefault("category", "")
    post.setdefault("tags", [])
    post.setdefault("images", [])
    post.setdefault("category_no", "")
    post.setdefault("base_dir", ".")
    errs = nbp.validate_post(post)
    if errs:
        raise ValueError(f"원고 오류: {errs}")
    return post


def make_test_spec(title: str, body: str = "", *, category_no=14, tags=None, image=None,
                   work_dir=None) -> dict:
    """[TEST] 수정 버튼용 QA 통과 spec — 본문·사진 1장·태그·카테고리를 항상 채운다(빈 spec QA 거부 재발 방지).
    image 가 없으면 work_dir(기본 rendered/_test_spec)에 1x1 PNG 를 만든다. mode=safe(쿠팡 링크 0 허용)."""
    import struct
    import zlib
    if not str(title).startswith(TEST_PREFIX):
        raise ValueError(f"제목은 {TEST_PREFIX} 로 시작해야 함")
    img = Path(image) if image else None
    if img is None:
        d = Path(work_dir) if work_dir else ROOT / "shorts-queue" / "rendered" / "_test_spec"
        d.mkdir(parents=True, exist_ok=True)
        img = d / "test_pixel.png"
        if not img.is_file():
            def chunk(t, data):
                c = struct.pack(">I", len(data)) + t + data
                return c + struct.pack(">I", zlib.crc32(t + data) & 0xFFFFFFFF)
            raw = zlib.compress(b"\x00\xff\xff\xff")
            img.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
                            + chunk(b"IDAT", raw) + chunk(b"IEND", b""))
    return {"title": title, "body": body or "테스트 수정 본문입니다. 확인 후 지울 글이에요.\n\n{{img:0}}",
            "images": [str(img)], "tags": list(tags or ["테스트"]), "category_no": category_no,
            "mode": "safe", "base_dir": str(img.parent)}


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
            try:
                nbp.save_draft(page, fr)
            except nbp.PostError:
                # 발행된 글의 수정 화면에는 '저장'(임시저장) 버튼이 없고 '발행'만 있다 — 재시도해도 같음
                return {"ok": False, "status": "no_draft_save_on_published",
                        "note": "발행글 수정은 mode=live 승인 필요(임시저장 불가)"}
            return {"ok": True, "status": "draft_saved", "no_url_ok": True}
        rep = nbp.publish(page, fr, post, attempts=1)
        return {"ok": bool(rep.get("url")), "status": "updated" if rep.get("url") else "publish_unconfirmed",
                "url": rep.get("url")}

    res = (page_fn or (lambda f: _with_page(profile, headless, f)))(go)
    return {**plan, **res}


# ───────────────────────── 임시저장(draft) 수정·삭제 ─────────────────────────
# logNo 가 없는 임시저장은 에디터 상단 '저장된 글' 패널에서 제목 정확 일치로만 찾는다.
TEST_PREFIX = "[TEST]"
PROTECTED_LOGNOS = frozenset({"224532948963", "224531945507"})  # 기존 발행글 — 절대 금지
# 실기 검증 2026-12-28: count_btn·panel·item·item_title·item_delete 확인. 삭제 confirm 은 DOM 셀렉터가 아니라
# 네이티브 JS confirm 대화상자("선택된 1개의 임시저장 글을 삭제하시겠습니까?") — page.once("dialog") 로 accept.
SELECTORS_VERIFIED = True
DRAFT_SEL = {
    "count_btn": ["button[class*='save_count_btn']"],
    "panel": ["div[class*='popup_content']", "ul[aria-label='임시저장된 글']"],
    "item": ["ul[aria-label='임시저장된 글'] > li"],
    "item_title": ["strong[class*='title']"],
    "item_delete": ["button#post_delete_button", "button[class*='delete_button']"],
    "confirm": ["button[class*='confirm']", ".se-popup-button-confirm",
                "button:has-text('확인')"],                                    # 불러오기 확인창용 후보(삭제는 네이티브 dialog)
}


def _guard_draft_title(expected_title: str, *, post_id=None) -> str:
    t = _guard_title(expected_title)
    if not t.startswith(TEST_PREFIX):
        raise ValueError(f"임시저장 수정·삭제는 {TEST_PREFIX} 제목만 허용 — 차단")
    if post_id and re.sub(r"\D", "", str(post_id)) in PROTECTED_LOGNOS:
        raise ValueError("보호된 기존 글(logNo) — 차단")
    if any(n in t for n in PROTECTED_LOGNOS):
        raise ValueError("보호된 기존 글 번호가 제목에 포함 — 차단")
    return t


def _open_draft_panel(page, fr):
    btn = nbp.first_visible(fr, DRAFT_SEL["count_btn"], timeout=8.0)
    if btn is None:
        raise nbp.PostError("'저장된 글' 버튼을 찾지 못함(추정 셀렉터)")
    btn.click()
    page.wait_for_timeout(1000)


def find_draft(page, fr, expected_title: str) -> dict:
    """저장된 글 패널에서 제목이 정확히 일치하는 항목을 찾는다. 0개·2개 이상이면 건드리지 않는다."""
    title = _guard_draft_title(expected_title)
    _open_draft_panel(page, fr)
    sel = ", ".join(DRAFT_SEL["item"])
    items = fr.locator(sel)
    found = []
    titles = []
    for i in range(items.count()):
        it = items.nth(i)
        try:
            txt = ""
            for ts in DRAFT_SEL["item_title"]:
                loc = it.locator(ts)
                if loc.count():
                    txt = (loc.first.inner_text() or "").strip()
                    if txt:
                        break
        except Exception:  # noqa: BLE001
            continue
        titles.append(txt)
        if txt == title:
            found.append(it)
    if not found:
        return {"status": "draft_not_found", "titles": titles}
    if len(found) > 1:
        return {"status": "draft_ambiguous", "count": len(found)}
    return {"status": "located", "item": found[0], "title": title}


def _draft_go_write(page, blog_id):
    page.goto(nbp.WRITE_URL, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(2500)
    nbp.check_login(page)
    fr = nbp.editor_frame(page)
    if fr is None:
        raise nbp.PostError("에디터를 찾지 못함")
    nbp.close_popups(fr)
    return fr


def draft_update(spec, expected_title: str, dry_run: bool = True, *, blog_id: str = BLOG_ID,
                 profile=None, headless: bool = True, page_fn=None) -> dict:
    title = _guard_draft_title(expected_title)
    post = _load(spec)
    if not str(post["title"]).startswith(TEST_PREFIX):
        raise ValueError(f"새 제목도 {TEST_PREFIX} 로 시작해야 함 — 차단")
    plan = {"action": "draft_update", "expected_title": title, "title": post["title"],
            "dry_run": dry_run, "selectors_verified": SELECTORS_VERIFIED}
    if dry_run:
        return {**plan, "ok": True}

    def go(page):
        fr = _draft_go_write(page, blog_id)
        hit = find_draft(page, fr, title)
        if hit["status"] != "located":
            return {"ok": False, **{k: v for k, v in hit.items() if k != "item"}}
        hit["item"].click()                                   # 항목 열기(불러오기)
        page.wait_for_timeout(2000)
        ok_btn = nbp.first_visible(fr, DRAFT_SEL["confirm"], timeout=3.0)  # '불러오시겠습니까' 확인창이 있으면
        if ok_btn is not None:
            ok_btn.click()
            page.wait_for_timeout(1500)
        nbp.close_popups(fr)
        t_el = nbp.first_visible(fr, nbp.SEL["title"], timeout=10.0)
        cur = (t_el.inner_text() if t_el is not None else "").strip()
        if cur != title:                                      # 열린 글 재확인 — 다른 글 덮어쓰기 방지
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
        nbp.save_draft(page, fr)                              # 공개 함수 호출 없음 — 임시저장만
        return {"ok": True, "status": "draft_saved", "no_url_ok": True}

    res = (page_fn or (lambda f: _with_page(profile, headless, f)))(go)
    return {**plan, **res}


def draft_delete(expected_title: str, dry_run: bool = True, *, blog_id: str = BLOG_ID,
                 profile=None, headless: bool = True, page_fn=None) -> dict:
    title = _guard_draft_title(expected_title)
    plan = {"action": "draft_delete", "expected_title": title, "dry_run": dry_run,
            "selectors_verified": SELECTORS_VERIFIED}
    if dry_run:
        return {**plan, "ok": True}

    def go(page):
        fr = _draft_go_write(page, blog_id)
        hit = find_draft(page, fr, title)
        if hit["status"] != "located":
            return {"ok": False, **{k: v for k, v in hit.items() if k != "item"}}
        hit["item"].hover()                                   # 삭제 버튼은 hover 후에만 보인다
        page.wait_for_timeout(300)
        btn = None
        for s_ in DRAFT_SEL["item_delete"]:
            loc = hit["item"].locator(s_)
            if loc.count():
                btn = loc.first
                break
        if btn is None:
            raise nbp.PostError("임시저장 삭제 아이콘을 찾지 못함")
        seen = {}

        def _on_dialog(d):                                    # 실기 확정 2026-12-28: DOM 이 아니라 네이티브 confirm
            seen["msg"] = d.message
            if d.type == "confirm" and "임시저장 글을 삭제" in d.message:
                d.accept()
            else:
                d.dismiss()
        page.once("dialog", _on_dialog)
        btn.click(force=True)
        page.wait_for_timeout(1500)
        if "msg" not in seen:
            raise nbp.PostError("삭제 확인창(네이티브 confirm)이 뜨지 않음")
        return {"ok": True, "status": "draft_deleted", "no_url_ok": True}

    res = (page_fn or (lambda f: _with_page(profile, headless, f)))(go)
    return {**plan, **res}


# ───────────────────────── 읽기 전용 DOM 덤프 (DRAFT_SEL 실기 검증용) ─────────────────────────
def dump_form(out_path=None, *, blog_id: str = BLOG_ID, profile=None, headless: bool = True,
              page_fn=None, max_chars: int = 6000) -> dict:
    """에디터를 열고 '저장된 글' 패널만 펼쳐 DRAFT_SEL 후보별 매치 수·outerHTML 을 덤프한다.
    쓰기·삭제·저장·클릭(패널 열기 제외) 0회. 글자 입력 없음."""
    import json

    def go(page):
        fr = _draft_go_write(page, blog_id)
        rep = {"selectors_verified": SELECTORS_VERIFIED, "keys": {}}
        try:
            _open_draft_panel(page, fr)
        except nbp.PostError as e:
            rep["panel_error"] = str(e)
        for key, sels in DRAFT_SEL.items():
            rows = []
            for s in sels:
                try:
                    loc = fr.locator(s)
                    n = loc.count()
                    html = loc.first.evaluate("e => e.outerHTML")[:max_chars] if n else ""
                except Exception as e:  # noqa: BLE001
                    n, html = -1, f"ERR {type(e).__name__}"
                rows.append({"selector": s, "count": n, "html": html})
            rep["keys"][key] = rows
        return {"ok": True, "status": "dumped", "report": rep}

    res = (page_fn or (lambda f: _with_page(profile, headless, f)))(go)
    if out_path and res.get("report") is not None:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(json.dumps(res["report"], ensure_ascii=False, indent=2), encoding="utf-8")
        res = {k: v for k, v in res.items() if k != "report"} | {"out": str(out_path)}
    return res


def main(argv=None) -> int:
    import argparse
    import json
    ap_ = argparse.ArgumentParser(description="네이버 블로그 임시저장 패널 읽기 전용 덤프")
    ap_.add_argument("--dump-form", action="store_true", help="저장된 글 패널 DOM/셀렉터 덤프(읽기 전용)")
    ap_.add_argument("--out", default=str(ROOT / "Test" / "naver_draft_dump.json"))
    ap_.add_argument("--show", action="store_true", help="브라우저 창 표시")
    a = ap_.parse_args(argv)
    if not a.dump_form:
        ap_.error("--dump-form 만 지원")
    res = dump_form(a.out, headless=not a.show)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
