"""#386: 직행 스크립트 레인(Direct Script Lane). 네트워크·GPU·claude·실제 실행 0 (subprocess 는 전부 가짜)."""
import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from studio import direct_lane as dl
from studio import worker
from studio.queue.runner import StoreRunner

RV = "scripts/rv_sian_html.py"
REF = "studio/ref_batch.py"


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    logs = tmp_path / "logs"
    logs.mkdir()
    monkeypatch.setattr(worker, "LOG_DIR", logs)
    monkeypatch.setattr(worker, "GITQ_DIR", logs / "gitq")
    monkeypatch.setattr(worker, "GITQ_STATE", logs / "gitq_seen.json")
    monkeypatch.setattr(worker, "GITQ_FAILED", logs / "gitq_failed.json")
    monkeypatch.setattr(worker, "BRIDGE_STATE", logs / "bridge_seen.json")
    monkeypatch.delenv("GIT_PUSH_LOCK_FILE", raising=False)
    monkeypatch.delenv("SHORTS_DIRECT_LANE_ROOTS", raising=False)


def order_text(script=RV, args=None, **extra):
    lines = [f"DIRECT_SCRIPT: {script}"]
    if args is not None:
        lines.append("DIRECT_ARGS: " + (args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)))
    for k, v in extra.items():
        lines.append(f"{k}: {v}")
    return "\n".join(lines) + "\n"


def bad(text_or_call, match=None):
    with pytest.raises(ValueError, match=match):
        text_or_call()


def fake_res(ok=True, rc=0, script=REF, args=None):
    args = args or []
    r = {"ok": ok, "rc": rc, "seconds": 1.5, "claude_cost": 0.0, "script": script}
    return {"ok": ok, "rc": rc, "seconds": 1.5, "claude_cost": 0.0, "script": script, "args": args,
            "result": r, "stdout_tail": ["hi"], "stderr_tail": [], "error": ""}


# ---------------------------------------------------------------- 1~8 헤더·파싱
def test_is_direct_order_header_forms():
    assert dl.is_direct_order("DIRECT_SCRIPT: scripts/rv_sian_html.py\nDIRECT_ARGS: []") is True
    assert dl.is_direct_order("\ufeff\n# 주석\nDIRECT_SCRIPT : scripts/x.py".encode("utf-8")) is True
    assert dl.is_direct_order("# 작업 #385 — x\n\n작성: 금떵이\nDIRECT_SCRIPT: scripts/x.py") is False
    assert dl.is_direct_order("안녕\nDIRECT_SCRIPT: scripts/x.py") is False
    for v in ("", b"", None):
        assert dl.is_direct_order(v) is False


def test_parse_order_minimal():
    o = dl.parse_order(order_text("./studio/ref_batch.py", ["--dry-run", "--limit", "2"]))
    assert o["script"] == REF and o["args"] == ["--dry-run", "--limit", "2"]
    assert o["timeout"] == 1800 and o["mode"] == "module" and o["module"] == "studio.ref_batch"
    assert o["name"] == ""


def test_parse_order_name_and_timeout():
    o = dl.parse_order(order_text(RV, [], DIRECT_NAME="rv_1", DIRECT_TIMEOUT=900))
    assert o["name"] == "rv_1" and o["timeout"] == 900
    assert dl.parse_order(order_text(RV, [], DIRECT_TIMEOUT=30))["timeout"] == 30
    assert dl.parse_order(order_text(RV, [], DIRECT_TIMEOUT=7200))["timeout"] == 7200


def test_parse_order_ignores_directive_words_in_body():
    t = order_text(RV, []) + "\nDIRECT_SCRIPT: scripts/evil.py\nDIRECT_CMD: calc\n"
    assert dl.parse_order(t)["script"] == RV


def test_parse_order_rejects_unknown_or_duplicate_directive():
    bad(lambda: dl.parse_order(order_text(RV, [], DIRECT_CMD="calc")), "DIRECT_CMD")
    bad(lambda: dl.parse_order(order_text(RV, []) + f"DIRECT_SCRIPT: {RV}\n"), "중복")
    bad(lambda: dl.parse_order("DIRECT_ARGS: []\nDIRECT_SCRIPT: " + RV + "\n"))


