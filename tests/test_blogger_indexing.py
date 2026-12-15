import json

import pytest

from studio.tools import blogger_indexing as bi


def feed(n):
    return {"feed": {"entry": [{"title": {"$t": f"t{i}"}, "published": {"$t": f"2026-12-{10 + i:02d}T00:00:00"},
                                "link": [{"rel": "alternate", "href": f"https://{bi.BLOG}/2026/12/p{i}.html"}]} for i in range(n)]}}


@pytest.fixture(autouse=True)
def root(tmp_path, monkeypatch):
    monkeypatch.setenv("BLOGGER_INDEX_ROOT", str(tmp_path))
    monkeypatch.setattr(bi, "key_path", lambda: None)
    return tmp_path


def test_state_idempotent_and_mirror(root):
    s = bi.load_state()
    bi.save_state(s)
    a = bi.state_paths()[0].read_text(encoding="utf-8")
    bi.save_state(bi.load_state())
    b = json.loads(bi.state_paths()[0].read_text(encoding="utf-8"))
    assert json.loads(a)["items"] == b["items"] == []
    assert bi.state_paths()[1].exists() and (root / "data" / "blogger_indexed.json").exists()


def test_diff_preserves_status():
    st, new = bi.do_diff(lambda u: feed(3))
    assert new == 3 and st["counts"]["pending"] == 3
    st["items"][0]["status"] = "submitted"
    st["items"][0]["submit_count"] = 1
    bi.save_state(st)
    st2, new2 = bi.do_diff(lambda u: feed(3))
    assert new2 == 0 and len(st2["items"]) == 3
    assert st2["counts"]["submitted"] == 1 and st2["items"][0]["submit_count"] == 1


def test_diff_network_fail_rc4(monkeypatch):
    bi.do_diff(lambda u: feed(1))
    p = bi.state_paths()[0]
    before = (p.stat().st_mtime_ns, p.read_text(encoding="utf-8"))
    def bad(u):
        raise OSError("down")
    monkeypatch.setattr(bi, "_http_json", bad)
    assert bi.main(["diff"]) == 4
    assert (p.stat().st_mtime_ns, p.read_text(encoding="utf-8")) == before


def test_submit_dry_no_network(capsys):
    bi.do_diff(lambda u: feed(3))
    assert bi.main(["submit", "--dry"]) == 0
    assert "제출 대상 3건" in capsys.readouterr().out


def test_submit_no_key_rc3(capsys):
    bi.do_diff(lambda u: feed(1))
    assert bi.main(["submit"]) == 3
    out = capsys.readouterr().out
    for n in ("1) GCP", "2) IAM", "3) Search Console", "4) studio/.env", "색인 보장"):
        assert n in out


def test_submit_max_and_sleep():
    bi.do_diff(lambda u: feed(5))
    sleeps, urls = [], []
    r = bi.do_submit(2, publisher=lambda u: (urls.append(u) or (200, "{}")), sleep=sleeps.append)
    assert r["submitted"] == 2 and len(urls) == 2 and len(sleeps) >= 1
    c = bi.load_state()
    assert c["counts"]["submitted"] == 2 and c["counts"]["pending"] == 3
    assert all(i["submit_count"] == 1 for i in c["items"] if i["status"] == "submitted")


def test_429_stops_and_keeps_pending():
    bi.do_diff(lambda u: feed(4))
    calls = []
    def pub(u):
        calls.append(u)
        return (200, "") if len(calls) == 1 else (429, "quota")
    r = bi.do_submit(10, publisher=pub, sleep=lambda s: None)
    assert r["quota_exhausted"] and len(calls) == 2
    c = bi.load_state()
    assert c["counts"]["submitted"] == 1 and c["counts"]["pending"] == 3
    assert c["last_run"]["quota_exhausted"] is True


def test_403_continues():
    bi.do_diff(lambda u: feed(3))
    r = bi.do_submit(10, publisher=lambda u: (403, "no"), sleep=lambda s: None)
    assert r["errors"] == 3 and bi.load_state()["counts"]["error"] == 3


def test_submit_one_no_key():
    assert bi.submit_one(f"https://{bi.BLOG}/2026/12/a.html") == {"skipped": "no_key"}


def test_selftest(root):
    assert bi.main(["--selftest"]) == 0
