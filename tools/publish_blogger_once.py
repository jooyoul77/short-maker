r"""#276 구글 블로거 1회 발행 — 준비된 제목 파일과 본문 HTML 을 그대로 게시한다.

blog_auto.publish_blogger 의 검증된 발행 경로(로그인 화면이면 재시도 0회, 그 외 실패는
피드 확인 후 1회 재시도)를 그대로 쓰고, 라벨만 지정할 수 있게 얇게 감쌌다.

사용:
    python tools\publish_blogger_once.py --title-file "G:\...\blogger_....title.txt" ^
        --html-file "G:\...\blogger_....html" --label "AI·자동화" [--preflight] [--report <json>]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from blog_auto.publish_blogger import _drive, publish  # noqa: E402


def make_driver(label: str):
    """publish() 가 부르는 driver(title, html, do_publish) — 매 시도마다 새 컨텍스트를 연다."""

    def driver(title: str, html_body: str, do_publish: bool):
        import naver_blog_poster as nb

        sp = nb._sync_playwright()
        prof = nb.find_profile(None)
        if not prof:
            return {"state": "failed", "url": "", "error": "크롬 프로필 없음"}
        with sp() as pw:
            ctx, _ = nb.launch(pw, prof, False)
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                return _drive(page, title, html_body, do_publish, label=label)
            finally:
                ctx.close()

    return driver


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title-file", required=True)
    ap.add_argument("--html-file", required=True)
    ap.add_argument("--label", default="AI·자동화")
    ap.add_argument("--preflight", action="store_true", help="임시저장까지만(게시 안 함)")
    ap.add_argument("--report", default="")
    a = ap.parse_args()

    title = Path(a.title_file).read_text(encoding="utf-8-sig").strip()
    html = Path(a.html_file).read_text(encoding="utf-8-sig")
    if not title or "<" not in html:
        print(json.dumps({"state": "failed", "error": "제목/본문 파일이 비었거나 HTML 이 아님"}, ensure_ascii=False))
        return 2

    res = publish(title, html, do_publish=not a.preflight, driver=make_driver(a.label))
    res.update({"title": title, "label": a.label, "preflight": bool(a.preflight)})
    out = json.dumps(res, ensure_ascii=False)
    print(out)
    if a.report:
        p = Path(a.report)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(out, encoding="utf-8")
    return 0 if res.get("state") in ("published", "preflight_ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
