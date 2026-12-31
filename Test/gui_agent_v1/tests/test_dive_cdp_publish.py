"""계약 테스트: CDP 블로그 발행(1탭 user_ok 필수)·삭제 확인 대기. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_cdp as dc  # noqa: E402


class Loc:
    def __init__(self, log, key, n=1):
        self.log, self.key, self.n, self.first = log, key, n, self

    def click(self, **kw): self.log.append(("click", self.key))
    def count(self): return self.n


class Frame:
    def __init__(self, log, has_confirm=True): self.log, self.has = log, has_confirm

    def locator(self, sel):
        n = 1
        if "confirm_btn" in sel and not self.has:
            n = 0
        return Loc(self.log, sel, n)


class P:
    def __init__(self, url="https://blog.naver.com/x?Redirect=Write", has_confirm=True):
        self.url, self.log, self.has = url, [], has_confirm

    def frame(self, name=None): return Frame(self.log, self.has)
    def wait_for_timeout(self, ms): self.log.append(("wait", ms))


def test_publish_blog_requires_user_ok():
    p = P()
    r = dc.publish_blog(p, user_ok=False)
    assert r == {"ok": False, "reason": "need_user_ok"} and not [x for x in p.log if x[0] == "click"]


def test_publish_blog_flow_and_guards():
    p = P()
    r = dc.publish_blog(p, user_ok=True)
    clicks = [x[1] for x in p.log if x[0] == "click"]
    assert r["ok"] is True and "publish_btn" in clicks[0] and "confirm_btn" in clicks[1]
    assert dc.publish_blog(P("https://nid.naver.com/nidlogin.login"), user_ok=True)["reason"] == "needs_login"
    assert dc.publish_blog(P(has_confirm=False), user_ok=True)["reason"] == "no_confirm_button"


class SlowPage:
    """삭제 확정 후 목록이 3번째 대기 뒤에야 줄어드는 가짜."""
    url = "https://clipcreators.naver.com/web/contents/clips"

    def __init__(self): self.waits, self.removed_at, self.rows, self.dlg, self.sel = 0, None, [("t1", "초안"), ("t2", "초안")], False, False

    def wait_for_timeout(self, ms):
        self.waits += 1
        if self.removed_at is not None and self.waits >= self.removed_at and len(self.rows) == 2:
            self.rows.pop(0)

    def locator(self, sel):
        p = self
        if sel == "tbody tr":
            class R:
                def count(s): return len(p.rows)
                def nth(s, i):
                    t, st = p.rows[i]

                    class Row:
                        def inner_text(s2): return f"0:10\n{t}\n{st}"
                        def locator(s2, q):
                            class C:
                                first = None
                                def click(s3, **kw): setattr(p, "sel", True)
                            C.first = C()
                            return C()
                    return Row()
            return R()
        if sel.startswith("text=클립을 삭제할까요"):
            class D:
                def count(s): return 1 if p.dlg else 0
            return D()
        raise AssertionError(sel)

    def get_by_text(self, text, exact=False):
        p = self

        class B:
            def click(s, **kw):
                if p.dlg:
                    p.dlg = False
                    p.removed_at = p.waits + 3             # 3번 기다려야 목록 갱신
                elif p.sel:
                    p.dlg = True
        b = B()
        b.first = b.last = b
        return b


def test_delete_waits_for_slow_refresh():
    p = SlowPage()
    r = dc.delete_draft_clips(p, user_ok=True, limit=1)
    assert r["deleted"] == ["t1"], r
