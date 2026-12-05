"""사진 버튼 클릭 문제 조사 (발행하지 않음)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as n  # noqa: E402

OUT = ROOT / "output" / "naver_blog_poster"
IMG = ROOT / "output" / "blog_1205" / "blog_bath_1204" / "body1_mat.png"


def main():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx, _ = n.launch(pw, n.find_profile(), False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        fr = n.open_write(page)
        res = {"frame_is_main": fr == page.main_frame, "frame_url": fr.url}
        n.first_visible(fr, n.SEL["body"]).click()
        page.keyboard.insert_text("probe")
        btn = fr.locator("button.se-image-toolbar-button").first
        res["box"] = btn.bounding_box()
        b = res["box"]
        res["at_point"] = fr.evaluate(
            "([x,y]) => { const e = document.elementFromPoint(x,y); return e ? e.outerHTML.slice(0,300) : null }",
            [b["x"] + b["width"] / 2, b["y"] + b["height"] / 2])
        res["file_inputs_before"] = fr.evaluate("() => document.querySelectorAll('input[type=file]').length")
        chooser = []
        page.on("filechooser", lambda fc: chooser.append(fc))
        btn.click()
        page.wait_for_timeout(4000)
        res["chooser_events"] = len(chooser)
        res["file_inputs_after"] = fr.evaluate(
            "() => [...document.querySelectorAll('input[type=file]')].map(e => [e.className, e.accept, e.multiple])")
        if chooser:
            chooser[0].set_files(str(IMG))
            page.wait_for_timeout(8000)
        elif res["file_inputs_after"]:
            fr.locator("input[type=file]").last.set_input_files(str(IMG))
            page.wait_for_timeout(8000)
        res["comps"] = fr.evaluate("() => [...document.querySelectorAll('.se-component')].map(e => e.className)")
        page.screenshot(path=str(OUT / "probe_img.png"))
        (OUT / "probe_img.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        ctx.close()


if __name__ == "__main__":
    main()
