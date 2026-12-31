"""피클 창 전달 안정화 계약(docs/specs/pickle_delivery.md). 구현 tools/pickle_delivery.py 는 free_chain."""
import json

import pytest

pd = pytest.importorskip("tools.pickle_delivery")


def _typer(results):
    calls = []

    def f(line):
        calls.append(line)
        r = results[min(len(calls) - 1, len(results) - 1)]
        if isinstance(r, Exception):
            raise r
        return r
    f.calls = calls
    return f


def test_deliver_retries_then_succeeds_with_backoff():
    sleeps = []
    t = _typer([RuntimeError("element not found"), False, True])
    r = pd.deliver("안녕", t, retries=3, backoff=5, sleep=sleeps.append)
    assert r.ok and r.attempts == 3 and len(t.calls) == 3 and sleeps == [5, 5]     # 마지막 성공 뒤에는 안 쉰다


def test_deliver_gives_up_after_retries():
    sleeps = []
    t = _typer([RuntimeError("x")])
    r = pd.deliver("안녕", t, retries=3, backoff=5, sleep=sleeps.append)
    assert not r.ok and r.attempts == 3 and sleeps == [5, 5] and r.reason


def test_cursor_roundtrip_missing_and_corrupt(tmp_path):
    p = tmp_path / "cur.json"
    assert pd.load_cursor(p) == 0
    pd.save_cursor(p, 12)
    assert pd.load_cursor(p) == 12
    p.write_text("{깨진", encoding="utf-8")
    assert pd.load_cursor(p) == 0


def _m(i, frm="owner"):
    return {"id": i, "from": frm, "type": "note", "text": f"t{i}"}


def test_pending_only_owner_after_cursor_in_order():
    msgs = [_m(5, "pickle"), _m(3), _m(1), _m(4, "worker_claude"), _m(2)]
    assert [m["id"] for m in pd.pending_for_pickle(msgs, 1)] == [2, 3]


def test_flush_advances_cursor_and_stops_at_first_failure(tmp_path):
    cur = tmp_path / "cur.json"
    msgs = [_m(1), _m(2), _m(3)]
    # 1 성공, 2 는 3회 모두 실패 → 3 은 시도조차 하지 않는다
    t = _typer([True, RuntimeError("x"), RuntimeError("x"), RuntimeError("x"), True])
    out = pd.flush(msgs, cur, t, retries=3, backoff=0, sleep=lambda s: None)
    assert out == {"sent": [1], "failed_id": 2}
    assert pd.load_cursor(cur) == 1
    assert len(t.calls) == 4
    # 재기동 후: 커서 1 이후만(2, 3)을 다시 시도
    t2 = _typer([True])
    out2 = pd.flush(msgs, cur, t2, retries=3, backoff=0, sleep=lambda s: None)
    assert out2 == {"sent": [2, 3], "failed_id": None} and pd.load_cursor(cur) == 3
    assert len(t2.calls) == 2


def test_flush_with_nothing_pending_does_nothing(tmp_path):
    cur = tmp_path / "cur.json"
    pd.save_cursor(cur, 3)
    t = _typer([True])
    assert pd.flush([_m(1), _m(3)], cur, t) == {"sent": [], "failed_id": None}
    assert t.calls == []                                                          # 빈 대기는 창을 건드리지 않는다
    assert json.loads(cur.read_text(encoding="utf-8")) == {"last_sent_id": 3}


def test_seed_cursor_skips_history_once_and_select_does_not_count_as_sent(tmp_path):
    cur = tmp_path / "cur.json"
    msgs = [_m(1), _m(2), _m(3)]
    assert pd.seed_cursor_if_missing(msgs, cur) is True and pd.load_cursor(cur) == 3      # 과거 글은 다시 보내지 않는다
    assert pd.seed_cursor_if_missing(msgs, cur) is False                                   # 이미 있으면 그대로
    cur2 = tmp_path / "cur2.json"
    t = _typer([True])
    out = pd.flush([_m(1), _m(2)], cur2, t, select=lambda m: m["id"] == 2)
    assert out == {"sent": [2], "failed_id": None} and len(t.calls) == 1 and pd.load_cursor(cur2) == 2
