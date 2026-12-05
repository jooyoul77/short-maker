"""네이버 블로그 대문(타이틀) 배너 적용 (Phase 65, 작업 지시서 #58).

관리 → 꾸미기 설정 → 세부 디자인 설정(리모콘) → 타이틀 → 디자인 '직접등록' → 파일 등록 → 적용.
사용:
  python tools/naver_blog_banner.py --probe            # 화면 구조만 덤프 (적용 안 함)
  python tools/naver_blog_banner.py --image banner.png # 업로드·적용 후 메인 화면 캡처
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as n  # noqa: E402

OUT = ROOT / "output" / "naver_blog_poster"
BLOG_ID = "ohjooyoul"
REMOCON_URL = f"https://admin.blog.naver.com/Remocon.naver?blogId={BLOG_ID}&Redirect=Remocon&SelectedMenu=title"


def dump(page, tag: str) -> dict:
    page.screenshot(path=str(OUT / f"banner_{tag}.png"))
    frames = []
    for fr in page.frames:
        try:
            frames.append({"url": fr.url[:160], "clickables": fr.evaluate(
                "() => [...document.querySelectorAll('a, button, input, label')].filter(e => e.offsetParent)"
                ".map(e => [e.tagName, (e.innerText || e.value || e.title || '').trim().slice(0, 30), e.id, e.className.toString().slice(0, 60), e.getAttribute('href')?.slice(0, 120)])"
                ".filter(x => x[1] || x[2]).slice(0, 150)")})
        except Exception as e:  # noqa: BLE001
            frames.append({"url": fr.url[:160], "error": str(e)[:100]})
    return {"url": page.url, "frames": frames}


def apply_banner(a) -> int:
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    rep = {"banner": a.image, "banner_applied": False, "steps": [], "error": None}
    with sync_playwright() as pw:
        ctx, _ = n.launch(pw, n.find_profile(), False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        dialogs = []

        def on_dialog(d):
            dialogs.append(d.message)
            d.accept()
        page.on("dialog", on_dialog)
        try:
            page.goto(REMOCON_URL, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(3500)
            n.check_login(page)
            page.locator("a.remocon_title").first.click()
            page.wait_for_timeout(800)
            page.locator("a._registry:visible").first.click()
            page.wait_for_timeout(1000)
            rep["steps"].append("registry_tab")
            page.locator("#titleInputFile").set_input_files(a.image)
            page.wait_for_timeout(6000)
            rep["steps"].append("uploaded")
            h = page.locator("#title_height")
            h.fill(str(a.height))
            h.press("Enter")
            page.wait_for_timeout(800)
            rep["title_height"] = h.input_value()
            if not a.keep_title_text:
                chk = page.locator("#chk_title_display")
                if chk.is_checked():
                    page.locator("label[for='chk_title_display'], label.check_label").first.click()
                    page.wait_for_timeout(500)
                rep["title_text_shown"] = chk.is_checked()
            page.screenshot(path=str(OUT / f"banner_preview_{stamp}.png"))
            rep["preview"] = str(OUT / f"banner_preview_{stamp}.png")
            if a.no_apply:
                rep["steps"].append("preview_only")
            else:
                page.locator("a.btn_submit._showConfirmLayer").first.click()
                page.wait_for_timeout(1500)
                page.screenshot(path=str(OUT / f"banner_confirm_{stamp}.png"))
                rep["confirm_layer"] = page.evaluate(
                    "() => [...document.querySelectorAll('a, button')].filter(e => e.offsetParent && /적용|확인/.test(e.innerText))"
                    ".map(e => [e.innerText.trim(), e.className.toString().slice(0, 60)])")
                ok = page.locator("a.button_next._submit:visible, a._submit:visible")
                if not ok.count():
                    ok = page.locator("div[class*=layer]:visible a:has-text('적용'), div[class*=layer]:visible a:has-text('확인'),"
                                      " div[class*=layer]:visible button:has-text('확인')")
                if ok.count():
                    ok.first.click()
                    rep["steps"].append("confirm_clicked")
                page.wait_for_timeout(5000)
                rep["dialogs"] = dialogs
                # 메인 화면 캡처 + 타이틀 배경 확인
                page.goto(f"https://blog.naver.com/{BLOG_ID}", wait_until="domcontentloaded", timeout=45000)
                page.wait_for_timeout(5000)
                fr = next((f for f in page.frames if "PostList" in f.url or "mainFrame" in (f.name or "")), page.main_frame)
                rep["title_bg"] = fr.evaluate(
                    "() => [...document.querySelectorAll('#blog-title, .blog-title, #blogTitle, [class*=title]')]"
                    ".map(e => getComputedStyle(e).backgroundImage).filter(b => b && b !== 'none').slice(0, 5)")
                shot = OUT / f"blog_main_{stamp}.png"
                page.screenshot(path=str(shot))
                rep["main_screenshot"] = str(shot)
                rep["banner_applied"] = any("blogpfthumb" in b or "pstatic" in b for b in rep["title_bg"])
        except n.NeedsLogin as e:
            rep["error"], rep["status"] = str(e), "needs_login"
        except Exception as e:  # noqa: BLE001
            rep["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            page.screenshot(path=str(OUT / f"banner_error_{stamp}.png"))
        finally:
            ctx.close()
    if a.report:
        Path(a.report).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if (rep["banner_applied"] or a.no_apply) and not rep["error"] else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", nargs="?", const="page", help="화면 구조 덤프 (registry=직접등록 탭)")
    ap.add_argument("--url", default=REMOCON_URL)
    ap.add_argument("--image", help="타이틀 배너 이미지 (966x350 권장)")
    ap.add_argument("--height", type=int, default=350, help="타이틀 영역 높이(px)")
    ap.add_argument("--keep-title-text", action="store_true", help="블로그 제목 글자 표시 유지 (기본: 배너에 글자가 있으니 숨김)")
    ap.add_argument("--no-apply", action="store_true", help="업로드·미리보기까지만 하고 적용하지 않음")
    ap.add_argument("--report", help="결과 JSON 저장 경로")
    a = ap.parse_args()
    if a.image:
        return apply_banner(a)
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx, _ = n.launch(pw, n.find_profile(), False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(a.url, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3500)
        n.check_login(page)
        if a.probe == "registry":
            page.locator("a._registry").first.evaluate("e => e.click()")
            page.wait_for_timeout(1500)
            res = {"panel": page.evaluate(
                "() => document.querySelector('a._registry')?.closest('div[class*=section], div[class*=area], div[class*=setting]')?.parentElement?.outerHTML?.slice(0, 15000)"),
                "file_inputs": page.evaluate(
                "() => [...document.querySelectorAll('input[type=file]')].map(e => [e.id, e.className, e.name, !!e.offsetParent])")}
            page.screenshot(path=str(OUT / "banner_registry.png"))
            (OUT / "banner_probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        elif a.probe:
            res = dump(page, "probe")
            (OUT / "banner_probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            print(page.url)
        ctx.close()


if __name__ == "__main__":
    main()
