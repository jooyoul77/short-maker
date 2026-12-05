"""스마트에디터 ONE 화면 조사용 (발행하지 않음). 툴바 버튼·발행 레이어 구조를 덤프한다."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as n  # noqa: E402

OUT = ROOT / "output" / "naver_blog_poster"


def main():
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx, _ = n.launch(pw, n.find_profile(), False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        fr = n.open_write(page)
        res = {}
        if "--oglink" in sys.argv:
            n.first_visible(fr, n.SEL["body"]).click()
            page.keyboard.insert_text("probe")
            page.mouse.click(336, 70)
            page.wait_for_timeout(3000)
            page.screenshot(path=str(OUT / "probe_oglink_mouse.png"))
            page.keyboard.press("Escape")
            n.first_visible(fr, n.SEL["body"]).click()
            page.keyboard.press("End")
            page.keyboard.press("Enter")
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://blog.naver.com")
            page.evaluate("t => navigator.clipboard.writeText(t)", "https://link.coupang.com/a/jceyDNzlhA")
            page.keyboard.press("Control+V")
            page.wait_for_timeout(6000)
            res["comps_after_paste"] = fr.evaluate(
                "() => [...document.querySelectorAll('.se-component')].map(e => e.className)")
            page.screenshot(path=str(OUT / "probe_paste.png"))
            res["popups"] = fr.evaluate(
                "() => [...document.querySelectorAll('[class*=popup], [class*=layer]')].filter(e => e.offsetParent)"
                ".map(e => e.className).slice(0, 40)")
            res["inputs"] = fr.evaluate(
                "() => [...document.querySelectorAll('input')].filter(e => e.offsetParent)"
                ".map(e => [e.className, e.placeholder, e.closest('[class*=popup]')?.className])")
            page.screenshot(path=str(OUT / "probe_oglink0.png"))
            res["oglink_html"] = fr.evaluate(
                "() => { const l = document.querySelector(\"[class*='se-popup-oglink'], .se-popup-container\");"
                " return l ? l.outerHTML.slice(0, 12000) : null }")
            inp = n.first_visible(fr, [".se-popup-oglink input", ".se-popup input[type='text']"], timeout=4)
            if inp:
                inp.fill("https://link.coupang.com/a/jceyDNzlhA")
                page.keyboard.press("Enter")
                page.wait_for_timeout(5000)
                res["oglink_after"] = fr.evaluate(
                    "() => { const l = document.querySelector(\"[class*='se-popup-oglink'], .se-popup-container\");"
                    " return l ? l.outerHTML.slice(0, 12000) : null }")
            page.screenshot(path=str(OUT / "probe_oglink.png"))
            (OUT / "probe_oglink.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            ctx.close()
            return
        res["toolbar"] = fr.eval_on_selector_all(
            "button[data-name], button[class*='toolbar']",
            "els => els.map(e => [e.getAttribute('data-name'), e.className, e.innerText.trim()]).slice(0,80)")
        btn = n.first_visible(fr, n.SEL["publish_btn"])
        btn.click()
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "probe_publish_layer.png"))
        res["layer_html"] = fr.evaluate(
            "() => { const l = document.querySelector(\"[class*='layer_publish'], [class*='publish_layer'], [class*='layer_popup']\");"
            " return l ? l.outerHTML.slice(0, 20000) : null }")
        dd = n.first_visible(fr, ["button[class*='selectbox_button']"], timeout=4)
        if dd:
            dd.click()
            page.wait_for_timeout(1000)
            res["category_html"] = fr.evaluate(
                "() => { const l = document.querySelector(\"[class*='option_list'], [class*='selectbox_list'], ul[class*='list']\");"
                " return l ? l.outerHTML.slice(0, 15000) : null }")
            page.screenshot(path=str(OUT / "probe_category.png"))
        (OUT / "probe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        ctx.close()


if __name__ == "__main__":
    main()
