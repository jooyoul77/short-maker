import time

from Test.parallel_orch import fast_approval as fa


def _entry(i="econ_youtube_a", qa=True):
    return {"id": i, "kind": "econ_youtube", "qa": {"qa_pass": qa, "problems": []}}


def _enq(entry):
    return lambda kind, queue_dir=None, **kw: (entry, [] if entry else ["bad"])


def test_success_sends_once_and_fast(tmp_path):
    sent = []
    r = fa.register_and_send("econ_youtube", "a", {}, dry_run=False, queue_dir=tmp_path,
                             enqueue=_enq(_entry()), send=lambda e: sent.append(e["id"]) or True)
    assert r["ok"] and r["qa_pass"] and r["id"] == "econ_youtube_a" and r["elapsed_ms"] < 1000
    assert sent == ["econ_youtube_a"] and (tmp_path / "econ_youtube_a.json").exists()


def test_qa_fail_blocks(tmp_path):
    sent = []
    r = fa.register_and_send("econ_youtube", "a", {}, dry_run=False, queue_dir=tmp_path,
                             enqueue=lambda k, queue_dir=None, **kw: (None, ["영상 없음"]), send=lambda e: sent.append(1))
    assert not r["ok"] and not r["qa_pass"] and r["reason"] == "qa_failed" and not sent
    r2 = fa.register_and_send("econ_youtube", "a", {}, dry_run=False, queue_dir=tmp_path,
                              enqueue=_enq(_entry(qa=False)), send=lambda e: sent.append(1))
    assert not r2["ok"] and not sent and not list(tmp_path.iterdir())


def test_duplicate_blocked(tmp_path):
    sent = []
    kw = dict(dry_run=False, queue_dir=tmp_path, enqueue=_enq(_entry()), send=lambda e: sent.append(1) or True)
    assert fa.register_and_send("econ_youtube", "a", {}, **kw)["ok"]
    r = fa.register_and_send("econ_youtube", "a", {}, **kw)
    assert not r["ok"] and r["reason"] == "duplicate" and len(sent) == 1


def test_dry_run_touches_nothing(tmp_path):
    sent = []
    r = fa.register_and_send("econ_youtube", "a", {}, queue_dir=tmp_path, enqueue=_enq(_entry()),
                             send=lambda e: sent.append(1))
    assert r["ok"] and r["dry_run"] and r["reason"] == "dry_run" and not sent and not list(tmp_path.iterdir())
