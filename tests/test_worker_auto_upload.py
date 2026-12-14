"""#264 C — auto_upload 게이트(기본 꺼짐). subprocess 는 모두 가짜."""
import json
import subprocess
import types
from pathlib import Path

import pytest

from studio import worker


@pytest.fixture
def env(tmp_path, monkeypatch):
    q = tmp_path / "q"
    for d in ("orders", "processing", "rendered", "failed"):
        (q / d).mkdir(parents=True)
    work = tmp_path / "work"
    work.mkdir()
    (work / "x_final.mp4").write_bytes(b"v")
    (work / "x_meta.txt").write_text("m", encoding="utf-8")
    calls = []
    state = {"rc": 0}

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return types.SimpleNamespace(returncode=state["rc"], stdout="out", stderr="")
    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(worker, "quality_gate_ok", lambda *a, **k: True)
    monkeypatch.setattr(worker, "use_focus_short", lambda o: True)
    monkeypatch.setattr(worker, "run_focus_short", lambda *a, **k: {
        "final": (work / "x_final.mp4", "x_final.mp4"), "meta": (work / "x_meta.txt", "x_meta.txt")})
    return q, calls, state


def go(q, **order):
    o = {"output_name": "x", "title": "t", **order}
    f = q / "orders" / "x.json"
    f.write_text(json.dumps(o), encoding="utf-8")
    monkey_validate = lambda d: d
    worker.validate_order, saved = monkey_validate, worker.validate_order
    try:
        return worker.process(q, f, None)
    finally:
        worker.validate_order = saved


def test_no_flag_zero_calls(env):
    q, calls, _ = env
    assert go(q, littly_no="7") is True and calls == []
    assert not (q / "rendered" / "x_auto_upload.json").exists()


def test_flag_true_calls_once_with_args(env):
    q, calls, _ = env
    assert go(q, littly_no="7", auto_upload=True) is True
    assert len(calls) == 1
    c = calls[0]
    assert "youtube_uploader.py" in c and c[c.index("--channel") + 1] == "오늘의 리빙픽" and "--order" in c and "--force" not in c
    st = json.loads((q / "rendered" / "x_auto_upload.json").read_text(encoding="utf-8"))
    assert st["status"] == "uploaded"


def test_string_true_and_no_number_zero_calls(env):
    q, calls, _ = env
    assert go(q, littly_no="7", auto_upload="true") is True
    assert go(q, auto_upload=True) is True
    assert calls == []


def test_needs_login_still_success(env):
    q, calls, state = env
    state["rc"] = 2
    assert go(q, littly_no="7", auto_upload=True) is True
    st = json.loads((q / "rendered" / "x_auto_upload.json").read_text(encoding="utf-8"))
    assert st["status"] == "needs_login" and st["rc"] == 2
    assert (q / "rendered" / "x_final.mp4").exists()


def _alert_root(tmp_path, monkeypatch):
    from studio.queue import model
    monkeypatch.setattr(model, "ROOT", tmp_path / "alertroot")
    return tmp_path / "alertroot" / "queue" / "alerts" / "latest.json"


def test_pin_fail_recorded_295(env, tmp_path, monkeypatch):
    q, calls, state = env
    latest = _alert_root(tmp_path, monkeypatch)
    (worker.ROOT / "rendered").mkdir(exist_ok=True)
    rf = q / "rendered" / "x_upload_report.json"
    rf.write_text(json.dumps({"status": "published_pin_failed", "pin_fail": {"reason": "입력창 없음"}}), encoding="utf-8")
    monkeypatch.setattr(worker, "_queue_pin_retry", lambda *a, **k: None)
    go(q, littly_no="7", auto_upload=True)
    assert json.loads(latest.read_text(encoding="utf-8"))["kind"] == "pin_fail"


def test_upload_failed_recorded_295(env, tmp_path, monkeypatch):
    q, calls, state = env
    latest = _alert_root(tmp_path, monkeypatch)
    state["rc"] = 1
    go(q, littly_no="7", auto_upload=True)
    assert json.loads(latest.read_text(encoding="utf-8"))["kind"] == "upload_failed"
