"""[TEST] 임시저장 create→draft_update→draft_delete 실기 + 단계 스샷. 공개 금지(mode=draft)."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import naver_blog_ops as ops  # noqa: E402

OUT = ROOT / "shorts-queue" / "rendered"
OUT.mkdir(parents=True, exist_ok=True)
T1 = f"[TEST] 수정실기 {int(time.time())}"
T2 = T1  # 제목 유지(정확 일치 가드), 본문만 바꾼다


def shot_fn(name, show_panel=True):
    def runner(f):
        def go(page):
            res = f(page)
            try:
                page.screenshot(path=str(OUT / name))
            except Exception as e:  # noqa: BLE001
                res["shot_error"] = str(e)
            return res
        return ops._with_page(None, True, go)
    return runner


def panel_check(name):
    def go(page):
        fr = ops._draft_go_write(page, ops.BLOG_ID)
        ops._open_draft_panel(page, fr)
        titles = []
        for it in fr.locator(ops.DRAFT_SEL["item"][0]).all():
            loc = it.locator(ops.DRAFT_SEL["item_title"][0])
            titles.append((loc.first.inner_text() if loc.count() else "").strip())
        page.screenshot(path=str(OUT / name))
        return {"ok": True, "titles": titles}
    return ops._with_page(None, True, go)


def retry(fn):
    r = fn()
    if "TargetClosed" in str(r.get("error", "")):
        time.sleep(30)
        r = fn()
    return r


def main():
    spec = ops.make_test_spec(T1)
    print("1 create", retry(lambda: ops.create(spec, dry_run=False, mode="draft")))
    r = panel_check("nb_edit_step1_created.png")
    print("  panel", r.get("titles"))
    spec2 = ops.make_test_spec(T2, body="수정 후 본문입니다. 실기 확인용이에요.\n\n{{img:0}}")
    print("2 update", retry(lambda: ops.draft_update(spec2, T1, dry_run=False, page_fn=shot_fn("nb_edit_step2_updated.png"))))
    print("3 delete", retry(lambda: ops.draft_delete(T1, dry_run=False, page_fn=shot_fn("nb_edit_step3_deleted.png"))))
    r = panel_check("nb_edit_step4_after.png")
    left = [t for t in r.get("titles", []) if t.startswith("[TEST]")]
    print("4 remaining [TEST] drafts:", len(left), left)
    return 0 if not left else 1


if __name__ == "__main__":
    sys.exit(main())
