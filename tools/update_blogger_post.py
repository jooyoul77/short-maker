r"""구글 블로거 기존 글 수정 — postId 편집 화면을 열어 제목·본문(HTML)·라벨을 바꾼다. 새 글을 만들지 않는다.

기본은 dry-run(계획만 출력, 브라우저·네트워크 0회). 실제 수정은 `--apply --confirm <postId>` 둘 다 있어야 한다.
로그인 풀림은 재시도 없이 needs_login(종료 2). 장부의 다른 블로거 글과 제목이 겹치면(자기 자신 제외) 막는다.

사용:
    python tools\update_blogger_post.py --post-id 123456789012 --title-file t.txt --html-file b.html
    python tools\update_blogger_post.py --post-id 123456789012 --title-file t.txt --html-file b.html --apply --confirm 123456789012
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from blog_auto import config, dedup, ledger  # noqa: E402

_POST_ID = re.compile(r"^\d{6,}$")


def edit_url(post_id: str) -> str:
    return f"https://www.blogger.com/blog/post/edit/{config.BLOGGER_ID}/{post_id}"


def plan(post_id: str, title: str, html_body: str, *, rows: list[dict] | None = None) -> dict:
    """검증 + 계획. -> {ok, error, post_id, edit_url, title, html_chars}"""
    pid = str(post_id or "").strip()
    if not _POST_ID.match(pid):
        return {"ok": False, "error": "postId 는 숫자 6자리 이상"}
    if not title.strip() or "<" not in html_body:
        return {"ok": False, "error": "제목이 비었거나 본문이 HTML 이 아님"}
    pool = rows if rows is not None else [
        {"title": r.get("title", ""), "url": r.get("url", "")}
        for r in ledger.read() if str(r.get("slot", "")).startswith("blogger")
    ]
    d = dedup.would_duplicate(title, pool, exclude_url=pid)
    if d["dup"]:
        return {"ok": False, "error": f"다른 글과 {d['by']} 중복: {d.get('url', '')}"}
    return {"ok": True, "error": "", "post_id": pid, "edit_url": edit_url(pid), "title": title.strip(), "html_chars": len(html_body)}


def _drive_update(page, post_id: str, title: str, html_body: str, label: str = "", allow_publish: bool = True) -> dict:
    """기존 글 편집 화면에서 제목·본문 교체 후 '업데이트'. publish_blogger 의 HTML 보기 전환 헬퍼를 재사용."""
    from blog_auto.publish_blogger import _cm_ready, is_login_screen

    page.goto(edit_url(post_id), wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)
    if is_login_screen(page.url, page.inner_text("body") if page.query_selector("body") else ""):
        return {"state": "needs_login", "url": page.url, "error": ""}
    t = page.query_selector('input[aria-label="제목"]')
    if not t:
        return {"state": "failed", "url": page.url, "error": "제목 입력칸 없음(postId 확인)"}
    t.fill(title)
    page.wait_for_timeout(2000)
    if not _cm_ready(page):
        try:
            page.locator('[aria-label="보기 전환"]:visible').first.click(timeout=5000)
            page.locator('[role=option]:has-text("HTML 보기"):visible').first.click(timeout=4000)
        except Exception:
            page.keyboard.press("Escape")
    if not _cm_ready(page):
        return {"state": "failed", "url": page.url, "error": "HTML 보기 전환 실패"}
    ok = page.evaluate(
        "(h)=>{const c=document.querySelector('.CodeMirror');if(c&&c.CodeMirror){c.CodeMirror.setValue(h);return true}return false}",
        html_body)
    if not ok:
        return {"state": "failed", "url": page.url, "error": "HTML 편집칸 없음"}
    if label:
        lab = page.query_selector('input[aria-label="쉼표로 라벨을 구분하세요."]')
        if lab:
            try:
                lab.fill(label)
                lab.press("Enter")
            except Exception:
                pass
    if not allow_publish:                # 초안 안전모드: 게시·업데이트 버튼을 누르지 않고 자동저장만 기다린다
        page.wait_for_timeout(6000)
        return {"state": "updated", "url": page.url, "error": "", "draft": True}
    for name in ("업데이트", "게시"):     # 이미 올라간 글은 '업데이트', 초안 상태면 '게시'
        try:
            page.locator(f'[aria-label="{name}"]:visible').first.click(timeout=6000)
            page.wait_for_timeout(6000)
            return {"state": "updated", "url": page.url, "error": ""}
        except Exception:
            continue
    return {"state": "failed", "url": page.url, "error": "업데이트 버튼 없음"}


def _real_driver(post_id: str, title: str, html_body: str, label: str, allow_publish: bool = True) -> dict:
    import naver_blog_poster as nb

    sp = nb._sync_playwright()
    prof = nb.find_profile(None)
    if not prof:
        return {"state": "failed", "url": "", "error": "크롬 프로필 없음"}
    with sp() as pw:
        ctx, _ = nb.launch(pw, prof, False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            return _drive_update(page, post_id, title, html_body, label, allow_publish)
        finally:
            ctx.close()


def update_post(post_id: str, title: str, html_body: str, *, apply: bool = False, confirm: str = "", label: str = "",
                driver=None, rows: list[dict] | None = None) -> dict:
    """기본 dry-run. apply 는 confirm==postId 일 때만 driver 를 부른다(재시도 0회)."""
    p = plan(post_id, title, html_body, rows=rows)
    if not p["ok"]:
        return {"state": "failed", "error": p["error"], "dry_run": not apply}
    if not apply:
        return {"state": "dry_run", "dry_run": True, **p}
    if str(confirm).strip() != p["post_id"]:
        return {"state": "failed", "error": "--confirm <postId> 가 postId 와 달라 수정하지 않음", "dry_run": False}
    r = (driver or _real_driver)(p["post_id"], p["title"], html_body, label)
    if r.get("state") == "needs_login":
        return {"state": "needs_login", "error": "", "dry_run": False, "url": r.get("url", "")}
    return {**r, "dry_run": False, "post_id": p["post_id"]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-id", required=True)
    ap.add_argument("--title-file", required=True)
    ap.add_argument("--html-file", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--dry-run", action="store_true", help="기본값. 명시용(--apply 와 같이 주면 dry-run 우선)")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--confirm", default="")
    ap.add_argument("--report", default="")
    a = ap.parse_args(argv)
    miss = dedup.missing_files([a.title_file, a.html_file])
    if miss:
        print(json.dumps({"state": "failed", "error": "입력 파일 없음: " + ", ".join(miss)}, ensure_ascii=False))
        return 2
    title = Path(a.title_file).read_text(encoding="utf-8-sig").strip()
    html = Path(a.html_file).read_text(encoding="utf-8-sig")
    res = update_post(a.post_id, title, html, apply=a.apply and not a.dry_run, confirm=a.confirm, label=a.label)
    out = json.dumps(res, ensure_ascii=False)
    print(out)
    if a.report:
        p = Path(a.report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(out, encoding="utf-8")
    return 0 if res.get("state") in ("dry_run", "updated") else 2


if __name__ == "__main__":
    raise SystemExit(main())
