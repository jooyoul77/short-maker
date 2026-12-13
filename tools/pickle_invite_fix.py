"""#278 마감 보정: 네이버 글 카테고리 14→7 이동, 블로거 글 라벨 추가. 본문은 건드리지 않는다."""
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as n  # noqa: E402

LOGNO = "224514742702"
NAVER_EDIT = (f"https://blog.naver.com/ohjooyoul/PostEditForm.naver?blogId=ohjooyoul&logNo={LOGNO}"
              "&categoryNo=14&parentCategoryNo=14")
BLOGGER_EDIT = "https://www.blogger.com/blog/post/edit/6289148162936921205/51041760736728519"
REPORT = Path(r"G:\내 드라이브\shorts-queue\rendered\pickle_invite_fix_report.json")
LABEL = "AI·자동화"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")


def naver(ctx, page):
    page.goto(f"https://blog.naver.com/ohjooyoul/{LOGNO}", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(5000)
    n.check_login(page)
    pv = next((f for f in page.frames if "PostView" in f.url), None)
    if pv is None:
        return {"status": "failed", "error": "PostView 없음"}
    before = set(ctx.pages)
    pv.evaluate("document.querySelector('a._modifyPost').click()")
    page.wait_for_timeout(4000)
    page.wait_for_timeout(6000)
    new = [q for q in ctx.pages if q not in before]
    page = new[0] if new else page
    fr = n.editor_frame(page)
    if fr is None:
        return {"status": "failed", "error": "편집기 없음"}
    n.close_popups(fr)
    page.on("dialog", lambda d: d.accept())
    btn = n.first_visible(fr, n.SEL["publish_btn"], timeout=8)
    if btn is None:
        return {"status": "failed", "error": "발행/수정 버튼 없음"}
    btn.click()
    page.wait_for_timeout(1500)
    ok = False
    dd = n.first_visible(fr, ["button[class*='selectbox_button']", "button[aria-label*='카테고리']"], timeout=4)
    for _ in range(2):
        if dd is None:
            break
        dd.click()
        page.wait_for_timeout(800)
        opt = None
        for _s in range(15):
            opt = n.first_visible(fr, ["label:has([data-testid='categoryItemText_7'])",
                                       "[data-testid='categoryItemText_7']"], timeout=1)
            if opt:
                break
            page.mouse.move(1100, 200)
            page.mouse.wheel(0, 120)
            page.wait_for_timeout(400)
        if opt:
            opt.click()
            page.wait_for_timeout(800)
        if "나의 관심정보" in (dd.inner_text() or ""):
            ok = True
            break
    if not ok:
        return {"status": "category_not_selected"}
    confirm = n.first_visible(fr, ["button[class*='confirm_btn']", "div[class*='layer_btn'] button:has-text('발행')",
                                   "div[class*='layer_btn'] button:has-text('수정')",
                                   "div[class*='layer_popup'] button:has-text('발행')"], timeout=8)
    if confirm is None:
        return {"status": "failed", "error": "확인 버튼 없음"}
    confirm.click()
    page.wait_for_timeout(8000)
    return {"status": "clicked"}


def blogger(page):
    page.goto(BLOGGER_EDIT, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(5000)
    if "accounts.google.com" in page.url:
        return {"status": "blogger_needs_login"}
    for _ in range(2):
        lab = page.query_selector('textarea[aria-label="쉼표로 라벨을 구분하세요."]')
        if not lab:
            try:
                page.locator('text=라벨:visible').first.click(timeout=5000)
                page.wait_for_timeout(1000)
            except Exception:
                pass
            lab = page.query_selector('input[aria-label="쉼표로 라벨을 구분하세요."]')
        if lab:
            lab.fill(LABEL)
            lab.press("Enter")
            page.wait_for_timeout(800)
            try:
                page.locator('[aria-label="업데이트"]:visible, button:has-text("업데이트"):visible').first.click(timeout=8000)
                page.wait_for_timeout(6000)
                return {"status": "clicked"}
            except Exception:
                pass
    return {"status": "blogger_label_failed"}


def main():
    from playwright.sync_api import sync_playwright
    rep = {}
    with sync_playwright() as pw:
        ctx, _ = n.launch(pw, n.find_profile(), False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            try:
                rep["naver"] = naver(ctx, page)
            except n.NeedsLogin:
                rep["naver"] = {"status": "blocked_login"}
            except Exception as e:
                rep["naver"] = {"status": "failed", "error": type(e).__name__}
            try:
                rep["blogger"] = blogger(page)
            except Exception as e:
                rep["blogger"] = {"status": "blogger_label_failed", "error": type(e).__name__}
        finally:
            ctx.close()
    # 검증
    try:
        t7 = get("https://blog.naver.com/PostTitleListAsync.naver?blogId=ohjooyoul&categoryNo=7&countPerPage=10")
        t14 = get("https://blog.naver.com/PostTitleListAsync.naver?blogId=ohjooyoul&categoryNo=14&countPerPage=10")
        rss = get("https://rss.blog.naver.com/ohjooyoul.xml")
        rep["naver"]["verify"] = {"in_cat7": LOGNO in t7, "not_in_cat14": LOGNO not in t14,
                                  "rss_count": rss.count(LOGNO)}
    except Exception as e:
        rep.setdefault("naver", {})["verify_error"] = type(e).__name__
    try:
        j = json.loads(get("https://infra-tech-kr.blogspot.com/feeds/posts/default?alt=json&max-results=1"))
        e = j["feed"]["entry"][0]
        rep["blogger"]["verify"] = {"title": e["title"]["$t"],
                                    "labels": [c["term"] for c in e.get("category", [])]}
    except Exception as e:
        rep.setdefault("blogger", {})["verify_error"] = type(e).__name__
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
