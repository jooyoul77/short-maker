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


# ── 2/3: 신규 스킬 3종 스키마·파라미터 검증(드라이런, 실제 실행 없음) ──
NEW = ["coupang_reviews_save", "blogger_draft_delete", "naver_safe_draft"]


@pytest.mark.parametrize("name", NEW + ["coupang_save_html"])
def test_new_skills_schema(name):
    sk = skill_runner.load_skill(name)
    assert {"name", "goal", "params", "steps"} <= sk.keys() and sk["name"] == name
    assert all(s["op"] in ab.OPS for s in sk["steps"])
    params = dict(sk["params"])
    for k, v in params.items():  # REQUIRED 는 더미값 주입 후 치환 가능해야 함
        if v == "REQUIRED": params[k] = "1234567"
    for _ in range(2):
        params = {k: skill_runner.subst(v, params) if isinstance(v, str) else v for k, v in params.items()}
    for s in sk["steps"]:
        ab.safety_check(skill_runner.subst(s, params))  # 금지어(발행 등) 없음


def test_coupang_reviews_replay_fake(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_runner, "EVENTS", tmp_path / "e.jsonl")
    fb = FakeBackend()
    assert skill_runner.run_skill("coupang_reviews_save", backend=fb)["ok"]
    assert "bg_click" in fb.log and fb.log[-1] == "wait_file"


def test_blogger_requires_ids_and_never_publishes(tmp_path, monkeypatch):
    sk = skill_runner.load_skill("blogger_draft_delete")
    assert sk["guards"]["required"] == ["blog_id", "post_id", "expect_title"]
    assert sk["guards"]["dry_run_default"] is True
    assert "${post_id}" in sk["params"]["url"] and "${blog_id}" in sk["params"]["url"]
    assert sum(s["op"] == "bg_expect" for s in sk["steps"]) >= 2  # 제목 2중 확인


def test_naver_never_clicks_publish():
    sk = skill_runner.load_skill("naver_safe_draft")
    clicks = [s.get("name", "") for s in sk["steps"] if s["op"] == "bg_click"]
    assert "저장" in clicks and not any(b in c for c in clicks for b in ("발행", "publish", "등록"))


def test_guards_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_runner, "EVENTS", tmp_path / "e.jsonl")
    fb = FakeBackend()
    assert not skill_runner.run_skill("blogger_draft_delete", backend=fb)["ok"]  # REQUIRED 미입력
    assert not skill_runner.run_skill("blogger_draft_delete", {"blog_id": "1", "post_id": "x9", "expect_title": "t"}, backend=fb)["ok"]
    r = skill_runner.run_skill("blogger_draft_delete", {"blog_id": "1", "post_id": "2", "expect_title": "t"}, backend=fb)
    assert r.get("dry_run") and fb.log == []
    assert not skill_runner.run_skill("naver_safe_draft", backend=fb)["ok"]