def test_parse_order_rejects_bad_timeout():
    for v in ("29", "7201", "abc", "-5", "1.5"):
        bad(lambda v=v: dl.parse_order(order_text(RV, [], DIRECT_TIMEOUT=v)), "DIRECT_TIMEOUT")


def test_parse_order_rejects_bad_name():
    for v in ("a/b", "한글", "a" * 65, "-lead"):
        bad(lambda v=v: dl.parse_order(order_text(RV, [], DIRECT_NAME=v)), "DIRECT_NAME")


def test_args_must_be_json_string_list():
    for a in ("not json", "{}", "[1,2]", json.dumps(["x" * 401]), json.dumps(["a\nb"]), json.dumps(["x"] * 40)):
        bad(lambda a=a: dl.parse_order(order_text(RV, a)))
    bad(lambda: dl.validate_args(RV, "--out"))


# ---------------------------------------------------------------- 9~11 허용 목록
def test_allowed_scripts_table_covers_required():
    need = {RV, "scripts/wan22_5b_i2v.py", REF, "studio/pipeline/focus_short.py",
            "studio/radar_batch.py", "scripts/collect_raw_and_brief.py",
            "scripts/free_llm_sian_html.py", "scripts/shotkit_sian_html.py",
            "scripts/free_llm_advisory.py",
            "scripts/three3d_smoke.py", "scripts/sian_to_video.py",
            "youtube_uploader.py",
            "scripts/three3d_studio_install.py"}   # #390, #392, #394, #401, #406, #413, #423
    assert need <= set(dl.ALLOWED_SCRIPTS) and len(dl.ALLOWED_SCRIPTS) == 15
    for k, spec in dl.ALLOWED_SCRIPTS.items():
        assert spec["mode"] in ("file", "module") and isinstance(spec["flags"], dict)
        if spec["mode"] == "module":
            assert isinstance(spec["module"], str) and spec["module"]


def test_script_not_in_allowlist_rejected():
    for s in ("scripts/evil.py", "../scripts/rv_sian_html.py", "/abs/scripts/rv_sian_html.py",
              "C:/x/scripts/rv_sian_html.py", "studio/direct_run.py", "scripts/rv_sian_html.py.exe"):
        bad(lambda s=s: dl.parse_order(order_text(s, [])), "허용 목록")


def test_script_path_normalization():
    for s in (".\\scripts\\rv_sian_html.py", "./scripts/rv_sian_html.py"):
        assert dl.parse_order(order_text(s, []))["script"] == RV


# ---------------------------------------------------------------- 12~20 인자 검증
def test_unknown_flag_rejected():
    for a in (["--cmd", "calc"], ["-c", "x"], ["--exec=1"], ["--out2", "x"]):
        bad(lambda a=a: dl.validate_args(RV, a), "허용하지 않는 인자")


def test_bool_flag_takes_no_value():
    assert dl.validate_args(RV, ["--index"]) == ["--index"]
    bad(lambda: dl.validate_args(RV, ["--index=true"]))
    bad(lambda: dl.validate_args(RV, ["--index", "true"]))


def test_int_float_date_validation():
    assert dl.validate_args(REF, ["--limit", "2", "--min-duration", "1.5"]) == ["--limit", "2", "--min-duration", "1.5"]
    for a in (["--limit", "abc"], ["--limit", "-3"], ["--min-duration", "x"]):
        bad(lambda a=a: dl.validate_args(REF, a))
    c = "scripts/collect_raw_and_brief.py"
    assert dl.validate_args(c, ["--date", "2026-12-17"]) == ["--date", "2026-12-17"]
    for v in ("2026-13-40", "2026-12-17x"):
        bad(lambda v=v: dl.validate_args(c, ["--date", v]))


