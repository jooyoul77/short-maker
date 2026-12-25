import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import event_router as er  # noqa: E402


def ev(**kw):
    base = {"event_id": "e1", "ts": "2026-12-25T10:00:00", "source": "worker", "type": "info",
            "task_id": "t1", "summary_3lines": ["a", "b"], "artifacts": [], "suggested_next": ""}
    base.update(kw)
    return base


def test_valid():
    assert er.validate_event(ev())["event_id"] == "e1"


@pytest.mark.parametrize("bad", [
    {"event_id": ""}, {"type": "weird"}, {"summary_3lines": ["1", "2", "3", "4"]},
    {"artifacts": "x"}, {"ts": "yesterday"}, {"suggested_next": 3},
])
def test_invalid(bad):
    with pytest.raises(er.SchemaError):
        er.validate_event(ev(**bad))


def test_missing_key():
    e = ev()
    del e["source"]
    with pytest.raises(er.SchemaError):
        er.validate_event(e)


def test_dedup_per_adapter(tmp_path):
    calls = []
    ok = lambda e, t: (calls.append("a"), {"ok": True})[1]
    bad = lambda e, t: {"ok": False, "error": "x"}
    dp = tmp_path / "d.json"
    r1 = er.dispatch(ev(), {"a": ok, "b": bad}, dp)
    assert r1["results"]["a"]["ok"] and not r1["results"]["b"]["ok"]
    r2 = er.dispatch(ev(), {"a": ok, "b": bad}, dp)
    assert r2["results"]["a"]["error"] == "duplicate" and calls == ["a"]
    assert json.loads(dp.read_text())["e1"] == ["a"]  # 실패한 b 는 재시도 가능


def test_adapter_exception_isolated(tmp_path):
    def boom(e, t):
        raise RuntimeError("x")
    r = er.dispatch(ev(), {"boom": boom, "ok": lambda e, t: {"ok": True}}, tmp_path / "d.json")
    assert r["results"]["ok"]["ok"] and r["results"]["boom"]["error"] == "RuntimeError"


def test_done_artifacts(tmp_path):
    f = tmp_path / "x.mp4"
    f.write_bytes(b"abc")
    assert er.first_judgement(ev(type="done", artifacts=[str(f)]))["verdict"] == "PASS"
    assert er.first_judgement(ev(type="done", artifacts=[str(tmp_path / "no.mp4")]))["verdict"] == "FAIL"
    empty = tmp_path / "e.mp4"
    empty.write_bytes(b"")
    assert er.first_judgement(ev(type="done", artifacts=[str(empty)]))["verdict"] == "FAIL"


@pytest.mark.parametrize("msg,tag", [
    (["Connection timed out"], "retryable_local"),
    (["유튜브 로그인 풀림"], "need_human"),
    (["Traceback KeyError foo"], "need_claude"),
])
def test_triage(msg, tag):
    assert er.first_judgement(ev(type="error", summary_3lines=msg))["tag"] == tag


def test_stuck_unknown_needs_claude():
    assert er.first_judgement(ev(type="stuck", summary_3lines=["멈춤"]))["tag"] == "need_claude"


def test_pickle_only_direct_topics(monkeypatch):
    monkeypatch.delenv("PICKLE_WEBHOOK_URL", raising=False)
    r = er.pickle_webhook_adapter(ev(type="done"), "t")      # chat 토픽 → 직통 아님
    assert r["skipped"] and not r["ok"]


def test_pickle_tag_and_file(monkeypatch, tmp_path):
    monkeypatch.delenv("PICKLE_WEBHOOK_URL", raising=False)
    monkeypatch.setattr(er, "PICKLE_DIR", tmp_path)
    assert er.pickle_webhook_adapter(ev(type="error"), "t")["ok"]
    assert er.pickle_webhook_adapter(ev(type="publish", event_id="e2"), "t")["ok"]
    log = (tmp_path / "latest.log").read_text(encoding="utf-8")
    assert "[EVENT_ALERT]" in log and "[EVENT_DONE]" in log


def test_five_topic_routing(monkeypatch):
    for i, k in enumerate(("ALERTS", "PREVIEW", "PUBLISH", "OPS", "CHAT"), 1):
        monkeypatch.setenv(f"TG_TOPIC_{k}", str(i))
    f = lambda **k: er.topic_thread_id(ev(**k))
    assert (f(type="error"), f(type="stuck"), f(type="warn")) == (1, 1, 1)
    assert f(type="preview") == 2 and f(type="publish") == 3
    assert f(type="ops") == 4 and f(type="done") == 5


def test_flood_suppressed(tmp_path):
    p = tmp_path / "d.json"
    n = []
    ok = lambda e, t: (n.append(1), {"ok": True})[1]
    er.dispatch(ev(type="error", event_id="a1"), {"x": ok}, p)
    r = er.dispatch(ev(type="error", event_id="a2"), {"x": ok}, p)   # 같은 내용·다른 id
    assert len(n) == 1 and r["results"]["flood"]["error"] == "flood_suppressed"
    er.dispatch(ev(type="done", event_id="a3"), {"x": ok}, p)        # done 은 폭주 대상 아님
    assert len(n) == 2


def test_smoke_event_valid():
    assert er.validate_event(er.smoke_event())["event_id"] == "smoke_20261225_001"


def test_info_excluded_from_telegram():
    r = er.telegram_adapter(ev(type="info"), "x")
    assert r["skipped"] and r["error"] == "type_excluded"


def test_topic_unset_is_default(monkeypatch):
    for k in er.TOPIC_ENV.values():
        monkeypatch.delenv(k, raising=False)
    assert er.topic_thread_id(ev(topic="video")) is None
    monkeypatch.setenv("TG_TOPIC_VIDEO", "42")
    assert er.topic_thread_id(ev(topic="video")) == 42
    assert er.topic_thread_id(ev(topic="nope")) is None


def test_emit_event_never_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(er, "dispatch", boom)
    er.emit_event("done", "t1", ["a"], wait=True)


def test_new_topics_default_and_fallback(monkeypatch):
    for k in er.TOPIC_ENV.values():
        monkeypatch.delenv(k, raising=False)
    assert er.topic_thread_id(ev(type="error")) is None          # 미설정 → 기본 방
    monkeypatch.setenv("TG_TOPIC_ALERTS", "7")
    monkeypatch.setenv("TG_TOPIC_OPS", "9")
    assert er.topic_thread_id(ev(type="error")) == 7
    assert er.topic_thread_id(ev(type="stuck")) == 7
    assert er.topic_thread_id(ev(type="done")) is None           # CHAT 미설정
    assert er.topic_thread_id(ev(topic="s10")) == 9              # 구 키 → OPS 폴백
