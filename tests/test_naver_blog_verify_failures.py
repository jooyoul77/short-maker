import json
import urllib.error

import naver_blog_poster as nb


class _R:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_verify_alive():
    assert nb.verify_published_url("https://blog.naver.com/ohjooyoul/223000000001",
                                   opener=lambda *a, **k: _R(200), sleep=lambda s: None) is True


def test_verify_404_retries_then_false():
    calls = []

    def op(*a, **k):
        calls.append(1)
        raise urllib.error.HTTPError("u", 404, "nf", None, None)

    assert nb.verify_published_url("https://blog.naver.com/ohjooyoul/223000000001", opener=op,
                                   sleep=lambda s: None) is False
    assert len(calls) == 3


def test_verify_unknown_and_no_logno():
    def op(*a, **k):
        raise OSError("net")

    assert nb.verify_published_url("https://blog.naver.com/x/223000000001", opener=op, sleep=lambda s: None) is None
    assert nb.verify_published_url("https://blog.naver.com/x") is None


def test_record_failure(tmp_path):
    p = tmp_path / "f.jsonl"
    nb.record_failure({"mode": "publish", "status": "needs_login", "error": "e", "screenshot": "s.png"}, p)
    d = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    assert d["screenshot"] == "s.png" and d["cause"].startswith("needs_login")
