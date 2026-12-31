"""계약 테스트: 크롬 디버깅(CDP) 손(dive_cdp). 가짜 page 객체만 쓴다. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_cdp as dc  # noqa: E402


class Loc:
    def __init__(self, log, key, n=1):
        self.log, self.key, self.n = log, key, n
        self.first = self

    def click(self, **kw): self.log.append(("click", self.key))
    def fill(self, text, **kw): self.log.append(("fill", self.key, text))
    def count(self): return self.n


class Page:
    def __init__(self, url="https://blog.naver.com/x", missing=()):
        self.url, self.log, self.missing = url, [], set(missing)

    def get_by_text(self, text, exact=False): return Loc(self.log, ("text", text), 0 if text in self.missing else 1)
    def locator(self, sel): return Loc(self.log, ("sel", sel), 0 if sel in self.missing else 1)
    def frame(self, name=None): return None
    def wait_for_timeout(self, ms): self.log.append(("wait", ms))

    @property
    def keyboard(self):
        outer = self

        class K:
            def insert_text(self, text): outer.log.append(("fill", "kbd", text))
        return K()


def test_needs_login_and_pick_page():
    assert dc.needs_login("https://nid.naver.com/nidlogin.login?x=1") is True
    assert dc.needs_login("https://accounts.google.com/v3/signin") is True
    assert dc.needs_login("https://blog.naver.com/a") is False
    pages = [Page("https://a.com"), Page("https://blog.naver.com/ohjooyoul?Redirect=Write")]
    assert dc.pick_page(pages, "blog.naver.com") is pages[1]
    assert dc.pick_page(pages, "zzz") is None


def test_click_text_guard_and_missing():
    p = Page()
    assert dc.click_text(p, "저장")["ok"] is True and ("click", ("text", "저장")) in p.log
    r = dc.click_text(p, "삭제")
    assert r["ok"] is False and r["reason"] == "need_user_ok"
    assert dc.click_text(p, "삭제", user_ok=True)["ok"] is True
    assert dc.click_text(Page(missing=["없음"]), "없음")["reason"] == "not_found"


def test_save_blog_draft_refuses_on_login_and_never_publishes():
    r = dc.save_blog_draft(Page("https://nid.naver.com/nidlogin.login"), "t", "b")
    assert r["ok"] is False and r["reason"] == "needs_login"
    p = Page()
    r = dc.save_blog_draft(p, "[TEST] 제목", "본문")
    assert r["ok"] is True
    fills = [x[2] for x in p.log if x[0] == "fill"]
    assert fills == ["[TEST] 제목", "본문"]
    assert ("click", ("text", "저장")) in p.log and ("click", ("text", "발행")) not in p.log
