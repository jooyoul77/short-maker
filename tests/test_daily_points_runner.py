import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import daily_points_runner as d

CP = "https://pay.naver.com/npay/v2/click-point/?eventId=pointdraw_123"
CR = "https://pay.naver.com/npay/v2/click-point/?eventId=cr_9"
PAGE = f'''<p>자정</p><a href="https://home.pay.naver.com/x">a</a>
<p>10시 이벤트</p><a href="https://ofw.adison.co/u/1">b</a>
<a href="{CP}">c</a><a href="{CR}">d</a><a href="{CR}">dup</a><a href="https://example.com">z</a>'''


def test_parse_includes_pointdraw_and_slots():
    p = d.parse_post(PAGE)
    assert p["click_points"] == [CP, CR]
    assert [(x["slot"]) for x in p["daily"]] == ["자정", "10시"]
    assert len(d.build_targets(p)) == 4


def test_classify_and_problems():
    assert d.classify_tree(["x 적립하기"])[0] == "ok"
    assert d.classify_tree(["로그인 필요"])[0] == "login_suspect"
    assert d.classify_tree(["빈 화면"])[0] == "no_button"
    assert d.ops_line("d", [{"status": "ok", "kind": "daily", "url": "u"}], 1, 2) is None
    assert "미확인 1/1" in d.ops_line("d", [{"status": "no_button", "kind": "daily", "url": "https://a.com/x"}], 1, 2)


def test_scroll_scrolls_until_bottom_and_captures(tmp_path, monkeypatch):
    monkeypatch.setattr(d.time, "sleep", lambda s: None)
    calls = []
    trees = iter(["t1 적립", "t2", "t3", "t3", "t3", "t3"])

    def fake(tool, args, exe, timeout=30):
        calls.append(tool)
        if tool == "get_window_state":
            return {"tree_markdown": next(trees), "screenshot_b64": "QUJD" * 600}
        return {}
    r = d.scroll_capture(Path("x"), {"pid": 1, "window_id": 2}, "n", tmp_path, cua=fake)
    assert calls.count("scroll") >= 3 and r["status"] == "ok" and len(r["captures"]) == r["screens"]


def test_launch_has_no_debug_port_and_schedule():
    assert "remote-debugging" not in " ".join(d.col.launch_cmd("Default"))
    assert "07:00" in d.SCHEDULE_CMD


def test_run_naver_3in1_notifies_on_nonzero(monkeypatch):
    sent = []
    monkeypatch.setattr(d.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 2})())
    monkeypatch.setattr(d, "notify_ops", lambda t: sent.append(t))
    assert d.run_naver_3in1() == 2 and "rc=2" in sent[0]


def test_run_naver_3in1_records_result_on_success(monkeypatch, tmp_path, capsys):
    import json
    out = json.dumps({"results": [
        {"mode": "point", "status": "ok", "clicked": 3, "gain": 10},
        {"mode": "live", "status": "no_live", "clicked": 0, "gain": None}]})
    monkeypatch.setattr(d.subprocess, "run",
                        lambda *a, **k: type("R", (), {"returncode": 0, "stdout": out.encode()})())
    monkeypatch.setattr(d, "notify_ops", lambda t: (_ for _ in ()).throw(AssertionError("no notify")))
    (tmp_path / "result.json").write_text('{"results": [1]}', encoding="utf-8")
    assert d.run_naver_3in1(tmp_path) == 0
    doc = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))
    n = doc["naver_3in1"]
    assert doc["results"] == [1] and n["rc"] == 0 and n["clicked_total"] == 3
    assert n["balance_change"] == "+10" and [m["status"] for m in n["modes"]] == ["ok", "no_live"]
    assert "point=ok" in capsys.readouterr().out


def test_run_naver_3in1_exception_recorded(monkeypatch, tmp_path):
    import json
    def boom(*a, **k):
        raise OSError("x")
    monkeypatch.setattr(d.subprocess, "run", boom)
    monkeypatch.setattr(d, "notify_ops", lambda t: None)
    assert d.run_naver_3in1(tmp_path) == 1
    n = json.loads((tmp_path / "result.json").read_text(encoding="utf-8"))["naver_3in1"]
    assert n["ran"] is False and n["balance_change"] == "미확인"
