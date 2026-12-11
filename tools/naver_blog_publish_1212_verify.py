"""#211 예약 발행 2편 공개 확인 → 드라이브 naver_blog_publish_1212_report.json 갱신 (로그인 불필요).

사용: python tools/naver_blog_publish_1212_verify.py   (11:00 이후)
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import naver_blog_poster as n  # noqa: E402

NAME = "naver_blog_publish_1212_report.json"
RSS = "https://rss.blog.naver.com/ohjooyoul.xml"


def find_posts() -> dict:
    """RSS → {제목: (주소, 발행 시각)}."""
    xml = urllib.request.urlopen(RSS, timeout=30).read().decode("utf-8")
    out = {}
    for item in re.findall(r"<item>(.*?)</item>", xml, re.S):
        def tag(t):
            m = re.search(rf"<{t}>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</{t}>", item, re.S)
            return html.unescape(m.group(1).strip()) if m else ""
        m = re.search(r"(\d{9,})", tag("link"))
        if m:
            out[tag("title")] = (f"https://blog.naver.com/ohjooyoul/{m.group(1)}", tag("pubDate"))
    return out


def check(page, post: dict) -> None:
    log_no = post["url"].rsplit("/", 1)[1]
    page.goto(f"https://blog.naver.com/PostView.naver?blogId=ohjooyoul&logNo={log_no}",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    info = page.evaluate("""() => {
        const meta = p => document.querySelector(`meta[property='${p}']`)?.content || '';
        const main = document.querySelector('.se-main-container');
        return {
          og_title: meta('og:title'), og_image: meta('og:image'),
          category: document.querySelector('.blog2_series a, .pcol2 a.link, .blog_category a')?.innerText?.trim() || null,
          tags: [...document.querySelectorAll('.wrap_tag a, .post_tag a, a.item_tag')].map(a => a.innerText.trim()).filter(t => t.startsWith('#')),
          images: main ? main.querySelectorAll('img.se-image-resource').length : 0,
          coupang_links: main ? main.innerHTML.split('link.coupang.com').length - 1 : null,
          disclosure: main ? main.innerText.includes('쿠팡 파트너스') : null,
        } }""")
    info["og_image_is_cover"] = "cover.jpg" in info["og_image"]
    shot = n.SHOT_DIR / f"verify_{log_no}.png"
    n.SHOT_DIR.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(shot), full_page=True)
    info["screenshot"] = str(shot)
    post["verify"] = info
    post["verify_ok"] = bool(info["og_image_is_cover"] and info["images"] == post["expected_images"]
                             and info["coupang_links"] == 0 and info["disclosure"] is False)


def main() -> int:
    from playwright.sync_api import sync_playwright
    drive = n.yu.find_drive_rendered()
    local = n.yu.REPORT_DIR / NAME
    data = json.loads(local.read_text(encoding="utf-8"))
    found = find_posts()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(locale="ko-KR")
        for post in data["posts"]:
            if post["title"] in found:
                post["url"], post["published_at"] = found[post["title"]]
                post["status"] = "published"
                check(page, post)
        browser.close()
    done = all(p.get("status") == "published" for p in data["posts"])
    data["status"] = ("published" if all(p.get("verify_ok") for p in data["posts"]) else
                      "published_check_needed") if done else "not_published_yet"
    data["verified_at"] = datetime.now().isoformat(timespec="seconds")
    text = json.dumps(data, ensure_ascii=False, indent=2)
    local.write_text(text, encoding="utf-8")
    if drive:
        (drive / NAME).write_text(text, encoding="utf-8")
    print(text)
    return 0 if data["status"] == "published" else 1


if __name__ == "__main__":
    sys.exit(main())
