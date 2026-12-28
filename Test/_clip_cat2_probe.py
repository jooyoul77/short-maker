"""일회용: '리빙, 홈' 선택 후 2차 카테고리 옵션 목록만 읽는다(마지막에 취소)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.uploaders import naver_clip_uploader as n


def fn(page):
    rep = {"steps": [], "selector_map": {}, "screenshots": [], "dumps": []}
    b = n.Budget(200)
    page.goto(n.STUDIO_URL + "/web/dashboard", wait_until="domcontentloaded", timeout=30000); page.wait_for_timeout(2500); print("cls", n.classify_now(page))
    r=n.open_upload(page, rep); print("open",r); assert r[0]
    r=n.attach_video(page, Path("output/_clip_test/test_clip_20261228.mp4").resolve(), rep); print("att",r); assert r[0]
    assert n.wait_upload(page, b, 90.0)[0]
    page.wait_for_timeout(2500)
    pr = {}
    n._opened(page, "category1", rep, "category1", pr)
    print("pick1", n._pick_option(page, "리빙, 홈", 3.0))
    page.wait_for_timeout(600)
    print("open2", n._opened(page, "category2", rep, "category2", pr))
    n.dump_page(page, rep, "cat2_options")
    n.snap(page, "cat2_options", rep)
    print(rep["dumps"][-1:], rep["screenshots"][-1:])
    try:
        n.cancel_form(page, rep)
    except Exception as e:
        print("cancel err", e)
    return {"ok": True}


print(n.run_with_page(fn, headless=True))