def test_path_values_confined_to_allowed_roots(tmp_path, monkeypatch):
    assert dl.validate_args(RV, ["--out", "out/x.html"]) == ["--out", "out/x.html"]
    for v in ("../../etc/x", "/etc/passwd", "out/../../x.html", "/opt/evil/x.html"):
        bad(lambda v=v: dl.validate_args(RV, ["--out", v]), "경로")
    monkeypatch.setenv("SHORTS_DIRECT_LANE_ROOTS", str(tmp_path))
    ok = str(tmp_path / "a.html")
    assert dl.validate_args(RV, ["--out", ok]) == ["--out", ok]
    bad(lambda: dl.validate_args(RV, ["--out", str(tmp_path / ".." / "b.html")]), "경로")


def test_url_validation():
    u = "https://www.youtube.com/watch?v=abcdefghijk"
    assert dl.validate_args(RV, ["--url", u]) == ["--url", u]
    for v in ("javascript:alert(1)", "ftp://x/y", "https://x y", "https://", "file:///etc/passwd"):
        bad(lambda v=v: dl.validate_args(RV, ["--url", v]))


def test_urls_kind():
    v = "https://youtu.be/abcdefghijk,abcdefghijk"
    assert dl.validate_args(REF, ["--urls", v]) == ["--urls", v]
    for bv in ("not a url", "a" * 11 + "," + "b" * 600, ",".join(["abcdefghijk"] * 11)):
        bad(lambda bv=bv: dl.validate_args(REF, ["--urls", bv]))


def test_positional_rule_focus_short():
    fs = "studio/pipeline/focus_short.py"
    assert dl.validate_args(fs, ["out/order.json", "--no-upload"]) == ["out/order.json", "--no-upload"]
    bad(lambda: dl.validate_args(fs, ["out/a.json", "out/b.json"]))
    bad(lambda: dl.validate_args(RV, ["out/x.html"]))


def test_double_dash_rejected_and_equals_form():
    bad(lambda: dl.validate_args(RV, ["--"]))
    assert dl.validate_args(RV, ["--out=out/x.html"]) == ["--out", "out/x.html"]


def test_text_kind_and_value_missing():
    r = "studio/radar_batch.py"
    assert dl.validate_args(r, ["--only", "경제 뉴스"]) == ["--only", "경제 뉴스"]
    bad(lambda: dl.validate_args(r, ["--only", "가" * 201]))
    bad(lambda: dl.validate_args(RV, ["--out"]))


# ---------------------------------------------------------------- 21~27 argv·실행
def test_venv_python_prefers_venv(tmp_path, monkeypatch):
    exe = tmp_path / "python.exe"
    exe.write_text("x")
    monkeypatch.setattr(dl, "VENV_PY", exe)
    monkeypatch.setattr(dl, "VENV_PY_POSIX", tmp_path / "nope")
    assert Path(dl.venv_python()) == exe
    monkeypatch.setattr(dl, "VENV_PY", tmp_path / "none")
    assert dl.venv_python() == sys.executable


def test_build_argv_file_and_module_modes():
    o = dl.parse_order(order_text(RV, []))
    assert dl.build_argv(o, python="/py") == ["/py", str(dl.ROOT / "scripts" / "rv_sian_html.py")]
    o = dl.parse_order(order_text(REF, ["--dry-run"]))
    assert dl.build_argv(o, python="/py") == ["/py", "-m", "studio.ref_batch", "--dry-run"]
    o = dl.parse_order(order_text("studio/pipeline/focus_short.py", ["out/order.json", "--reuse"]))
    assert dl.build_argv(o, python="/py") == ["/py", "-m", "studio.pipeline.focus_short", "out/order.json", "--reuse"]


