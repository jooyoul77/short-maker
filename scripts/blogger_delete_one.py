"""블로거 글 1건 삭제(주열님 승인 #96270). 인자: post_id. 로그인 화면이면 중단."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import naver_blog_poster as nb
from blog_auto import config, publish_blogger as pb

pid = sys.argv[1]
sp = nb._sync_playwright()
prof = nb.find_profile(None)
with sp() as pw:
    ctx, _ = nb.launch(pw, prof, False)
    try:
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(f"https://www.blogger.com/blog/posts/{config.BLOGGER_ID}", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(5000)
        if pb.is_login_screen(page.url, page.inner_text("body")):
            print("needs_login"); sys.exit(2)
        row = page.locator(f'a[href*="{pid}"]').first
        if not row.count():
            print("row_not_found"); page.screenshot(path=str(config.OUT / "del_fail.png")); sys.exit(3)
        tr = page.locator(f'[role="listitem"]:has(a[href*="{pid}"])').first
        tr.hover()
        bb = tr.bounding_box()
        page.mouse.move(bb["x"] + bb["width"] - 114, bb["y"] + 32)
        page.wait_for_timeout(500)
        page.mouse.click(bb["x"] + bb["width"] - 114, bb["y"] + 32)
        page.wait_for_timeout(1500)
        print([t.strip() for t in page.locator('[role="dialog"], [role="alertdialog"]').all_inner_texts()])
        page.screenshot(path=str(config.OUT / "del_dialog.png"))
        page.locator('[role="alertdialog"] button:has-text("삭제"), [role="dialog"] button:has-text("삭제"), [role="dialog"] button:has-text("확인")').last.evaluate("e=>e.click()")
        page.wait_for_timeout(4000)
        print("deleted_click_done")
    finally:
        ctx.close()
