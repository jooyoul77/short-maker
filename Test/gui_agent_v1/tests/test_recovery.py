import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import recovery, skill_runner, action_backend as ab


class Fb(ab.ActionBackend):
    """잘못된 선택자(name=WRONG)는 실패. fixable=False 면 보정판도 실패."""
    name = "fake"

    def __init__(self, fixable=True):
        self.calls, self.fixable = [], fixable

    def execute(self, a):
        self.calls.append(a)
        if a["op"] == "bg_click" and (a.get("name") != "OK" or not self.fixable):
            raise ab.StepFailed("element not found: " + str(a.get("name")))
        return {}


def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(skill_runner, "EVENTS", tmp_path / "e.jsonl")
    monkeypatch.setattr(skill_runner, "SKILLS", tmp_path)
    monkeypatch.setattr(recovery, "save_failure_shot", lambda capture=None: str(tmp_path / "shot.png"))
    (tmp_path / "bad.json").write_text(json.dumps({"name": "bad", "steps": [
        {"op": "sleep", "sec": 0}, {"op": "bg_click", "title": "X", "name": "WRONG"}]}), encoding="utf-8")
    return lambda: [json.loads(l) for l in (tmp_path / "e.jsonl").read_text(encoding="utf-8").splitlines()]


def test_one_recovery_passes_and_logs_candidate(tmp_path, monkeypatch):
    ev = _setup(tmp_path, monkeypatch)
    fb = Fb()
    res = skill_runner.run_skill("bad", backend=fb, relocate_fn=lambda act: {**act, "name": "OK"})
    assert res["ok"]
    cand = tmp_path / "bad.candidates.jsonl"
    assert json.loads(cand.read_text(encoding="utf-8").splitlines()[0])["new"]["name"] == "OK"
    orig = json.loads((tmp_path / "bad.json").read_text(encoding="utf-8"))["steps"][1]["name"]
    assert orig == "WRONG"  # 원본 스킬은 덮어쓰지 않는다
    assert any(e["event"] == "recovery_ok" for e in ev())


def test_two_failures_abort_with_gui_infra_log(tmp_path, monkeypatch):
    ev = _setup(tmp_path, monkeypatch)
    fb = Fb(fixable=False)
    res = skill_runner.run_skill("bad", backend=fb, relocate_fn=lambda act: {**act, "name": "STILL_BAD"})
    assert not res["ok"] and res["artifact"].endswith("shot.png")
    assert sum(1 for c in fb.calls if c["op"] == "bg_click") == 2  # 원본 1 + 재시도 1, 무한루프 없음
    a = [e for e in ev() if e["event"] == "gui_abort"][0]
    assert a["domain"] == "gui_infra" and a["status"] == "fail" and a["reason_code"] and a["artifact"]
    assert not (tmp_path / "bad.candidates.jsonl").exists()


def test_relocate_uses_uia_elements_and_llm():
    snap = {"found": True, "elements": [{"type": "ButtonControl", "name": "저장", "id": "b1", "rect": [0, 0, 10, 10]}]}
    n = recovery.relocate({"op": "bg_click", "title": "X", "name": "WRONG"}, snapshot=lambda t: snap,
                          llm=lambda m: '{"index": 0}')
    assert n["id"] == "b1" and "name" not in n
    c = recovery.relocate({"op": "click", "title": "X", "x": 1, "y": 1}, snapshot=lambda t: snap,
                          llm=lambda m: '{"index": 0}')
    assert (c["x"], c["y"]) == (5, 5)
