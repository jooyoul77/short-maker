"""계약 테스트: 블로그 임시저장함에서 [TEST] 글만 삭제. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_cdp as dc  # noqa: E402


class Btn:
    def __init__(self, fn):
        self.fn = fn
        self.first = self
    def click(self, **kw): self.fn()
    def count(self): return 1


class Item:
    def __init__(self, page, title): self.p, self.title = page, title
    def hover(self, **kw): self.p.hovered = self.title
    def inner_text(self): return f"{self.title}\n2027.01.01\n작성중"

    def locator(self, sel):
        assert "delete_button" in sel
        return Btn(lambda: self.p.delete(self.title))


class Items:
    def __init__(self, page): self.p = page
    def count(self): return len(self.p.titles)
    def nth(self, i): return Item(self.p, self.p.titles[i])
    def all_inner_texts(self): return [f"{t}\n2027.01.01\n작성중" for t in self.p.titles]


class Frame:
    def __init__(self, page): self.p = page

    def locator(self, sel):
        if sel.startswith("li:has(button[class*=delete_button])"):
            return Items(self.p)
        if "save_count_btn" in sel:
            return Btn(lambda: setattr(self.p, "opened", True))
        raise AssertionError(sel)


class Page:
    def __init__(self, titles, url="https://blog.naver.com/x?Redirect=Write", dialog_ok=True):
        self.titles, self.url, self.opened, self.hovered, self.deleted, self.handlers = list(titles), url, False, None, [], []
        self.dialog_ok = dialog_ok

    def frame(self, name=None): return Frame(self)
    def wait_for_timeout(self, ms): pass
    def on(self, ev, fn): self.handlers.append((ev, fn))

    def delete(self, title):
        assert self.hovered == title                      # 삭제 버튼은 hover 해야 보인다
        assert any(e == "dialog" for e, _ in self.handlers)  # 네이티브 확인창 수락 핸들러가 먼저 등록돼야 한다
        if self.dialog_ok:
            self.titles.remove(title); self.deleted.append(title)


def test_deletes_only_test_prefixed_drafts():
    p = Page(["[TEST] a", "니토리 냄비", "[TEST] b", "연말 화장실"])
    r = dc.delete_test_blog_drafts(p, user_ok=True)
    assert r["deleted"] == ["[TEST] a", "[TEST] b"] and r["stopped"] == "no_more_test"
    assert p.titles == ["니토리 냄비", "연말 화장실"]


def test_guards():
    p = Page(["[TEST] a"])
    assert dc.delete_test_blog_drafts(p, user_ok=False) == {"deleted": [], "stopped": "need_user_ok"} and p.deleted == []
    assert dc.delete_test_blog_drafts(Page(["[TEST] a"], url="https://nid.naver.com/nidlogin.login"), user_ok=True)["stopped"] == "needs_login"
    assert dc.delete_test_blog_drafts(Page(["[TEST] a"], dialog_ok=False), user_ok=True)["stopped"] == "not_removed"
    assert dc.delete_test_blog_drafts(Page(["[TEST] a", "[TEST] b"]), user_ok=True, limit=1)["stopped"] == "limit"
