"""#334 클로드 한도 감지·백업 전환. 실제 claude·네트워크 없음."""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from studio import fallback_coder, worker as w

LIMIT_JSON = json.dumps({"is_error": True, "api_error_status": 429,
                         "result": "You've hit your 5-hour limit · resets 3:45pm"})


def check(rc, stdout, stderr=""):
    text, meta = w.parse_claude_output(stdout)
    return w.is_claude_limit(rc, text, stderr, meta)


@pytest.mark.parametrize("rc,out", [
    (1, "Claude AI usage limit reached|1723000000"), (1, LIMIT_JSON), (1, "5-hour limit reached ∙ resets 6pm"),
    (1, "Weekly limit reached"), (1, "API error: rate_limit_error"), (1, "quota exceeded")])
def test_limit_positive(rc, out):
    assert check(rc, out)


def test_limit_false_positive_guard():
    assert not check(0, json.dumps({"result": "added backoff for rate limit", "is_error": False}))
    assert not check(0, "added backoff for rate limit, usage limit reached")
    assert not check(1, "SyntaxError")


def test_parse_reset_minutes():
    now = datetime(2026, 12, 15, 15, 0)            # 화요일
    assert w.parse_reset_minutes("resets 3:45pm", now) == 46
    assert w.parse_reset_minutes("resets 2:00pm", now) == w.CLAUDE_LIMIT_MAX_MIN   # 다음 날 → 상한
    assert w.parse_reset_minutes("resets Mon 12:00am", now) == w.CLAUDE_LIMIT_MAX_MIN
    assert w.parse_reset_minutes("그냥 문장", now) is None


def test_note_and_active(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "LOG_DIR", tmp_path)
    assert w.limit_active() is None
    st = w.note_limit("You've hit your limit · resets 3:45pm")
    assert w.limit_active()["reset_hint"] == st["reset_hint"]
    old = dict(st, until=(datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S"))
    (tmp_path / "claude_limit.json").write_text(json.dumps(old), encoding="utf-8")
    assert w.limit_active() is None and not (tmp_path / "claude_limit.json").exists()


class Env:
    def __init__(self, tmp_path, monkeypatch, run_out=None):
        self.q = tmp_path / "q"
        self.q.mkdir()
        (tmp_path / "logs").mkdir()
        monkeypatch.setattr(w, "LOG_DIR", tmp_path / "logs")
        monkeypatch.setattr(w, "claude_logged_in", lambda fh: True)
        monkeypatch.setattr(w, "snapshot", lambda *a, **k: True)
        monkeypatch.setattr(w, "claude_cmd", lambda *a, **k: ["claude", "--model", "x"])   # claude_cmd 가 task_name·text 인자를 받게 됨
        monkeypatch.setattr(w, "claude_env", lambda: {})
        self.claude_calls, self.fb_calls = [], []
        out = run_out

        def fake_run(*a, **k):
            self.claude_calls.append(k.get("input"))
            return SimpleNamespace(returncode=1, stdout=out or LIMIT_JSON, stderr="")
        monkeypatch.setattr(w, "run_bounded", fake_run)

        def fake_fb(task, **k):
            self.fb_calls.append(task)
            return {"ok": True, "provider": "fake", "model": "m", "turns": 1, "seconds": 1.0,
                    "label": "[fallback-coder: fake/m]", "steps": [{"turn": 1, "tool": "done", "args": {}, "obs": ""}],
                    "error": "", "diff": ""}
        monkeypatch.setattr(fallback_coder, "run", fake_fb)
        monkeypatch.setattr(fallback_coder, "available", lambda: (True, "fake"))
        monkeypatch.setenv("CLAUDE_FALLBACK", "1")

    def task(self, text="원문 지시서"):
        f = self.q / "claude_task_9_x.txt"
        f.write_text(text, encoding="utf-8")
        res = {}
        ok = w.process_task(self.q, f, open(self.q / "log.txt", "w", encoding="utf-8"), result=res)
        return ok, res


def test_limit_switches_to_fallback(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    ok, res = e.task()
    assert ok is True and e.fb_calls == ["원문 지시서"] and len(e.claude_calls) == 1
    assert "[fallback-coder:" in next((e.q / "done").glob("*_result.log")).read_text(encoding="utf-8")
    assert res["fallback"] == "[fallback-coder: fake/m]"


def test_active_state_skips_claude(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    w.note_limit("resets 3:45pm")
    ok, _ = e.task()
    assert ok is True and e.claude_calls == [] and len(e.fb_calls) == 1


def test_no_provider_releases(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    w.note_limit("resets 3:45pm")
    monkeypatch.setattr(fallback_coder, "available", lambda: (False, "키·로컬 모두 없음"))
    ok, res = e.task()
    assert ok is False and res["executed"] is False and e.claude_calls == [] and e.fb_calls == []
    assert (e.q / "claude_task_9_x.txt").exists()


def test_fallback_off_keeps_old_behavior(tmp_path, monkeypatch):
    e = Env(tmp_path, monkeypatch)
    monkeypatch.setenv("CLAUDE_FALLBACK", "0")
    ok, res = e.task()
    assert ok is False and e.fb_calls == [] and res["executed"] is True and "claude 종료 코드 1" in res["reason"]
    assert (e.q / "failed" / "claude_task_9_x_error.log").exists()
