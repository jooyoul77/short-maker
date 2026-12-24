import json, sys
from pathlib import Path
import pytest
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import planner, skill_runner, action_backend as ab


class FakeBackend(ab.ActionBackend):
    name = "fake"
    def __init__(self, fail_at=None): self.log, self.fail_at = [], fail_at
    def execute(self, a):
        ab.safety_check(a)
        if self.fail_at == len(self.log): raise ab.StepFailed("boom")
        self.log.append(a["op"]); return {}


def test_skill_replay_zero_tokens(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_runner, "EVENTS", tmp_path / "e.jsonl")
    fb = FakeBackend()
    res = skill_runner.run_skill("coupang_save_html", backend=fb)
    assert res["ok"] and fb.log[0] == "backup_existing" and fb.log[-1] == "wait_file"
    lines = (tmp_path / "e.jsonl").read_text(encoding="utf-8").splitlines()
    assert all(json.loads(l)["event"] for l in lines)


def test_skill_step_fail_logged(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_runner, "EVENTS", tmp_path / "e.jsonl")
    res = skill_runner.run_skill("coupang_save_html", backend=FakeBackend(fail_at=2))
    assert not res["ok"] and res["step"] == 2


def test_params_substituted():
    assert skill_runner.subst({"u": "x/${pid}"}, {"pid": "1"}) == {"u": "x/1"}


def test_safety_blocks_payment():
    with pytest.raises(ab.SafetyStop):
        ab.safety_check({"op": "press", "text": "결제하기"})


def test_planner_escalates_after_2_failures():
    pl = planner.Planner("g", llm=lambda m: "not json")
    with pytest.raises(planner.Escalate):
        pl.next_action({})
    assert pl.fails == 2


def test_planner_recovers():
    outs = iter(["garbage", '{"action":{"op":"sleep","sec":1},"done":false}'])
    pl = planner.Planner("g", llm=lambda m: next(outs))
    assert pl.next_action({})["action"]["op"] == "sleep"


def test_skill_ops_valid():
    sk = skill_runner.load_skill("coupang_save_html")
    assert all(s["op"] in ab.OPS for s in sk["steps"])
