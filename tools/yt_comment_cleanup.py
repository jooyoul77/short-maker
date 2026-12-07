"""재시도로 중복 게시된 내 고정댓글 정리 (#109): 같은 첫 줄 댓글을 1개만 남기고 삭제 → 남긴 1개를 고정 → (옵션) 옛 댓글 삭제.

  python tools/yt_comment_cleanup.py VIDEO_ID "댓글 첫 줄" [--drop "삭제할 옛 댓글 첫 줄"]
내 채널(전용 크롬 프로필) 댓글만 대상으로, 첫 줄이 일치하는 것만 건드린다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import youtube_uploader as yu  # noqa: E402

THREAD = "ytd-comment-thread-renderer"
MENU = "#action-menu button, #action-menu yt-icon-button"


def load_comments(page, vid: str) -> None:
    page.goto(f"https://www.youtube.com/watch?v={vid}", wait_until="domcontentloaded", timeout=60_000)
    page.wait_for_timeout(4000)
    for _ in range(8):
        page.mouse.wheel(0, 700)
        page.wait_for_timeout(900)
        if page.locator(THREAD).count():
            break
    page.wait_for_timeout(2500)


def delete_one(page, thread) -> None:
    thread.scroll_into_view_if_needed()
    thread.hover()
    thread.locator(MENU).first.click()
    page.wait_for_timeout(700)
    yu.must(page, ["ytd-menu-service-item-renderer:has-text('삭제')", "tp-yt-paper-item:has-text('삭제')",
                   "ytd-menu-service-item-renderer:has-text('Delete')"], "삭제 메뉴", 8).click()
    page.wait_for_timeout(700)
    yu.must(page, ["yt-confirm-dialog-renderer #confirm-button", "#confirm-button button", "#confirm-button"], "삭제 확인", 8).click()
    page.wait_for_timeout(2500)


def dedupe(page, marker: str) -> int:
    n = 0
    while page.locator(THREAD).filter(has_text=marker).count() > 1:
        delete_one(page, page.locator(THREAD).filter(has_text=marker).last)
        n += 1
        yu.log(f"중복 삭제 {n}")
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("video_id")
    ap.add_argument("marker")
    ap.add_argument("--drop", help="고정 뒤 지울 옛 댓글 첫 줄")
    ap.add_argument("--text", help="고정할 댓글 전체(없으면 marker 만 사용)")
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        ctx = yu.launch(pw, yu.DEFAULT_PROFILE)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.set_default_timeout(30_000)
        try:
            load_comments(page, a.video_id)
            removed = dedupe(page, a.marker)
            remain = page.locator(THREAD).filter(has_text=a.marker).count()
            yu.log(f"'{a.marker}' 남은 댓글 {remain}개, 삭제 {removed}개")
            if remain != 1:
                print("남은 댓글이 1개가 아님 — 중단")
                return 1
            mine = page.locator(THREAD).filter(has_text=a.marker).first
            mine.hover()
            mine.locator(MENU).first.click()
            page.wait_for_timeout(800)
            yu.must(page, ["ytd-menu-service-item-renderer:has-text('고정')", "tp-yt-paper-item:has-text('고정')",
                           "ytd-menu-service-item-renderer:has-text('Pin')"], "고정 메뉴", 8).click()
            page.wait_for_timeout(800)
            yu.must(page, ["yt-confirm-dialog-renderer #confirm-button", "#confirm-button button", "#confirm-button"], "고정 확인", 8).click()
            page.wait_for_timeout(2500)
            yu.log("고정 완료")
            if a.drop:
                load_comments(page, a.video_id)
                while page.locator(THREAD).filter(has_text=a.drop).count():
                    delete_one(page, page.locator(THREAD).filter(has_text=a.drop).first)
                    yu.log("옛 댓글 삭제")
            page.screenshot(path=str(ROOT / "output" / "youtube_uploader" / f"cleanup_{a.video_id}.png"))
            return 0
        except Exception as e:  # noqa: BLE001
            page.screenshot(path=str(ROOT / "output" / "youtube_uploader" / f"cleanup_{a.video_id}_err.png"))
            print("실패:", str(e).splitlines()[0][:300])
            return 1
        finally:
            ctx.close()


if __name__ == "__main__":
    sys.exit(main())
