"""direct_run 계약·실행기·워커 통합 시험 (#149) — GPU·TTS·네트워크 없이."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from studio import direct_run, worker  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def base(**payload):
    p = {"title": "FOMC 점검", "hook": ["오늘 밤", "금리 결정"],
         "beats": [["오늘 밤 금리가 결정됩니다.", ["시각", "새벽 4:00", "한국 시간"]],
                   ["확률이 95퍼센트입니다.", ["확률", "95%", "CME"]]],
         "facts": [{"text": "인상 확률 95%", "source": "CME", "as_of": "2026-12-09"}]}
    p.update(payload)
    return {"schema": "direct_run_v1", "name": "issue_t1", "job": "issue_short", "payload": p, "options": {"dry_run": True}}


def parse(d, tmp_path):
    return direct_run.parse_direct_obj(d, tmp_path)


def test_minimal_issue_normalized(tmp_path):
    r = parse(base(), tmp_path)
    assert r["name"] == "issue_t1" and r["job"] == "issue_short"
    assert r["options"] == {"dry_run": True, "no_upload": False, "reuse": False}
    p = r["payload"]
    assert p["cta"] == "결과 정리는 구독해서 받아보세요" and p["vtuber"] is True and len(p["beats"]) == 2


def test_unknown_top_key_rejected(tmp_path):
    d = base()
    d["command"] = "calc"
    with pytest.raises(ValueError, match="command"):
        parse(d, tmp_path)


@pytest.mark.parametrize("key", sorted(direct_run.FORBIDDEN_KEYS))
def test_forbidden_payload_keys_rejected_even_nested(key, tmp_path):
    with pytest.raises(ValueError, match=key):
        parse(base(**{key: "x"}), tmp_path)
    d = base()
    d["payload"]["meta"] = {"description": ["a"], "x": {key: 1}}
    with pytest.raises(ValueError):
        parse(d, tmp_path)
    d = base()
    d["payload"]["facts"][0]["nested"] = [{key: 1}]
    with pytest.raises(ValueError, match=key):
        parse(d, tmp_path)


@pytest.mark.parametrize("name", ["../../x", "a/b", "", "a" * 65, "-lead", "한글"])
def test_bad_names_rejected(name, tmp_path):
    d = base()
    d["name"] = name
    with pytest.raises(ValueError, match="name"):
        parse(d, tmp_path)


def test_name_64_chars_ok(tmp_path):
    d = base()
    d["name"] = "a" * 64
    assert parse(d, tmp_path)["name"] == "a" * 64


def test_beats_shape_and_limits(tmp_path):
    beat = ["문장입니다.", ["a", "b", "c"]]
    for beats in ([beat], [beat] * 25, [["문장", ["a", "b"]], beat], [["가" * 301, ["a", "b", "c"]], beat],
                  [["줄바꿈\n문장", ["a", "b", "c"]], beat], [["끝 개행\n", ["a", "b", "c"]], beat],
                  [["문장", ["a", "b", "가" * 61]], beat]):
        with pytest.raises(ValueError):
            parse(base(beats=beats), tmp_path)
    assert len(parse(base(beats=[beat] * 24), tmp_path)["payload"]["beats"]) == 24


def test_facts_required_and_complete(tmp_path):
    d = base()
    del d["payload"]["facts"]
    with pytest.raises(ValueError, match="facts"):
        parse(d, tmp_path)
    with pytest.raises(ValueError, match="as_of"):
        parse(base(facts=[{"text": "t", "source": "s", "as_of": ""}]), tmp_path)
    with pytest.raises(ValueError, match="source"):
        parse(base(facts=[{"text": "t", "as_of": "2026-12-09"}]), tmp_path)


def test_options_must_be_bool_and_known(tmp_path):
    d = base()
    d["options"] = {"dry_run": "yes"}
    with pytest.raises(ValueError, match="dry_run"):
        parse(d, tmp_path)
    d["options"] = {"fast": True}
    with pytest.raises(ValueError, match="fast"):
        parse(d, tmp_path)


def test_bg_path_escape_rejected(tmp_path):
    for bg in ("../../Windows/System32/calc.exe", r"C:\Windows\System32\calc.exe", "nope/missing.png"):
        with pytest.raises(ValueError):
            parse(base(bg=bg), tmp_path)


def test_bg_inside_queue_ok(tmp_path):
    img = tmp_path / "bg.png"
    img.write_bytes(b"x")
    assert parse(base(bg="bg.png"), tmp_path)["payload"]["bg"] == str(img.resolve())


def test_file_size_limit(tmp_path):
    f = tmp_path / "direct_run_big.json"
    f.write_text(json.dumps(base(title="가" * 10)) + " " * (direct_run.MAX_BYTES + 1), encoding="utf-8")
    with pytest.raises(ValueError, match="너무 큽니다"):
        direct_run.parse_direct(f, tmp_path)


def test_product_payload_passes_validate_order(tmp_path):
    d = {"schema": "direct_run_v1", "name": "prod_t1", "job": "product_short", "options": {"dry_run": True},
         "payload": {"kit": "wrap_cutter", "title": "랩 커터", "narration": "랩이 깔끔하게 잘려요.", "template": "product_short"}}
    r = parse(d, tmp_path)
    o = worker.validate_order(r["payload"])
    assert o["output_name"] == "prod_t1" and o["kit"] == "wrap_cutter"


def test_product_forbidden_key_rejected(tmp_path):
    d = {"schema": "direct_run_v1", "name": "p", "job": "product_short", "payload": {"kit": "k", "env": {"A": "1"}}}
    with pytest.raises(ValueError, match="env"):
        parse(d, tmp_path)


def test_run_direct_issue_uses_list_argv_no_shell(tmp_path, monkeypatch):
    monkeypatch.setattr(direct_run, "ROOT", tmp_path)
    calls = []

    def fake_run(argv, **kw):
        calls.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, stdout='로그\n@@OUTPUT {"files": []}\n', stderr="")

    monkeypatch.setattr(direct_run.subprocess, "run", fake_run)
    r = parse(base(), tmp_path)
    res = direct_run.run_direct(r["job"], r["payload"], tmp_path, None, worker.NULL_PROGRESS, dry_run=True, name=r["name"])
    argv, kw = calls[0]
    assert isinstance(argv, list) and kw.get("shell") is False
    assert argv[0] == sys.executable and argv[1:3] == ["-m", "stats_longform.shorts_issue_json"]
    assert "--dry-run" in argv
    blob = " ".join(argv)
    for s in ("오늘 밤 금리가 결정됩니다.", "FOMC 점검", "CME"):
        assert s not in blob
    assert all(Path(a).exists() for a in (argv[argv.index("--order") + 1],))
    assert kw["env"]["PYTHONUTF8"] == "1" and res["files"] == []


def test_run_direct_failure_raises_with_tail(tmp_path, monkeypatch):
    monkeypatch.setattr(direct_run, "ROOT", tmp_path)
    monkeypatch.setattr(direct_run.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 4, stdout="[숫자 잠금] x", stderr=""))
    r = parse(base(), tmp_path)
    with pytest.raises(RuntimeError, match="숫자 잠금"):
        direct_run.run_direct(r["job"], r["payload"], tmp_path, None, worker.NULL_PROGRESS, name=r["name"])


def test_process_direct_dry_run_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setattr(direct_run, "ROOT", tmp_path)
    monkeypatch.setattr(worker, "LOG_DIR", tmp_path / "log")
    calls = []
    monkeypatch.setattr(direct_run.subprocess, "run", lambda argv, **kw: (calls.append(argv), subprocess.CompletedProcess(argv, 0, stdout="[dry-run] ok", stderr=""))[1])
    q = tmp_path / "q"
    q.mkdir()
    worker.ensure_dirs(q)
    f = q / "direct_run_t1.json"
    f.write_text(json.dumps(base()), encoding="utf-8")
    assert worker.process_direct(q, f, None) is True
    assert not f.exists()
    assert len(list((q / "done").glob("*_direct_run_t1.json"))) == 1
    log = next((q / "done").glob("*_direct_run_t1_result.log")).read_text(encoding="utf-8")
    assert "direct_run direct_run_t1 job=issue_short dry_run=True" in log and "코드 0" in log
    assert len(calls) == 1 and isinstance(calls[0], list)


def test_process_direct_rejected_leaves_error_and_no_subprocess(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, "LOG_DIR", tmp_path / "log")
    monkeypatch.setattr(direct_run.subprocess, "run", lambda *a, **k: pytest.fail("subprocess 호출 금지"))
    q = tmp_path / "q"
    q.mkdir()
    worker.ensure_dirs(q)
    d = base()
    d["command"] = "calc"
    f = q / "direct_run_bad.json"
    f.write_text(json.dumps(d), encoding="utf-8")
    assert worker.process_direct(q, f, None) is False
    assert "command" in (q / "failed" / "direct_run_bad_error.log").read_text(encoding="utf-8")
    assert list((q / "done").glob("*_direct_run_bad_result.log"))


def test_direct_files_not_routed_to_orders_or_claude_tasks(tmp_path):
    q = tmp_path / "q"
    q.mkdir()
    worker.ensure_dirs(q)
    (q / "orders" / "direct_run_a.json").write_text(json.dumps(base()), encoding="utf-8")
    (q / "orders" / "normal.json").write_text("{}", encoding="utf-8")
    (q / "direct_run_b.json").write_text(json.dumps(base()), encoding="utf-8")
    seen: dict = {}
    worker.stable_orders(q, seen)
    assert [f.name for f in worker.stable_orders(q, seen)] == ["normal.json"]
    assert worker.stable_tasks(q, {}, set()) == [] and not worker.DIRECT_RE.match("claude_task_1.txt")
    assert {f.name for f in worker.direct_files(q)} == {"direct_run_a.json", "direct_run_b.json"}
    ds: dict = {}
    worker.stable_direct(q, ds)
    assert len(worker.stable_direct(q, ds)) == 2


def test_startup_skip_runs_unfinished_only(tmp_path):
    q = tmp_path / "q"
    q.mkdir()
    worker.ensure_dirs(q)
    (q / "done").mkdir()
    (q / "direct_run_old.json").write_text("{}", encoding="utf-8")
    (q / "direct_run_new.json").write_text("{}", encoding="utf-8")
    (q / "done" / "20261209-101010_direct_run_old_result.log").write_text("x", encoding="utf-8")
    skip, pending = worker.startup_direct_skip(q)
    assert skip == {"direct_run_old.json"} and pending == ["direct_run_new.json"]


def test_gitq_direct_dry_run(tmp_path):
    files = [("direct_run_g.json", json.dumps(base()).encode("utf-8"))]
    assert worker.run_git_queue(files, None, None, dry_run=True, mirror=tmp_path / "m", seen=set()) == ["direct_run_g.json"]


# ── #243 graph_cut (Manim 3초 그래프 컷) ────────────────────────────────
GRAPH = {"beat": 2, "title": "코스피", "subtitle": "12월 11일 마감", "prev": 5351.09, "close": 5064.32,
         "date_label": "전일", "source": "출처 · 연합뉴스 2026.12.11"}


def test_graph_cut_normalized(tmp_path):
    g = parse(base(graph_cut=GRAPH), tmp_path)["payload"]["graph_cut"]
    assert g["beat"] == 2 and g["prev"] == 5351.09 and g["close"] == 5064.32
    assert g["date_label"] == "전일" and g["source"].startswith("출처")


def test_graph_cut_delta_pct_optional(tmp_path):
    g = parse(base(graph_cut={**GRAPH, "delta": -286.77, "pct": -5.36, "unit": "p"}), tmp_path)["payload"]["graph_cut"]
    assert g["delta"] == -286.77 and g["pct"] == -5.36 and g["unit"] == "p"


@pytest.mark.parametrize("bad,match", [
    ({"beat": 3}, "beat"),                                   # beats 2개뿐
    ({"beat": 0}, "beat"),
    ({**GRAPH, "pct": -3.0}, "pct"),                          # 계산값과 다름
    ({**GRAPH, "delta": -100.0}, "delta"),
    ({"beat": 1, "title": "코스피", "prev": 100}, "close"),    # close 없음
    ({"beat": 1, "title": "코스피", "prev": 0, "close": 1}, "prev"),
    ({**GRAPH, "src": "x"}, "src"),                           # 모르는 키
    ("코스피", "객체"),
    ({**GRAPH, "prev": "5351.09"}, "prev"),
])
def test_graph_cut_invalid(tmp_path, bad, match):
    with pytest.raises(ValueError, match=match):
        parse(base(graph_cut=bad), tmp_path)
