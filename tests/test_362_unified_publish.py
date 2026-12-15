"""#362 통합 배포 publish_all 테스트 계약 — 네트워크·브라우저·키 0. 실행은 전부 주입(monkeypatch/runner)."""
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio import mini_assistant as ma
from studio import publish_all as pa

DAY = "2026-12-16"  # 수요일
J = {"min": -15, "max": 25}
CFG = {"schema": "publish_schedule_v1", "enabled": True, "kill_switch": False, "seed": "v1", "slots": {
    "blogger_0800": {"channel": "blogger", "base": "08:00", "jitter": {"min": 0, "max": 30}},
    "naver_1030": {"channel": "naver", "base": "10:30", "jitter": J},
    "naver_1500": {"channel": "naver", "base": "15:00", "jitter": J},
    "naver_1930": {"channel": "naver", "base": "19:30", "jitter": J}}}
CFG5 = json.loads(json.dumps(CFG))
CFG5["slots"]["magazine_sat"] = {"channel": "naver", "base": "11:00", "jitter": J}


def dt(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


def target(slot, cfg=CFG, day=DAY):
    return dt(next(p["target_at"] for p in pa.planned_times(day, cfg) if p["slot"] == slot))


def mk_root(tmp_path, cfg=CFG):
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "publish_schedule.json").write_text(json.dumps(cfg), encoding="utf-8")
    return tmp_path


