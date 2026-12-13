from pathlib import Path

from blog_auto import publish_naver as pn


class Runner:
    def __init__(self, *results):
        self.results, self.calls = list(results), 0

    def __call__(self, ms):
        self.calls += 1
        return self.results[min(self.calls - 1, len(self.results) - 1)]


OK = {"code": 0, "report": {"ok": True, "url": "https://blog.naver.com/ohjooyoul/1"}}
LOGIN = {"code": 2, "report": {"status": "needs_login", "ok": False}}
CAPTCHA = {"code": 1, "report": {"ok": False, "error": "자동입력 방지 문자를 입력"}}
FAIL = {"code": 1, "report": {"ok": False, "error": "주소 미변경"}}
NORSS = lambda: []


def go(r, rss=NORSS, title="제목"):
    return pn.publish(Path("x.md"), title, "kw", runner=r, rss=rss)


def test_success_single_call():
    r = Runner(OK)
    out = go(r)
    assert out["state"] == "published" and r.calls == 1 and out["url"].endswith("/1")


def test_needs_login_zero_retry():
    r = Runner(LOGIN)
    out = go(r)
    assert (out["state"], out["error_code"], r.calls) == ("failed", "needs_login", 1)


def test_captcha_zero_retry():
    r = Runner(CAPTCHA)
    out = go(r)
    assert (out["error_code"], r.calls) == ("captcha_detected", 1)


def test_generic_failure_retries_once():
    r = Runner(FAIL, FAIL, OK)
    out = go(r)
    assert (out["state"], out["error_code"], out["attempts"], r.calls) == ("failed", "publish_failed", 2, 2)


def test_retry_then_success():
    r = Runner(FAIL, OK)
    assert go(r)["state"] == "published" and r.calls == 2


def test_rss_duplicate_blocks_publish():
    r = Runner(OK)
    out = go(r, rss=lambda: ["제목"])
    assert out["state"] == "already_published" and r.calls == 0


def test_rss_dup_after_failure_means_no_retry():
    seq = iter([[], ["제목"]])
    r = Runner(FAIL)
    out = go(r, rss=lambda: next(seq))
    assert out["state"] == "published" and r.calls == 1


def test_attempts_flag_added():
    import naver_blog_poster as nb
    assert nb.build_parser().parse_args(["--post", "a.md", "--publish", "--attempts", "1"]).attempts == 1
    assert nb.build_parser().parse_args(["--post", "a.md"]).attempts == 3
