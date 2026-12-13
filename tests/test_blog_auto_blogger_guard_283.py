"""#283: HTML 보기 판정을 CodeMirror 인스턴스로. 가짜 page, 브라우저 0."""
from blog_auto import publish_blogger as pb


class _El:
    def __init__(self, log):
        self.log = log
        self.first = self

    def fill(self, v):
        pass

    def click(self, **k):
        self.log.append("click")


class FakePage:
    def __init__(self, ready_after):
        self.ready_after = ready_after      # None: 끝까지 False, 0: 처음부터 True, n: 클릭 n회 뒤 True
        self.clicks = []
        self.locs = 0
        self.shots = 0
        self.url = "https://www.blogger.com/blog/post/edit/1/new"
        self.keyboard = self

    def press(self, k):
        pass

    def goto(self, *a, **k):
        pass

    def wait_for_timeout(self, ms):
        pass

    def query_selector(self, sel):
        return _El(self.clicks) if sel != "body" else self

    def inner_text(self, *a):
        return ""

    def locator(self, sel):
        self.locs += 1
        return _El(self.clicks)

    def evaluate(self, js, *a):
        if "setValue" in js:
            return True
        if self.ready_after is None:
            return False
        return len([c for c in self.clicks]) >= self.ready_after * 2

    def screenshot(self, **k):
        self.shots += 1

    def get_by_role(self, *a, **k):
        return _El(self.clicks)


def _run(p):
    return pb._drive(p, "제목", "<p>x</p>", False)


def test_already_html_view_no_click():
    p = FakePage(0)
    r = _run(p)
    assert p.locs == 0 and r["state"] == "preflight_ok", r


def test_click_then_ready():
    p = FakePage(1)
    r = _run(p)
    assert len(p.clicks) == 2 and r["state"] == "preflight_ok", r


def test_never_ready_fails():
    p = FakePage(None)
    r = _run(p)
    assert r["state"] == "failed" and r["error"] == "HTML 보기 전환 실패" and p.shots == 1
