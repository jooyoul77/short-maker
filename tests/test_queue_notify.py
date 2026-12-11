"""#196 C: 알림 3종 — 원인 단위 쿨다운·미설정 기록 (tmp_path·가짜 sender, 네트워크 없음)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from studio.queue import heartbeat as hbm
from studio.queue import notify
from studio.queue.model import fmt, read_json, write_json
from studio.queue.status import build_status
from studio.queue.watchdog import Watchdog

NOW = datetime(2026, 12, 11, 12, 0, 0)


def send(d, kind="dead_letter", minutes=0, **kw):
    kw.setdefault("sender", lambda k, t: "ok:200")
    kw.setdefault("log", lambda m: None)
    return notify.alert(kind, "제목", ["본문"], d, NOW + timedelta(minutes=minutes), **kw)


def records(d):
    return [json.loads(x) for x in (d / "alerts.jsonl").read_text(encoding="utf-8").splitlines()]


def test_only_three_kinds_allowed(tmp_path):
    assert set(notify.KINDS) == {"worker_down", "queue_stall", "dead_letter"}
    with pytest.raises(ValueError):
        send(tmp_path, "recovered")


def test_unset_telegram_still_writes_alerts_jsonl_and_flag_once(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "credentials", lambda *a: None)

    def no_network(*a, **k):
        raise AssertionError("전송 시도")

    monkeypatch.setattr(notify.urllib.request, "urlopen", no_network)
    logs = []

    def log(m):
        logs.append((m, (tmp_path / "alerts.jsonl").exists()))

    assert send(tmp_path, sender=None, log=log) and send(tmp_path, "queue_stall", sender=None, log=log)
    assert len(records(tmp_path)) == 2 and logs == [(notify.UNSET_MSG, True)]
    assert (tmp_path / "telegram_unconfigured.flag").exists()


def test_same_kind_same_cause_suppressed_within_60min(tmp_path):
    assert send(tmp_path, cause="A") and not send(tmp_path, minutes=59, cause="A")
    assert send(tmp_path, minutes=60, cause="A")
    assert send(tmp_path, "worker_down") and not send(tmp_path, "worker_down", 1)


def test_same_kind_different_cause_not_suppressed(tmp_path):
    assert send(tmp_path, cause="A") and send(tmp_path, cause="B")
    assert [r["cause"] for r in records(tmp_path)] == ["A", "B"]


def test_force_bypasses_cooldown(tmp_path):
    assert send(tmp_path, cause="A") and send(tmp_path, minutes=1, cause="A", force=True)


def test_old_alert_last_format_still_read(tmp_path):
    write_json(tmp_path / "alert_last.json", {"worker_down": fmt(NOW)})
    assert not send(tmp_path, "worker_down", 10)
    assert build_status({}, tmp_path, NOW)["watchdog"]["last_alert"]["worker_down"] == fmt(NOW)


def test_credentials_not_in_alerts_jsonl(tmp_path, monkeypatch):
    token = "123456789:" + "FAKE" * 9
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", token)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "987654321")

    def fail(url, **kw):
        raise OSError(url)

    monkeypatch.setattr(notify.urllib.request, "urlopen", fail)
    logs = []
    send(tmp_path, sender=None, log=logs.append, cause="A")
    for text in [p.read_text(encoding="utf-8") for p in tmp_path.iterdir()] + logs:
        assert token not in text and "987654321" not in text


def test_status_last_alert_has_three_kind_keys(tmp_path):
    send(tmp_path, cause="A")
    send(tmp_path, minutes=5, cause="B")
    last = build_status({}, tmp_path, NOW)["watchdog"]["last_alert"]
    assert last == {"worker_down": None, "queue_stall": None, "dead_letter": fmt(NOW + timedelta(minutes=5))}


def make(d, beat_min=0, pid_up=True, run=lambda a: (0, ""), **summary):
    write_json(d / hbm.NAME, {"pid": 1, "last_beat": fmt(NOW - timedelta(minutes=beat_min))})
    s = {"pending": 0, "processing": 0, "failed": 0, "oldest_pending_min": 0, "dead_keys": [], **summary}
    sent = []
    w = Watchdog(d, lambda: s, lambda: NOW, lambda p: pid_up, lambda: False, run, lambda sec: None,
                 lambda k, t: sent.append(k) or "ok")
    w.log = lambda m: None
    return w, sent


def test_watchdog_never_alerts_on_healthy_paths(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(notify, "alert", lambda *a, **k: calls.append(a))
    for name in ("ok", "legacy", "starting", "suspended", "recovered", "restart"):
        (tmp_path / name).mkdir()
    assert make(tmp_path / "ok")[0].once() == "ok"
    w = make(tmp_path / "legacy")[0]
    (w.local / hbm.NAME).unlink()
    w.locked = lambda: True
    assert w.once() == "legacy"
    w.locked = lambda: False
    assert w.once() == "starting"
    w = make(tmp_path / "suspended", beat_min=11)[0]
    write_json(w.local / "queue_watchdog_state.json", {"attempts": 3, "suspended": True})
    assert w.once() == "suspended"
    w = make(tmp_path / "recovered")[0]
    write_json(w.local / "queue_watchdog_state.json", {"attempts": 2, "suspended": True})
    assert w.once() == "ok"
    assert calls == []
    # 재시작 성공: 다운 알림 1건 외에 성공 알림은 없다
    w = make(tmp_path / "restart", beat_min=11)[0]
    w.restart = lambda hb: "ok"
    assert w.once() == "ok" and [c[0] for c in calls] == ["worker_down"]


def test_watchdog_dead_letter_cause_matches_runner(tmp_path):
    w, sent = make(tmp_path, dead_keys=["k1", "k2"], dead_names={"k1": "A.txt", "k2": "B.txt"})
    send(tmp_path, cause="A.txt")            # runner 가 먼저 알린 항목
    w.once()
    assert sent == ["dead_letter"] and read_json(tmp_path / "alert_last.json")["dead_letter@B.txt"]
