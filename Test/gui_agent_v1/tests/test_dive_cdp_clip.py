"""계약 테스트: CDP 클립 초안 삭제·블로그 이미지 첨부. 가짜 page 만 사용. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_cdp as dc  # noqa: E402


class Item:
    """locator 한 개짜리 결과(first/nth/count/click/check/inner_text)."""
    def __init__(self, on_click=None, text="", n=1):
        self._on, self._text, self._n = on_click, text, n
        self.first = self

    def click(self, **kw):
        if self._on: self._on()

    def check(self, **kw): self.click()
    def inner_text(self): return self._text
    def count(self): return self._n
    def nth(self, i): return self


class ClipPage:
    url = "https://clipcreators.naver.com/web/contents/clips"

    def __init__(self, rows, break_select=False):
        self.rows, self.sel, self.dlg, self.log, self.break_select = list(rows), False, False, [], break_select

    def wait_for_timeout(self, ms): pass

    def locator(self, sel):
        if sel == "tbody tr":
            return Rows(self)
        if sel.startswith("text=클립을 삭제할까요"):
            return Item(n=1 if self.dlg else 0)
        return Item(n=0)

    def get_by_text(self, text, exact=False):
        if text == "삭제":
            return Btn(self)
        return Item(n=0)


class Btn(Item):
    def __init__(self, page):
        super().__init__(n=1)
        self.p, self.first, self.last = page, self, self

    def click(self, **kw):
        p = self.p
        p.log.append("delete_click")
        if p.dlg:
            p.rows.pop(0); p.sel = False; p.dlg = False
        elif p.sel:
            p.dlg = True


class Rows:
    def __init__(self, page): self.p = page

    def count(self): return len(self.p.rows)

    def nth(self, i):
        title, st = self.p.rows[i]
        return Row(self.p, f"0:10\n{title}\n카테고리 선택\n{st}\n-")

    def all_inner_texts(self): return [f"0:10\n{t}\n{s}" for t, s in self.p.rows]


class Row(Item):
    def __init__(self, page, text):
        super().__init__(text=text)
        self.p = page

    def locator(self, sel):
        def pick():
            self.p.sel = not self.p.break_select
        return Item(on_click=pick)


def test_clip_rows_parse():
    p = ClipPage([("a.mp4", "초안"), ("b", "공개")])
    assert dc.clip_rows(p) == [{"i": 0, "title": "a.mp4", "status": "초안"}, {"i": 1, "title": "b", "status": "공개"}]


def test_delete_draft_clips_stops_at_public():
    p = ClipPage([("t1", "초안"), ("t2", "초안"), ("keep", "공개")])
    r = dc.delete_draft_clips(p, user_ok=True)
    assert r["deleted"] == ["t1", "t2"] and r["stopped"] == "first_not_draft"
    assert [x["title"] for x in dc.clip_rows(p)] == ["keep"]


def test_delete_draft_clips_guards():
    p = ClipPage([("t1", "초안")])
    r = dc.delete_draft_clips(p, user_ok=False)
    assert r["deleted"] == [] and r["stopped"] == "need_user_ok" and p.log == []
    q = ClipPage([("t1", "초안")], break_select=True)
    assert dc.delete_draft_clips(q, user_ok=True)["stopped"] == "select_failed"
    assert dc.delete_draft_clips(ClipPage([]), user_ok=True)["stopped"] == "no_rows"
    assert dc.delete_draft_clips(ClipPage([("a", "초안"), ("b", "초안")]), user_ok=True, limit=1)["stopped"] == "limit"


class Chooser:
    def __init__(self, log): self.log, self.value = log, self

    def set_files(self, path): self.log.append(("files", path))
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Frame:
    def __init__(self, log, has_btn=True): self.log, self.has = log, has_btn

    def expect_file_chooser(self): return Chooser(self.log)

    def locator(self, sel):
        return Item(on_click=lambda: self.log.append(("click", sel)), n=1 if self.has else 0)


class BlogPage:
    url = "https://blog.naver.com/x?Redirect=Write"

    def __init__(self, has_btn=True, login=False):
        self.log, self.has = [], has_btn
        if login: self.url = "https://nid.naver.com/nidlogin.login"

    def frame(self, name=None): return Frame(self.log, self.has)
    def wait_for_timeout(self, ms): pass


def test_attach_blog_image():
    p = BlogPage()
    r = dc.attach_blog_image(p, r"D:\x\a.png")
    assert r["ok"] is True and ("files", r"D:\x\a.png") in p.log
    assert dc.attach_blog_image(BlogPage(has_btn=False), "a.png")["reason"] == "no_photo_button"
    assert dc.attach_blog_image(BlogPage(login=True), "a.png")["reason"] == "needs_login"
