import argparse
import json
import sys

CONFIRM_WORDS = ("삭제", "발행", "공개", "게시", "승인", "결제")

def needs_login(url):
    return "nidlogin" in url or "accounts.google.com" in url

def pick_page(pages, substr):
    for p in pages:
        if substr in p.url:
            return p
    return None

def click_text(page, text, user_ok=False):
    if any(word in text for word in CONFIRM_WORDS) and not user_ok:
        return {"ok": False, "reason": "need_user_ok"}
    loc = page.get_by_text(text, exact=True)
    if loc.count() == 0:
        return {"ok": False, "reason": "not_found"}
    loc.first.click()
    return {"ok": True}

def save_blog_draft(page, title, body):
    if needs_login(page.url):
        return {"ok": False, "reason": "needs_login"}
    
    target = page.frame(name="mainFrame") if hasattr(page, "frame") and page.frame(name="mainFrame") else page
    if target is None:
        target = page

    title_sel = ".se-documentTitle .se-text-paragraph"
    t_loc = target.locator(title_sel)
    if t_loc.count() == 0:
        return {"ok": False, "reason": "no_title_field"}
    
    t_first = t_loc.first
    t_first.click()
    page.keyboard.insert_text(title)

    body_sel = ".se-component.se-text .se-text-paragraph"
    b_loc = target.locator(body_sel)
    if b_loc.count() == 0:
        return {"ok": False, "reason": "no_body_field"}
    
    b_first = b_loc.first
    b_first.click()
    page.keyboard.insert_text(body)

    save_res = click_text(target, "저장")
    if not save_res["ok"]:
        return save_res

    if hasattr(page, "wait_for_timeout"):
        page.wait_for_timeout(2500)

    return {"ok": True}

def connect(port=9333):
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
    return pw, browser

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9333)
    parser.add_argument("--title", type=str, default="테스트 제목")
    parser.add_argument("--body", type=str, default="테스트 본문")
    args = parser.parse_args()

    pw, browser = connect(args.port)
    try:
        contexts = browser.contexts
        pages = []
        for ctx in contexts:
            pages.extend(ctx.pages)
        
        page = pick_page(pages, "Redirect=Write") or pick_page(pages, "PostWriteForm")
        if not page:
            if contexts:
                page = contexts[0].new_page()
            else:
                ctx = browser.new_context()
                page = ctx.new_page()
            page.goto("https://blog.naver.com/ohjooyoul?Redirect=Write")
            page.wait_for_timeout(6000)

        result = save_blog_draft(page, args.title, args.body)
        print(json.dumps(result, ensure_ascii=False))
        if not result.get("ok"):
            return 2
        return 0
    finally:
        browser.close()
        pw.stop()


def clip_rows(page):
    rows_loc = page.locator("tbody tr")
    count = rows_loc.count()
    result = []
    statuses = {"초안", "공개", "비공개", "게시중"}
    for i in range(count):
        row_loc = rows_loc.nth(i)
        text = row_loc.inner_text()
        lines = text.split("\n")
        title = ""
        status = "?"
        for idx, line in enumerate(lines):
            line_s = line.strip()
            if line_s.startswith("0:") and len(line_s) <= 8:
                if idx + 1 < len(lines):
                    title = lines[idx + 1].strip()
            if line_s in statuses:
                status = line_s
        result.append({"i": i, "title": title, "status": status})
    return result


def delete_draft_clips(page, user_ok=False, limit=50):
    if not user_ok:
        return {"deleted": [], "stopped": "need_user_ok"}
    deleted = []
    count_loop = 0
    while count_loop < limit:
        rows = clip_rows(page)
        if not rows:
            return {"deleted": deleted, "stopped": "no_rows"}
        if rows[0]["status"] != "초안":
            return {"deleted": deleted, "stopped": "first_not_draft"}
        
        page.locator("tbody tr").nth(0).locator("input[type=checkbox]").first.click(force=True)
        page.wait_for_timeout(600)
        
        page.get_by_text("삭제", exact=True).first.click()
        page.wait_for_timeout(800)
        
        if page.locator("text=클립을 삭제할까요").count() == 0:
            return {"deleted": deleted, "stopped": "select_failed"}
            
        page.get_by_text("삭제", exact=True).last.click()
        
        removed = False
        for _ in range(10):
            page.wait_for_timeout(1000)
            new_rows = clip_rows(page)
            if len(new_rows) < len(rows):
                removed = True
                break
                
        if not removed:
            return {"deleted": deleted, "stopped": "row_not_removed"}
            
        deleted.append(rows[0]["title"])
        count_loop += 1
        
    return {"deleted": deleted, "stopped": "limit"}


def attach_blog_image(page, path):
    if needs_login(page.url):
        return {"ok": False, "reason": "needs_login"}
    fr = page.frame(name="mainFrame") or page
    btn = fr.locator("button.se-image-toolbar-button")
    if btn.count() == 0:
        return {"ok": False, "reason": "no_photo_button"}
    with page.expect_file_chooser() as fc:
        btn.first.click()
    fc.value.set_files(path)
    page.wait_for_timeout(3000)
    return {"ok": True, "reason": "ok"}


def publish_blog(page, user_ok=False):
    if not user_ok:
        return {"ok": False, "reason": "need_user_ok"}
    if needs_login(page.url):
        return {"ok": False, "reason": "needs_login"}
    fr = page.frame(name="mainFrame") or page
    fr.locator("button[class*=publish_btn]").first.click()
    page.wait_for_timeout(1500)
    c = fr.locator("button[class*=confirm_btn]")
    if c.count() == 0:
        return {"ok": False, "reason": "no_confirm_button"}
    c.first.click()
    page.wait_for_timeout(4000)
    return {"ok": True, "reason": "ok"}


def delete_test_blog_drafts(page, user_ok=False, prefix="[TEST]", limit=20):
    if not user_ok:
        return {"deleted": [], "stopped": "need_user_ok"}
    if needs_login(page.url):
        return {"deleted": [], "stopped": "needs_login"}

    page.on("dialog", lambda d: d.accept())
    fr = page.frame(name="mainFrame") or page

    if fr.locator("li:has(button[class*=delete_button])").count() == 0:  # 이미 열려 있으면 다시 누르지 않는다
        fr.locator("[class*=save_count_btn]").first.click()
    page.wait_for_timeout(1000)

    deleted = []
    while len(deleted) < limit:
        items = fr.locator("li:has(button[class*=delete_button])")
        texts = items.all_inner_texts()
        
        i = -1
        for idx, t in enumerate(texts):
            first_line = t.split("\n")[0] if t else ""
            if first_line.startswith(prefix):
                i = idx
                break

        if i == -1:
            return {"deleted": deleted, "stopped": "no_more_test"}

        it = items.nth(i)
        it.hover()
        
        prev_count = items.count()
        it.locator("button[class*=delete_button]").click()
        
        removed = False
        for _ in range(8):
            page.wait_for_timeout(1000)
            if items.count() < prev_count:
                removed = True
                break

        if not removed:
            return {"deleted": deleted, "stopped": "not_removed"}

        title = texts[i].split("\n")[0] if texts[i] else ""
        deleted.append(title)

    return {"deleted": deleted, "stopped": "limit"}


if __name__ == "__main__":
    raise SystemExit(main())
