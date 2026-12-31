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

if __name__ == "__main__":
    raise SystemExit(main())
