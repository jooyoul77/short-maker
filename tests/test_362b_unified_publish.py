"""#362b 통합 배포 계약 테스트(32개). 네트워크·브라우저·키 0 — 모든 외부 호출은 주입."""
import copy
import json
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from studio import publish_all as pa
from studio import publish_mini as pm

ROOT = Path(__file__).resolve().parents[1]
DAY = "2026-12-16"  # 수요일
SAT = "2026-12-19"
NOW = datetime(2026, 12, 16, 7, 50)
CFG = copy.deepcopy(pa.DEFAULT_SCHEDULE)


def _dt(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


def _jw(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def _ledger(root, rows):
    p = root / "blog_auto" / "state" / "ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")


def _spy():
    calls = []

    def f(*a, **k):
        calls.append((a, k))
        return {"state": "published", "ok": True}
    f.calls = calls
    return f


def _runner(rc):
    calls = []

    def f(cmd, **k):
        calls.append(cmd)
        return SimpleNamespace(returncode=rc, stdout="", stderr="boom")
    f.calls = calls
    return f


def _t(day=DAY, i=0, cfg=CFG):
    return _dt(pa.planned_times(day, cfg)[i]["target_at"])


# ---- A. 스케줄·지터 1~8
def test_01_jitter_deterministic():
    assert pa.jitter_for("naver_1030", DAY, CFG) == pa.jitter_for("naver_1030", DAY, CFG)


def test_02_jitter_in_range():
    for d in range(1, 40):
        day = f"2026-12-{d:02d}" if d < 32 else f"2027-01-{d - 31:02d}"
        for slot, s in CFG["slots"].items():
            v = pa.jitter_for(slot, day, CFG)
            assert s["jitter"]["min"] <= v <= s["jitter"]["max"]


def test_03_slots_differ():
    vals = {pa.jitter_for(s, DAY, CFG) for s in ("naver_1030", "naver_1500", "naver_1930", "blogger_0800")}
    assert len(vals) >= 2


def test_04_planned_shape_enabled_sorted():
    cfg = copy.deepcopy(CFG)
    cfg["slots"]["naver_1500"]["enabled"] = False
    pl = pa.planned_times(DAY, cfg)
    assert [p["slot"] for p in pl] == ["blogger_0800", "naver_1030", "naver_1930"]
    for p in pl:
        assert set(p) >= {"slot", "channel", "base_at", "jitter_min", "target_at"}
    assert [p["target_at"] for p in pl] == sorted(p["target_at"] for p in pl)
    assert "magazine_sat" in [p["slot"] for p in pa.planned_times(SAT, CFG)]


def _days(n=60):
    d0 = datetime(2026, 12, 1)
    return [(d0 + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(n)]


def test_05_no_round_minutes():
    for day in _days():
        for p in pa.planned_times(day, CFG):
            assert _dt(p["target_at"]).minute % 5 != 0, p


def test_06_gap_at_least_5min():
    for day in _days():
        ts = [_dt(p["target_at"]) for p in pa.planned_times(day, CFG)]
        for a, b in zip(ts, ts[1:]):
            assert (b - a) >= timedelta(minutes=5)


def test_07_day_and_seed_change():
    a = [p["target_at"][11:] for p in pa.planned_times(DAY, CFG)]
    b = [p["target_at"][11:] for p in pa.planned_times("2026-12-17", CFG)]
    assert a != b
    c2 = copy.deepcopy(CFG)
    c2["seed"] = "v2"
    assert a != [p["target_at"][11:] for p in pa.planned_times(DAY, c2)]
    assert a == [p["target_at"][11:] for p in pa.planned_times(DAY, CFG)]


def test_08_load_schedule_fallback(tmp_path):
    assert pa.load_schedule(tmp_path / "none.json") == pa.DEFAULT_SCHEDULE
    bad = tmp_path / "bad.json"
    bad.write_text("{broken", encoding="utf-8")
    d = pa.load_schedule(bad)
    assert d["enabled"] is True and d == pa.DEFAULT_SCHEDULE
    assert json.loads((ROOT / "config" / "publish_schedule.json").read_text(encoding="utf-8")) == pa.DEFAULT_SCHEDULE


# ---- B. 실행 대상 9~13
def test_09_due_boundary(tmp_path):
    t = _t()
    assert pa.due_slots(t - timedelta(minutes=1), cfg=CFG, rows=[], root=tmp_path) == []
    r = pa.due_slots(t, cfg=CFG, rows=[], root=tmp_path)
    assert len(r) == 1 and r[0]["reason"] == "due"


def test_10_published_excluded(tmp_path):
    slot = pa.planned_times(DAY, CFG)[0]["slot"]
    rows = [{"date": DAY, "slot": slot, "state": "published"}]
    assert pa.due_slots(_t(), cfg=CFG, rows=rows, root=tmp_path) == []


def test_11_retry_failed(tmp_path):
    rows = [{"date": "2026-12-15", "slot": "naver_1500", "state": "failed"},
            {"date": DAY, "slot": "naver_1030", "state": "published"}]
    late = datetime(2026, 12, 16, 23, 30)
    assert pa.due_slots(late, cfg=CFG, rows=rows, root=tmp_path) == []
    r = pa.due_slots(late, cfg=CFG, rows=rows, retry_failed=True, root=tmp_path)
    assert [(x["slot"], x["reason"]) for x in r] == [("naver_1500", "retry")]


def test_12_disabled(tmp_path):
    k = copy.deepcopy(CFG)
    k["kill_switch"] = True
    e = copy.deepcopy(CFG)
    e["enabled"] = False
    for c in (k, e):
        assert pa.due_slots(_t(), cfg=c, rows=[], root=tmp_path) == []
    _jw(tmp_path / "config" / "publish_schedule.json", k)
    sp = _spy()
    r = pa.run("all", dry_run=False, now=_t(), root=tmp_path, slot_runner=sp, guard_check=lambda *a, **k: None,
               alert=_spy())
    assert sp.calls == [] and any(s["reason"] == "disabled" for s in r["skipped"])


def test_13_late_skip(tmp_path):
    t = _t()
    assert pa.due_slots(t + timedelta(minutes=90), cfg=CFG, rows=[], root=tmp_path)
    assert pa.due_slots(t + timedelta(minutes=91), cfg=CFG, rows=[], root=tmp_path) == []
    sp = _spy()
    r = pa.run("all", dry_run=False, now=t + timedelta(minutes=91), root=tmp_path, slot_runner=sp,
               guard_check=lambda *a, **k: None, alert=_spy())
    assert sp.calls == []
    assert any(s["reason"] == "late_skip" for s in r["skipped"])


# ---- C. 상태 집계 14~19
def test_14_youtube_latest_per_episode(tmp_path):
    rd = tmp_path / "rendered"
    _jw(rd / "a_upload_report.json", {"episode": "ep1", "finished_at": "2026-12-15 10:00:00", "ok": False, "status": "error", "url": "", "error": "old"})
    _jw(rd / "b_upload_report.json", {"episode": "ep1", "finished_at": "2026-12-16 10:00:00", "ok": True, "status": "uploaded", "url": "https://y/1", "error": ""})
    _jw(rd / "c_upload_report.json", {"episode": "ep2", "finished_at": "2026-12-16 09:00:00", "ok": False, "status": "error", "url": "", "error": "x"})
    r = pa.channel_status("youtube", root=tmp_path, now=NOW)
    by = {i["episode"]: i for i in r["items"]}
    assert len(r["items"]) == 2
    assert by["ep1"]["ok"] is True and by["ep1"]["url"] == "https://y/1"
    assert by["ep2"]["error"] == "x" and by["ep2"]["ok"] is False


def test_15_naver_status_and_drafts(tmp_path):
    r0 = pa.channel_status("naver", root=tmp_path, now=NOW)
    assert r0["pending"] == 0 and r0["ok"] is False
    _jw(tmp_path / "blog_auto" / "state" / "status.json", {"schema": "blog_auto_status_v1", "day": DAY, "slots": {
        "naver_1030": {"state": "published", "url": "https://n/1", "error": "", "title": "t"}}})
    (tmp_path / "blog_drafts").mkdir()
    (tmp_path / "blog_drafts" / "a.md").write_text("x", encoding="utf-8")
    (tmp_path / "blog_drafts" / "b.md").write_text("x", encoding="utf-8")
    r = pa.channel_status("naver", root=tmp_path, now=NOW)
    assert r["pending"] == 2 and r["channel"] == "naver"
    assert any(i.get("slot") == "naver_1030" for i in r["items"])


def test_16_blogger_status(tmp_path):
    _jw(tmp_path / "blog_auto" / "state" / "status.json", {"schema": "blog_auto_status_v1", "day": DAY, "slots": {
        "blogger_0800": {"state": "published", "url": "https://b/1", "error": ""}}})
    r = pa.channel_status("blogger", root=tmp_path, now=NOW)
    assert r["channel"] == "blogger" and r["ok"] is True and r["last"]["url"] == "https://b/1"


def test_17_littly_status(tmp_path):
    r0 = pa.channel_status("littly", root=tmp_path, now=NOW)
    assert r0["ok"] is False and r0["error"] == "리포트 없음"
    _jw(tmp_path / "rendered" / "littly_sync_report.json", {"ok": True, "number": "12", "title": "t", "finished_at": "2026-12-16 07:00:00"})
    assert pa.channel_status("littly", root=tmp_path, now=NOW)["ok"] is True


def test_18_empty_root_no_exception(tmp_path):
    for ch in pa.CHANNELS:
        r = pa.channel_status(ch, root=tmp_path, now=NOW)
        assert isinstance(r, dict) and r["ok"] is False


def test_19_status_written(tmp_path):
    s = pa.status(root=tmp_path, now=NOW)
    assert s["schema"] == "publish_status_v1" and set(s["channels"]) == set(pa.CHANNELS)
    assert s["generated_at"] and isinstance(s["runs"], list)
    on_disk = json.loads((tmp_path / "state" / "publish_status.json").read_text(encoding="utf-8"))
    assert on_disk["schema"] == "publish_status_v1"


# ---- D. 실행 래퍼 20~26
def test_20_dry_run_no_calls(tmp_path):
    sp, rn = _spy(), _runner(0)
    r = pa.run(dry_run=True, now=NOW, root=tmp_path, runner=rn, slot_runner=sp)
    assert sp.calls == [] and rn.calls == []
    assert len(r["planned"]) == len(pa.planned_times(DAY, CFG))


def test_21_naver_runs_once(tmp_path):
    sp = _spy()
    t = _t(i=1)
    r = pa.run("naver", dry_run=False, now=t, root=tmp_path, slot_runner=sp,
               guard_check=lambda *a, **k: None, alert=_spy(), runner=_runner(0))
    assert len(sp.calls) == 1 and len(r["ran"]) == 1
    a, k = sp.calls[0]
    assert a[0] == "naver_1030" and k.get("publish") is True and k.get("force") is False


def test_22_guard_reasons(tmp_path):
    t = _t(i=1)
    sp = _spy()
    pa.run("naver", dry_run=False, now=t, root=tmp_path, slot_runner=sp, alert=_spy(), runner=_runner(0),
           guard_check=lambda *a, **k: "outside_window")
    assert len(sp.calls) == 1 and sp.calls[0][1]["force"] is True
    for why in ("mode_hold", "disabled"):
        sp2 = _spy()
        r = pa.run("naver", dry_run=False, now=t, root=tmp_path / why, slot_runner=sp2, alert=_spy(),
                   runner=_runner(0), guard_check=lambda *a, **k: why)
        assert sp2.calls == []
        assert any(s["reason"] == why for s in r["skipped"])


def test_23_already_published(tmp_path):
    t = _t(i=1)
    _ledger(tmp_path, [{"date": DAY, "slot": "naver_1030", "state": "published"}])
    sp = _spy()
    r = pa.run("naver", dry_run=False, now=t, root=tmp_path, slot_runner=sp,
               guard_check=lambda *a, **k: None, alert=_spy(), runner=_runner(0))
    assert sp.calls == []
    assert {"slot": "naver_1030", "reason": "already_published"} in [
        {"slot": s["slot"], "reason": s["reason"]} for s in r["skipped"]]


def test_24_retry_only_failed(tmp_path):
    _ledger(tmp_path, [{"date": "2026-12-15", "slot": "naver_1500", "state": "failed"},
                       {"date": DAY, "slot": "naver_1030", "state": "published"}])
    sp = _spy()
    pa.run("naver", dry_run=False, retry_failed=True, now=datetime(2026, 12, 16, 23, 30), root=tmp_path,
           slot_runner=sp, guard_check=lambda *a, **k: None, alert=_spy(), runner=_runner(0))
    assert len(sp.calls) == 1 and sp.calls[0][0][0] == "naver_1500"


def test_25_channel_failure(tmp_path):
    al = _spy()
    r = pa.run("littly", dry_run=False, now=NOW, root=tmp_path, runner=_runner(1), slot_runner=_spy(),
               guard_check=lambda *a, **k: None, alert=al)
    assert r["ok"] is False and len(r["failed"]) == 1 and r["failed"][0].get("reason")
    runs = json.loads((tmp_path / "state" / "publish_status.json").read_text(encoding="utf-8"))["runs"]
    assert runs and runs[-1]["channel"] == "littly" and runs[-1]["ok"] is False


def test_26_needs_login(tmp_path):
    al = _spy()
    r = pa.run("littly", dry_run=False, now=NOW, root=tmp_path, runner=_runner(2), slot_runner=_spy(),
               guard_check=lambda *a, **k: None, alert=al)
    assert r["needs_login"] and len(al.calls) == 1 and r["ok"] is False
    rn2 = _runner(0)
    pa.run("littly", dry_run=False, retry_failed=True, now=NOW, root=tmp_path, runner=rn2, slot_runner=_spy(),
           guard_check=lambda *a, **k: None, alert=_spy())
    assert rn2.calls == []


# ---- E. 상태 파일 27~29
def test_27_runs_capped(tmp_path):
    p = tmp_path / "s.json"
    for i in range(201):
        pa.record_status({"n": i, "channel": "naver", "ok": True}, path=p)
    runs = json.loads(p.read_text(encoding="utf-8"))["runs"]
    assert len(runs) == 200 and runs[0]["n"] == 1 and runs[-1]["n"] == 200


def test_28_atomic_and_recover(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{broken", encoding="utf-8")
    pa.record_status({"n": 1}, path=p)
    assert len(json.loads(p.read_text(encoding="utf-8"))["runs"]) == 1
    assert list(tmp_path.glob("*.tmp")) == []


def test_29_main_cli(tmp_path, capsys):
    assert pa.main(["--status", "--json", "--root", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["schema"] == "publish_status_v1"
    assert pa.main(["--status", "--root", str(tmp_path)]) == 0
    assert "youtube" in capsys.readouterr().out
    assert pa.main(["--dry-run", "--date", DAY, "--root", str(tmp_path)]) == 0
    o = capsys.readouterr().out
    assert "naver_1030" in o and "blogger_0800" in o


# ---- F. 미니비서·bat 30~32
def test_30_read_publish_status(tmp_path):
    bad = pm.read_publish_status(tmp_path / "none.json")
    assert bad["ok"] is False and bad["error"]
    ch = {c: {"ok": True, "state": "published", "pending": 0, "last": {"at": "", "url": "", "error": ""}} for c in pa.CHANNELS}
    _jw(tmp_path / "ok.json", {"schema": "publish_status_v1", "generated_at": "2026-12-16T07:50:00+09:00", "channels": ch, "runs": []})
    good = pm.read_publish_status(tmp_path / "ok.json")
    assert good["ok"] is True and good["at"] and len(good["lines"]) == 4


def test_31_publish_summary(tmp_path):
    ch = {c: {"ok": c != "littly", "state": "x", "pending": 1, "last": {}} for c in pa.CHANNELS}
    _jw(tmp_path / "ok.json", {"schema": "publish_status_v1", "generated_at": "t", "channels": ch, "runs": []})
    s = pm.publish_summary(tmp_path / "ok.json")
    assert isinstance(s, str) and len(s.splitlines()) <= 5
    for c in pa.CHANNELS:
        assert c in s


def test_32_bat():
    t = (ROOT / "82_mini_assistant.bat").read_text(encoding="utf-8", errors="replace")
    assert "studio.publish_all %*" in t and "studio.mini_assistant_app" in t