def test_run_order_success_no_shell_no_claude(monkeypatch):
    seen = {}

    def fake(argv, **kw):
        seen["argv"], seen["kw"] = argv, kw
        return SimpleNamespace(returncode=0, stdout="ok html\nline2\n", stderr="")

    monkeypatch.setattr(dl.subprocess, "run", fake)
    o = dl.parse_order(order_text(REF, ["--dry-run"]))
    res = dl.run_order(o, python="/py")
    assert res["ok"] is True and res["rc"] == 0 and res["seconds"] >= 0 and res["claude_cost"] == 0.0
    assert res["result"]["ok"] is True
    kw = seen["kw"]
    assert kw["cwd"] == str(dl.ROOT) and kw["shell"] is False and kw["env"]["PYTHONUTF8"] == "1"
    assert "claude" not in " ".join(seen["argv"]).lower()
    assert res["stdout_tail"][-1] == "line2"


def test_run_order_failure_and_timeout(monkeypatch):
    o = dl.parse_order(order_text(REF, ["--dry-run"]))
    monkeypatch.setattr(dl.subprocess, "run",
                        lambda a, **k: SimpleNamespace(returncode=2, stdout="", stderr="boom\n"))
    res = dl.run_order(o, python="/py")
    assert res["ok"] is False and res["rc"] == 2 and res["stderr_tail"][-1] == "boom"
    assert '"ok":false' in dl.result_line(res["result"])

    def to(*a, **k):
        raise subprocess.TimeoutExpired(cmd="x", timeout=5)

    monkeypatch.setattr(dl.subprocess, "run", to)
    res = dl.run_order(o, python="/py", timeout=5)
    assert res["ok"] is False and res["rc"] == 124 and "시간 초과" in res["error"]

    def nf(*a, **k):
        raise FileNotFoundError("nope")

    monkeypatch.setattr(dl.subprocess, "run", nf)
    res = dl.run_order(o, python="/py")
    assert res["ok"] is False and res["rc"] is None and "실행 실패" in res["error"]


def test_run_order_missing_script_file_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(dl, "ROOT", tmp_path)      # scripts/wan22_5b_i2v.py 가 없는 루트

    def boom(*a, **k):
        raise AssertionError("subprocess 호출 금지")

    monkeypatch.setattr(dl.subprocess, "run", boom)
    o = dl.parse_order(order_text("scripts/wan22_5b_i2v.py", ["--dry-run"]))
    res = dl.run_order(o, python="/py")
    assert res["ok"] is False and res["rc"] is None and "없습니다" in res["error"]
    assert res["result"]["ok"] is False


def test_format_report_and_result_line():
    o = dl.parse_order(order_text(REF, ["--dry-run"]))
    res = fake_res(args=["--dry-run"])
    rep = dl.format_report("claude_task_386_x", o, res, ["out_x.html"])
    assert "direct_script" in rep and "claude_cost: $0.00" in rep and "hi" in rep and "out_x.html" in rep
    last = rep.rstrip().splitlines()[-1]
    assert last.startswith("RESULT ")
    j = json.loads(last[len("RESULT "):])
    assert j["ok"] is True and j["claude_cost"] == 0.0 and j["rc"] == 0
    assert dl.result_line({"ok": False, "rc": 1}) == 'RESULT {"ok":false,"rc":1}'