def put(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def ledger(root, rows):
    p = root / "blog_auto" / "state" / "ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


class Spy:
    def __init__(self, ret=None):
        self.calls, self.ret = [], ret

    def __call__(self, *a, **k):
        self.calls.append((a, k))
        return self.ret


def patch_run(monkeypatch, guard=None, res=None):
    spy = Spy(res if res is not None else {"state": "published", "url": "u"})
    monkeypatch.setattr(pa, "_guard_reason", lambda slot, now, force=False: guard)
    monkeypatch.setattr(pa, "_run_slot", spy)
    return spy


# ---- A. 스케줄·지터 1~8
def test_01_jitter_deterministic():
    assert pa.jitter_for("naver_1030", DAY, CFG) == pa.jitter_for("naver_1030", DAY, CFG)


def test_02_jitter_in_range():
    for d in range(1, 29):
        day = f"2026-12-{d:02d}"
        for slot, sc in CFG["slots"].items():
            v = pa.jitter_for(slot, day, CFG)
            assert sc["jitter"]["min"] <= v <= sc["jitter"]["max"]


def test_03_jitter_differs_between_slots():
    for d in range(10, 15):
        vals = {pa.jitter_for(s, f"2026-12-{d}", CFG) for s in CFG["slots"]}
        assert len(vals) >= 2


def test_04_planned_times_shape_and_order():
    cfg = json.loads(json.dumps(CFG5))
    cfg["slots"]["naver_1500"]["enabled"] = False
    out = pa.planned_times(DAY, cfg)
    assert "naver_1500" not in [p["slot"] for p in out]
    assert len(out) == 4
    for p in out:
        assert {"slot", "channel", "base_at", "jitter_min", "target_at"} <= set(p)
    t = [p["target_at"] for p in out]
    assert t == sorted(t)


def test_05_no_round_minutes():
    for d in range(1, 29):
        for p in pa.planned_times(f"2026-12-{d:02d}", CFG5):
            assert dt(p["target_at"]).minute % 5 != 0, p


def test_06_gap_at_least_5_min():
    for d in range(1, 29):
        ts = [dt(p["target_at"]) for p in pa.planned_times(f"2026-12-{d:02d}", CFG5)]
        for a, b in zip(ts, ts[1:]):
            assert b - a >= timedelta(minutes=5)


def test_07_day_and_seed_change_target():
    ts = {pa.planned_times(f"2026-12-{d:02d}", CFG)[1]["target_at"][11:] for d in range(1, 11)}
    assert len(ts) > 1
    cfg2 = dict(CFG, seed="v2")
    a = [pa.jitter_for("naver_1030", f"2026-12-{d:02d}", CFG) for d in range(1, 11)]
    b = [pa.jitter_for("naver_1030", f"2026-12-{d:02d}", cfg2) for d in range(1, 11)]
    assert a != b


def test_08_load_schedule_fallback(tmp_path):
    d = pa.load_schedule(tmp_path / "none.json")
    assert d["enabled"] is True and d["slots"]
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert pa.load_schedule(bad)["enabled"] is True


# ---- B. 실행 대상 선택 9~13
def test_09_due_at_target():
    t = target("naver_1030")
    assert pa.due_slots(t - timedelta(minutes=1), cfg=CFG, rows=[]) == [] or \
        "naver_1030" not in [d["slot"] for d in pa.due_slots(t - timedelta(minutes=1), cfg=CFG, rows=[])]
    got = pa.due_slots(t, cfg=CFG, rows=[])
    assert [d["slot"] for d in got] == ["naver_1030"] and got[0]["reason"] == "due"


def test_10_due_excludes_published():
    t = target("naver_1030")
    rows = [{"date": DAY, "slot": "naver_1030", "state": "published"}]
    assert pa.due_slots(t, cfg=CFG, rows=rows) == []


def test_11_retry_failed_candidates():
    now = dt(f"{DAY} 13:30")
    rows = [{"date": "2026-12-15", "slot": "naver_1030", "state": "failed"}]
    assert pa.due_slots(now, cfg=CFG, rows=rows) == []
    got = pa.due_slots(now, cfg=CFG, rows=rows, retry_failed=True)
    assert [(d["slot"], d["reason"]) for d in got] == [("naver_1030", "retry")]


def test_12_kill_switch(tmp_path, monkeypatch):
    cfg = dict(CFG, kill_switch=True)
    t = target("naver_1030", CFG)
    assert pa.due_slots(t, cfg=cfg, rows=[]) == []
    root = mk_root(tmp_path, cfg)
    spy = patch_run(monkeypatch)
    out = pa.run("all", dry_run=False, now=t, root=root, runner=Spy())
    assert spy.calls == [] and any(s["reason"] == "disabled" for s in out["skipped"])


def test_13_late_skip():
    t = target("naver_1030")
    assert [d["slot"] for d in pa.due_slots(t + timedelta(minutes=89), cfg=CFG, rows=[])] == ["naver_1030"]
    assert pa.due_slots(t + timedelta(minutes=91), cfg=CFG, rows=[]) == []


# ---- C. 상태 집계 14~19
def test_14_youtube_status(tmp_path):
    r = tmp_path / "rendered"
    put(r / "ep1_upload_report.json", {"episode": "ep1", "finished_at": "2026-12-15T10:00:00", "ok": False,
                                       "status": "error", "url": "", "error": "old"})
    put(r / "ep1_v2_upload_report.json", {"episode": "ep1", "finished_at": "2026-12-16T10:00:00", "ok": True,
                                          "status": "uploaded", "url": "https://y/1", "error": ""})
    put(r / "ep2_upload_report.json", {"episode": "ep2", "finished_at": "2026-12-16T09:00:00", "ok": False,
                                       "status": "error", "url": "", "error": "boom"})
    (r / "ep3_final.mp4").write_bytes(b"x")
    (r / "ep3_meta.txt").write_text("m", encoding="utf-8")
    st = pa.channel_status("youtube", root=tmp_path)
    assert len(st["items"]) == 2 and st["failed"] == ["ep2"] and st["pending"] == 1
    e1 = next(i for i in st["items"] if i["episode"] == "ep1")
    assert e1["ok"] is True and e1["url"] == "https://y/1"


def test_15_naver_status(tmp_path):
    now = dt(f"{DAY} 12:00")
    put(tmp_path / "blog_auto" / "state" / "status.json", {"day": DAY, "slots": {
        "naver_1030": {"state": "published", "url": "https://n/1", "title": "t"},
        "blogger_0800": {"state": "published", "url": "https://b/1", "title": "b"}}})
    st = pa.channel_status("naver", root=tmp_path, now=now)
    assert st["pending"] == 0 and [i["slot"] for i in st["items"]] == ["naver_1030"]
    d = tmp_path / "blog_drafts"
    d.mkdir()
    (d / "a.txt").write_text("1", encoding="utf-8")
    (d / "b.txt").write_text("2", encoding="utf-8")
    assert pa.channel_status("naver", root=tmp_path, now=now)["pending"] == 2


def test_16_blogger_status(tmp_path):
    put(tmp_path / "blog_auto" / "state" / "status.json", {"day": DAY, "slots": {
        "blogger_0800": {"state": "published", "url": "https://b/1", "title": "b"}}})
    st = pa.channel_status("blogger", root=tmp_path, now=dt(f"{DAY} 12:00"))
    assert st["channel"] == "blogger" and st["items"][0]["slot"] == "blogger_0800" and "indexing" in st


def test_17_littly_status(tmp_path):
    st = pa.channel_status("littly", root=tmp_path)
    assert st["ok"] is False and st["error"] == "리포트 없음"
    put(tmp_path / "rendered" / "littly_sync_report.json",
        {"ok": True, "number": 3, "title": "t", "finished_at": "2026-12-16T01:00:00", "error": ""})
    st = pa.channel_status("littly", root=tmp_path)
    assert st["ok"] is True and st["last"]["error"] == "" and len(st["items"]) == 1


def test_18_empty_root_all_channels(tmp_path):
    for c in pa.CHANNELS:
        st = pa.channel_status(c, root=tmp_path, now=dt(f"{DAY} 12:00"))
        assert st["channel"] == c and st["ok"] is False


def test_19_status_writes_file(tmp_path):
    s = pa.status(root=tmp_path, now=dt(f"{DAY} 12:00"), write=True)
    assert s["schema"] == "publish_status_v1" and set(s["channels"]) == set(pa.CHANNELS) and s["generated_at"]
    f = tmp_path / "state" / "publish_status.json"
    assert f.exists() and json.loads(f.read_text(encoding="utf-8"))["schema"] == "publish_status_v1"


# ---- D. 실행 래퍼 20~26
def test_20_dry_run_no_calls(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    spy = patch_run(monkeypatch)
    runner = Spy()
    out = pa.run("all", dry_run=True, now=target("naver_1030"), root=root, runner=runner,
                 status_path=tmp_path / "s.json")
    assert runner.calls == [] and spy.calls == [] and out["ran"] == []
    assert out["dry_run"] is True and len(out["planned"]) == 4
    assert all(p["target_at"].startswith(DAY) for p in out["planned"])


def test_21_publish_naver_slot(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    spy = patch_run(monkeypatch)
    out = pa.run("naver", dry_run=False, now=target("naver_1030"), root=root, runner=Spy(),
                 status_path=tmp_path / "s.json")
    assert [c[0][0] for c in spy.calls] == ["naver_1030"] and out["ok"] is True and len(out["ran"]) == 1


def test_22_guard_reasons(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    now = target("naver_1030")
    spy = patch_run(monkeypatch, guard="outside_window")
    pa.run("naver", dry_run=False, now=now, root=root, runner=Spy(), status_path=tmp_path / "s.json")
    assert len(spy.calls) == 1 and spy.calls[0][1].get("force") is True
    for reason in ("mode_hold", "disabled"):
        spy = patch_run(monkeypatch, guard=reason)
        out = pa.run("naver", dry_run=False, now=now, root=root, runner=Spy(), status_path=tmp_path / "s.json")
        assert spy.calls == [] and any(s["reason"] == reason for s in out["skipped"])


def test_23_idempotent_published(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    ledger(root, [{"date": DAY, "slot": "blogger_0800", "state": "published"}])
    spy = patch_run(monkeypatch)
    out = pa.run("blogger", dry_run=False, now=dt(f"{DAY} 14:00"), root=root, runner=Spy(),
                 status_path=tmp_path / "s.json")
    assert spy.calls == []
    assert {"slot": "blogger_0800", "reason": "already_published"} in out["skipped"]


def test_24_retry_failed_only_failed(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    ledger(root, [{"date": DAY, "slot": "naver_1030", "state": "failed"},
                  {"date": DAY, "slot": "blogger_0800", "state": "published"}])
    spy = patch_run(monkeypatch)
    out = pa.run("naver", dry_run=False, retry_failed=True, now=dt(f"{DAY} 13:30"), root=root, runner=Spy(),
                 status_path=tmp_path / "s.json")
    assert [c[0][0] for c in spy.calls] == ["naver_1030"] and out["ok"] is True


def test_25_failure_recorded(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    patch_run(monkeypatch, res={"state": "failed", "error_code": "x", "error": "boom"})
    monkeypatch.setattr(pa.alerts, "record", Spy())
    sp = tmp_path / "s.json"
    out = pa.run("naver", dry_run=False, now=target("naver_1030"), root=root, runner=Spy(), status_path=sp)
    assert out["ok"] is False and out["failed"]
    runs = json.loads(sp.read_text(encoding="utf-8"))["runs"]
    assert runs and runs[-1]["ok"] is False


def test_26_needs_login(tmp_path, monkeypatch):
    root = mk_root(tmp_path)
    patch_run(monkeypatch, res={"state": "failed", "error_code": "needs_login", "error": "login"})
    al = Spy()
    monkeypatch.setattr(pa.alerts, "record", al)
    out = pa.run("naver", dry_run=False, now=target("naver_1030"), root=root, runner=Spy(),
                 status_path=tmp_path / "s.json")
    assert out["needs_login"] and len(al.calls) == 1 and out["ok"] is False


# ---- E. 상태 파일 27~29
def test_27_runs_cap(tmp_path):
    p = tmp_path / "state" / "publish_status.json"
    for i in range(201):
        pa.record_status({"channel": "naver", "action": "run", "ok": True, "subject": f"s{i}"}, path=p)
    runs = json.loads(p.read_text(encoding="utf-8"))["runs"]
    assert len(runs) == 200 and runs[0]["subject"] == "s1" and runs[-1]["subject"] == "s200"


def test_28_atomic_and_recover(tmp_path):
    p = tmp_path / "state" / "publish_status.json"
    p.parent.mkdir()
    p.write_text("{garbage", encoding="utf-8")
    pa.record_status({"channel": "naver", "action": "run", "ok": True, "subject": "a"}, path=p)
    assert len(json.loads(p.read_text(encoding="utf-8"))["runs"]) == 1
    assert list(p.parent.glob("*.tmp")) == []


def test_29_main_status_json(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pa, "ROOT", tmp_path)
    monkeypatch.setattr(pa, "STATUS_FILE", tmp_path / "state" / "publish_status.json")
    assert pa.main(["--status", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["schema"] == "publish_status_v1" and len(d["channels"]) == 4


# ---- F. 미니비서·bat 30~32
def test_30_read_publish_status(tmp_path):
    bad = ma.read_publish_status(path=tmp_path / "none.json")
    assert bad["ok"] is False and bad["error"]
    pa.status(root=tmp_path, now=dt(f"{DAY} 12:00"), write=True)
    good = ma.read_publish_status(path=tmp_path / "state" / "publish_status.json")
    assert good["ok"] is True and len(good["lines"]) == 4


def test_31_publish_summary(tmp_path):
    pa.status(root=tmp_path, now=dt(f"{DAY} 12:00"), write=True)
    s = ma.publish_summary(path=tmp_path / "state" / "publish_status.json")
    assert isinstance(s, str) and len(s.splitlines()) <= 5
    assert all(c in s for c in pa.CHANNELS)


def test_32_bat_contents():
    txt = (Path(__file__).resolve().parents[1] / "82_mini_assistant.bat").read_text(encoding="utf-8")
    assert "studio.publish_all %*" in txt and "studio.mini_assistant_app" in txt
