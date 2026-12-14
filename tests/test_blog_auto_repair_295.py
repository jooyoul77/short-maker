"""#295 길이·제목 1회 보완(repair). 네트워크 0."""
import json

from blog_auto import config, draft, feedback

BASE = {"title": "로봇청소기 단점 비교", "keyword": "로봇청소기", "table_rows": [["a", "b"]], "tags": ["a", "b", "c", "d", "e"], "fact_used": []}


def run(monkeypatch, bodies, *, ck_seq=None, rv=None, ck_fn=None):
    calls = []

    def gen(prompt, config=None):
        calls.append(prompt)
        i = min(len(calls) - 1, len(bodies) - 1)
        return {"text": json.dumps(dict(BASE, body_markdown=bodies[i]), ensure_ascii=False), "error": None}

    def fake_checks(d, slot, fb, facts, **kw):
        return ck_fn(d)

    monkeypatch.setattr(draft.checks, "run_checks", fake_checks)
    monkeypatch.setattr(draft.inventory, "stamp_subids_in_draft", lambda d, s: 0)
    out = draft.make_draft("naver_1030", {"kind": "info", "theme": "", "vol": ""}, {"keyword": "로봇청소기"}, feedback.load(),
                           gen=gen, review=lambda *a, **k: rv)
    return out, calls


def _len_ck(d):
    n = len(d["body_markdown"])
    if n < 400:
        return {"block": [{"rule_id": "CHK-LEN", "check": "length", "msg": f"글자수 {n}자 (허용 400~600)"}], "warn": []}
    return {"block": [], "warn": []}


def test_repair_succeeds_third_call(monkeypatch):
    out, calls = run(monkeypatch, ["가" * 370, "가" * 370, "가" * 480], ck_fn=_len_ck)
    assert out["status"] == "ok" and len(calls) == 3 and out["revisions"] == 2


def test_repair_still_short_review_failed(monkeypatch):
    out, calls = run(monkeypatch, ["가" * 370], ck_fn=_len_ck)
    assert out["status"] == "review_failed" and len(calls) == 3


def test_repair_new_number_blocks(monkeypatch):
    def ck(d):
        n = len(d["body_markdown"])
        if n < 400:
            return {"block": [{"rule_id": "CHK-LEN", "check": "length", "msg": f"글자수 {n}자 (허용 400~600)"}], "warn": []}
        return {"block": [{"rule_id": "CHK-NUM", "check": "number_grounding", "msg": "근거 없는 숫자 99"}], "warn": []}
    out, calls = run(monkeypatch, ["가" * 370, "가" * 370, "가" * 480], ck_fn=ck)
    assert out["status"] == "fact_check_failed" and len(calls) == 3


def test_title_mismatch_triggers_one_repair(monkeypatch):
    rv = {"violations": [], "muse": {"title_topic": "mismatch"}}
    out, calls = run(monkeypatch, ["가" * 500], ck_fn=lambda d: {"block": [], "warn": []}, rv=rv)
    assert out["status"] == "ok" and len(calls) == 2