def test_parse_order_never_calls_subprocess(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("parse_order 는 실행하지 않는다")

    monkeypatch.setattr(dl.subprocess, "run", boom)
    monkeypatch.setattr(dl.subprocess, "Popen", boom)
    assert dl.parse_order(order_text(RV, ["--out", "out/x.html"]))["script"] == RV


# ---------------------------------------------------------------- 28~29 레인
def test_lane_of_direct_script_first():
    d = b"DIRECT_SCRIPT: scripts/rv_sian_html.py\nDIRECT_ARGS: []\n"
    assert worker.lane_of("claude_task_386_x.txt", d) == "direct_script"
    assert worker.lane_of("claude_task_386_light_x.txt", d) == "direct_script"
    assert worker.lane_of("claude_task_386_x.txt", b"# lane: code\nbody") == "code"
    assert worker.lane_of("claude_task_386_x.txt", b"# work\nbody\n") == "heavy"
    assert worker.lane_of("claude_task_386_x.txt", None) == "heavy"


def test_lane_lock_direct_script_uses_heavy():
    assert worker.lane_lock("direct_script") is worker.HEAVY_LOCK
    assert worker.lane_lock("code") is worker.CODE_LOCK


# ---------------------------------------------------------------- 30~33 worker
def _no_claude(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("직행 레인에서 claude 호출 금지")

    monkeypatch.setattr(worker, "claude_cmd", boom, raising=False)
    monkeypatch.setattr(worker, "claude_logged_in", boom, raising=False)


def _order_file(tmp_path, text, name="claude_task_386_d.txt"):
    q = tmp_path / "q"
    (q / "orders").mkdir(parents=True, exist_ok=True)
    f = q / "orders" / name
    f.write_text(text, encoding="utf-8")
    return q, f


def test_process_direct_lane_success(tmp_path, monkeypatch):
    _no_claude(monkeypatch)
    q, f = _order_file(tmp_path, order_text(REF, ["--dry-run"]))
    monkeypatch.setattr(dl, "run_order", lambda o, **k: fake_res(script=o["script"], args=o["args"]))
    info: dict = {}
    assert worker.process_direct_lane(q, f, io.StringIO(), result=info) is True
    assert info["executed"] is True and info["rc"] == 0 and info["claude_cost"] == 0.0
    assert info["result"]["ok"] is True and info["script"] == REF and info["ok"] is True
    assert not f.exists() and len(list((q / "done").glob(f"*_{f.name}"))) == 1
    logs = list((q / "done").glob(f"*_{f.stem}_result.log"))
    assert len(logs) == 1
    txt = logs[0].read_text(encoding="utf-8")
    assert "claude_cost: $0.00" in txt and '"ok":true' in txt and "RESULT {" in txt


def test_process_direct_lane_invalid_order_fails_closed(tmp_path, monkeypatch):
    _no_claude(monkeypatch)

    def boom(*a, **k):
        raise AssertionError("검증 실패 주문은 실행 금지")

    monkeypatch.setattr(dl, "run_order", boom)
    q, f = _order_file(tmp_path, order_text("scripts/evil.py", []))
    info: dict = {}
    assert worker.process_direct_lane(q, f, io.StringIO(), result=info) is False
    assert info["executed"] is True and "허용 목록" in info["reason"] and info["ok"] is False
    logs = list((q / "done").glob(f"*_{f.stem}_result.log"))
    assert len(logs) == 1 and '"ok":false' in logs[0].read_text(encoding="utf-8")
    assert len(list((q / "failed").glob("*_error.log"))) == 1


def test_process_direct_lane_script_failure(tmp_path, monkeypatch):
    _no_claude(monkeypatch)
    monkeypatch.setattr(dl, "run_order", lambda o, **k: fake_res(ok=False, rc=3, script=o["script"], args=o["args"]))
    q, f = _order_file(tmp_path, order_text(REF, ["--dry-run"]))
    info: dict = {}
    assert worker.process_direct_lane(q, f, io.StringIO(), result=info) is False
    assert info["executed"] is True and info["rc"] == 3 and info["ok"] is False
    logs = list((q / "done").glob(f"*_{f.stem}_result.log"))
    assert len(logs) == 1 and '"ok":false' in logs[0].read_text(encoding="utf-8")


def test_process_task_routes_direct_without_claude(tmp_path, monkeypatch):
    _no_claude(monkeypatch)
    monkeypatch.setattr(dl, "run_order", lambda o, **k: fake_res(script=o["script"], args=o["args"]))
    q, f = _order_file(tmp_path, order_text(REF, ["--dry-run"]))
    assert worker.process_task(q, f, io.StringIO()) is True
    assert list((q / "done").glob("*_result.log"))
    # 일반 클로드 주문은 기존 레인 그대로: 로그인 안 됐으면 대기
    monkeypatch.setattr(worker, "claude_logged_in", lambda fh: False, raising=False)
    q2, f2 = _order_file(tmp_path, "# 작업 #387 — 일반 주문\n\n본문\n", name="claude_task_387_n.txt")
    st: dict = {}
    assert worker.process_task(q2, f2, io.StringIO(), result=st) is False
    assert st["executed"] is False and st["reason"] == "클로드 로그인 필요"


# ---------------------------------------------------------------- 34~35 runner
class FakeStore:
    def __init__(self, items):
        self.items = {it["key"]: it for it in items}
        self.claimed, self.completed = [], []

    def poll(self, busy=False):
        return [it for it in self.items.values() if it["key"] not in self.claimed]

    def path_of(self, key, it):
        return it["path"]

    def claim(self, key, wid, pid):
        self.claimed.append(key)
        it = self.items[key]
        return {k: v for k, v in it.items() if k != "path"} | {"data": it["path"].read_bytes()}

    def complete(self, key, info):
        self.completed.append((key, info))

    def import_drive(self, *a): pass
    def release(self, *a): pass
    def fail(self, *a): return "failed"
    def recover(self, *a): pass
    def renew(self, *a): pass
    def summary(self):
        return {"pending": 0, "failed": 0, "processing": 0, "consecutive_failures": 0}


class FakeHb:
    worker_id, pid = "w", 1
    queue = {}
    consecutive_failures = 0
    def beat(self): pass
    def start(self, *a): pass
    def finish(self): pass
    def success(self): pass


def _runner(tmp_path, monkeypatch, texts):
    src = tmp_path / "src"
    src.mkdir()
    items = []
    for key, (name, text) in texts.items():
        p = src / name
        p.write_text(text, encoding="utf-8")
        items.append({"key": key, "name": name, "kind": "task", "state": "pending", "created_at": key, "path": p})
    monkeypatch.setattr("studio.queue.runner.build_status", lambda *a, **k: None)
    (tmp_path / "q" / "orders").mkdir(parents=True, exist_ok=True)
    store = FakeStore(items)
    r = StoreRunner(worker, store, FakeHb(), tmp_path / "q", io.StringIO(), False, local_dir=tmp_path / "logs")
    r.beater = SimpleNamespace(tick=lambda: None)
    monkeypatch.setattr(r, "work_dir", lambda: tmp_path / "q")
    return r, store


def test_runner_direct_runs_without_bridge_or_login(tmp_path, monkeypatch):
    _no_claude(monkeypatch)
    calls = []

    def fake(q, f, fh, result=None):
        calls.append(f.name)
        result.update(executed=True, rc=0, claude_cost=0.0, ok=True, script=REF,
                      result={"ok": True, "rc": 0, "claude_cost": 0.0})
        lg = q / "done" / f"S_{f.stem}_result.log"
        lg.parent.mkdir(parents=True, exist_ok=True)
        lg.write_text("RESULT {}", encoding="utf-8")
        f.unlink()
        return True

    monkeypatch.setattr(worker, "process_direct_lane", fake, raising=False)
    monkeypatch.setattr(worker, "process_task", lambda *a, **k: (_ for _ in ()).throw(AssertionError("claude 레인 금지")))
    r, store = _runner(tmp_path, monkeypatch, {
        "d": ("claude_task_386_direct.txt", order_text(REF, ["--dry-run"])),
        "n": ("claude_task_387_normal.txt", "# 작업 #387\n본문\n"),
    })
    r.step(once=True)
    assert store.claimed == ["d"] and calls == ["claude_task_386_direct.txt"]
    key, payload = store.completed[0]
    assert key == "d" and payload["claude_cost"] == 0.0 and payload["result"]["ok"] is True
    assert payload["ok"] is True and payload["rc"] == 0 and payload["script"] == REF
    assert payload["log"].endswith("S_claude_task_386_direct_result.log")


def test_runner_direct_serializes_with_heavy(tmp_path, monkeypatch):
    _no_claude(monkeypatch)
    r, store = _runner(tmp_path, monkeypatch, {"d": ("claude_task_386_direct.txt", order_text(REF, ["--dry-run"]))})
    r.heavy.add("running")
    r.step(once=False)
    r.pool.shutdown(wait=True)
    assert store.claimed == []
