"""블로거 [TEST] 초안 e2e: 생성(draft) → 수정 → 삭제, 단계별 스샷. 게시 버튼은 절대 누르지 않는다.

사용: python tools/blogger_e2e_live.py --mode draft [--title "[TEST] ..."]
스샷: rendered/blogger_step1_created.png, step2_updated.png, step3_deleted.png
기존 글은 건드리지 않는다: 만든 postId 와 제목이 정확히 일치할 때만 삭제.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from blog_auto import config  # noqa: E402

OUT = ROOT / "rendered"


def _post_id(url: str) -> str:
    m = re.search(r"/post/edit/\d+/(\d{6,})", url or "")
    return m.group(1) if m else ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["draft"])
    ap.add_argument("--title", default="[TEST] 20261228 FINAL E2E")
    a = ap.parse_args(argv)
    title = a.title
    if not title.startswith("[TEST]"):
        print("title 은 [TEST] 로 시작해야 함")
        return 2

    import naver_blog_poster as nb
    from blog_auto import publish_blogger as pb
    from tools import blogger_blog_ops as ops
    from tools import update_blogger_post as up

    OUT.mkdir(parents=True, exist_ok=True)
    sp = nb._sync_playwright()
    prof = nb.find_profile(None)
    if not prof:
        print("크롬 프로필 없음")
        return 2
    with sp() as pw:
        ctx, _ = nb.launch(pw, prof, False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            r = pb._drive(page, title, "<p>[TEST] e2e draft body</p>", False)
            print("create:", r["state"], r.get("error", ""))
            if r["state"] != "preflight_ok":
                return 2
            pid = _post_id(page.url)
            if not pid:
                print("postId 추출 실패:", page.url)
                return 2
            page.screenshot(path=str(OUT / "blogger_step1_created.png"))

            title2 = title + " (updated)"
            r = up._drive_update(page, pid, title2, "<p>[TEST] e2e updated body</p>", allow_publish=False)
            print("update:", r["state"], r.get("error", ""))
            if r["state"] != "updated":
                return 2
            page.screenshot(path=str(OUT / "blogger_step2_updated.png"))

            r = ops._drive_delete(page, pid, title2)
            print("delete:", r["state"], r.get("error", ""))
            page.screenshot(path=str(OUT / "blogger_step3_deleted.png"))
            return 0 if r["state"] == "deleted" else 2
        finally:
            ctx.close()


if __name__ == "__main__":
    sys.exit(main())
