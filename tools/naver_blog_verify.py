"""발행 글 검수 (Phase 65): og:image(대표이미지)·제목·카테고리·태그·링크 카드 수를 확인한다.

사용: python tools/naver_blog_verify.py URL [URL ...]  → output/naver_blog_poster/verify.json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as n  # noqa: E402

OUT = ROOT / "output" / "naver_blog_poster"


def verify(page, url: str) -> dict:
    m = re.search(r"blog\.naver\.com/([^/]+)/(\d+)", url)
    view = f"https://blog.naver.com/PostView.naver?blogId={m.group(1)}&logNo={m.group(2)}"
    page.goto(view, wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(3000)
    info = page.evaluate("""() => {
        const meta = p => document.querySelector(`meta[property='${p}']`)?.content || null;
        return {
          og_title: meta('og:title'), og_image: meta('og:image'),
          category: document.querySelector('.blog2_series a, .pcol2 a.link, .blog_category a')?.innerText?.trim() || null,
          tags: [...document.querySelectorAll('.wrap_tag a, .post_tag a, a.item_tag')].map(a => a.innerText.trim()).filter(Boolean),
          images: document.querySelectorAll('.se-main-container .se-image, .se-main-container .se-imageGroup').length,
          oglinks: document.querySelectorAll('.se-main-container .se-oglink').length,
          disclosure: document.body.innerText.includes('쿠팡 파트너스 활동의 일환'),
        } }""")
    info["url"] = url
    shot = OUT / f"verify_{m.group(2)}.png"
    page.screenshot(path=str(shot))
    info["screenshot"] = str(shot)
    return info


def main():
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        ctx, _ = n.launch(pw, n.find_profile(), False)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        res = [verify(page, u) for u in sys.argv[1:]]
        ctx.close()
    (OUT / "verify.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
