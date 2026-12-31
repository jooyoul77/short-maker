"""계약 테스트: docs/specs/dive_do.md. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import action_backend as ab  # noqa: E402
import dive_do as dd  # noqa: E402


class Fake:
    """execute 호출을 기록하고, script 에 따라 실패/정지를 흉내 낸다."""
    def __init__(self, script=None):
        self.calls = []
        self.script = list(script or [])

    def execute(self, act):
        self.calls.append(act)
        if self.script:
            r = self.script.pop(0)
            if isinstance(r, Exception):
                raise r
        return {}


def _run(steps, fake, **kw):
    return dd.run_steps(steps, fake, sleep=lambda s: None, clock=kw.pop("clock", iter(range(0, 1000)).__next__), **kw)


def test_validate_ok_and_problems():
    assert dd.validate_steps([{"op": "bg_click", "title": "Studio", "name": "저장"}]) == []
    assert dd.validate_steps([{"op": "zzz", "title": "a"}])                                  # 모르는 op
    assert dd.validate_steps([{"op": "bg_click", "name": "저장"}])                            # title 없음
    assert dd.validate_steps([{"op": "bg_click", "title": "a"}])                              # name/id 없음
    assert dd.validate_steps([{"op": "bg_type", "title": "a", "name": "제목"}])               # text 없음
    assert dd.validate_steps([{"op": "wait_for", "title": "a"}])                              # any 없음
    assert dd.validate_steps([{"op": "bg_read", "title": "a"}] * 31)                          # 31단계


def test_confirm_words_need_user_ok():
    bad = dd.validate_steps([{"op": "bg_click", "title": "Studio", "name": "삭제"}])
    assert bad and "사용자 확인" in " ".join(bad)
    assert dd.validate_steps([{"op": "bg_click", "title": "Studio", "name": "Publish now"}])   # 대소문자 무시
    assert dd.validate_steps([{"op": "bg_click", "title": "Studio", "name": "삭제", "user_ok": True}]) == []


def test_invalid_steps_execute_nothing():
    f = Fake()
    r = _run([{"op": "bg_click", "title": "Studio", "name": "삭제"}], f)
    assert r["ok"] is False and r["problems"] and f.calls == []


def test_runs_steps_and_strips_control_keys():
    f = Fake()
    r = _run([{"op": "bg_click", "title": "Studio", "name": "저장", "note": "x", "retries": 2, "verify": {"any": ["저장됨"]}}], f)
    assert r["ok"] is True and r["trace"] == [{"i": 1, "op": "bg_click", "ok": True, "tries": 1}]
    assert f.calls[0] == {"op": "bg_click", "title": "Studio", "name": "저장"}
    assert f.calls[1] == {"op": "bg_expect", "title": "Studio", "any": ["저장됨"]}


def test_retry_then_success():
    f = Fake([ab.StepFailed("x"), {}])
    r = _run([{"op": "bg_click", "title": "a", "name": "b", "retries": 1}], f)
    assert r["ok"] is True and r["trace"][0]["tries"] == 2


def test_fails_after_retries_and_stops():
    f = Fake([ab.StepFailed("a"), ab.StepFailed("b")])
    r = _run([{"op": "bg_click", "title": "a", "name": "b", "retries": 1}, {"op": "bg_read", "title": "a"}], f)
    assert r["ok"] is False and r["failed_at"] == 1 and len(r["trace"]) == 1
    assert r["trace"][0]["ok"] is False and "b" in r["trace"][0]["error"]
    assert len(f.calls) == 2                                  # 두 번째 단계는 실행 안 함


def test_verify_failure_fails_step():
    f = Fake([{}, ab.StepFailed("없음")])
    r = _run([{"op": "bg_click", "title": "a", "name": "b", "retries": 0, "verify": {"any": ["완료"]}}], f)
    assert r["ok"] is False and r["failed_at"] == 1


def test_safety_stop_halts_immediately():
    f = Fake([ab.SafetyStop("캡차")])
    r = _run([{"op": "bg_read", "title": "a"}, {"op": "bg_read", "title": "a"}], f)
    assert r["ok"] is False and r["stopped"] == "safety" and "캡차" in r["reason"] and len(f.calls) == 1


def test_wait_for_polls_until_success():
    f = Fake([ab.StepFailed("1"), ab.StepFailed("2"), {}])
    r = _run([{"op": "wait_for", "title": "a", "any": ["완료"], "timeout": 10, "interval": 1.0}], f)
    assert r["ok"] is True and len(f.calls) == 3 and all(c["op"] == "bg_expect" for c in f.calls)


def test_wait_for_times_out():
    f = Fake([ab.StepFailed("n")] * 50)
    r = _run([{"op": "wait_for", "title": "a", "any": ["완료"], "timeout": 3, "interval": 1.0}], f)
    assert r["ok"] is False and r["failed_at"] == 1 and 2 <= len(f.calls) <= 6


class FakeRunner:
    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def __call__(self, cmd, cwd=None, timeout_s=60):
        self.calls.append((cmd, cwd, timeout_s))
        return self.results.pop(0)


def _res(out="", err="", code=0, to=False):
    return {"stdout": out, "stderr": err, "exit_code": code, "timed_out": to, "blocked": None}


def test_term_run_ok_with_expect():
    rn = FakeRunner([_res(out="3 passed in 0.1s")])
    r = dd.run_steps([{"op": "term_run", "cmd": "pytest -q", "expect_any": ["PASSED", "3 passed"], "timeout": 30}],
                     Fake(), sleep=lambda s: None, runner=rn)
    assert r["ok"] is True and r["trace"][0]["exit_code"] == 0 and "3 passed" in r["trace"][0]["out"]
    assert rn.calls == [("pytest -q", None, 30)]


def test_term_run_fail_exit_expect_timeout():
    for res in (_res(code=1), _res(out="nothing"), _res(to=True)):
        rn = FakeRunner([res])
        r = dd.run_steps([{"op": "term_run", "cmd": "x", "expect_any": ["ok"], "retries": 0}], Fake(), sleep=lambda s: None, runner=rn)
        assert r["ok"] is False and r["failed_at"] == 1


def test_term_run_retry():
    rn = FakeRunner([_res(code=1), _res(out="fine")])
    r = dd.run_steps([{"op": "term_run", "cmd": "x", "retries": 1}], Fake(), sleep=lambda s: None, runner=rn)
    assert r["ok"] is True and r["trace"][0]["tries"] == 2


def test_term_validate_block_and_confirm():
    p = dd.validate_steps([{"op": "term_run", "cmd": "rd /s /q C:\\x", "user_ok": True}])
    assert p and "차단" in " ".join(p)                                       # user_ok 로도 못 푼다
    assert dd.validate_steps([{"op": "term_run", "cmd": "git push origin main"}])
    assert dd.validate_steps([{"op": "term_run", "cmd": "git push origin main", "user_ok": True}]) == []
    assert dd.validate_steps([{"op": "term_run", "cmd": ""}])
    assert dd.validate_steps([{"op": "term_run", "cmd": "echo hi"}]) == []   # title 불필요
    p2 = dd.validate_steps([{"op": "bg_type", "title": "터미널", "name": "입력", "text": "format c:"}])
    assert p2 and "차단" in " ".join(p2)


def test_term_blocked_cmd_never_runs():
    rn = FakeRunner([])
    r = dd.run_steps([{"op": "term_run", "cmd": "python approved_publish.py run"}], Fake(), sleep=lambda s: None, runner=rn)
    assert r["ok"] is False and r["problems"] and rn.calls == []


def test_report_and_notify():
    sent = []
    r = {"ok": True, "trace": [{"i": 1, "op": "term_run", "ok": True, "tries": 1}]}
    text = dd.report_and_notify(r, "점검", notifier=lambda t: sent.append(t) or True)
    assert text.startswith("✅ 다이브 점검") and sent == [text]

    def boom(_t):
        raise RuntimeError("tg down")
    assert dd.report_and_notify(r, "점검", notifier=boom) == text            # 알림 실패는 삼킨다
