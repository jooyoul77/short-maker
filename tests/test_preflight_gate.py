"""tools/preflight_gate.py 순수 함수 계약. 영상·네트워크 0."""
from tools import preflight_gate as pg


def _cut(n, *types, script="대본"):
    return {"cut": n, "reasons": list(types), "script": script}


def test_classify_splits_listen_from_data():
    out = pg.classify([_cut(2, "mispronounced"), _cut(3, "number_subtitle"),
                       _cut(5, "mispronounced", "number_misread"), _cut(8, "mispronounced")])
    assert [c["cut"] for c in out["listen"]] == [2, 8]
    assert [c["cut"] for c in out["data"]] == [3, 5]
    assert out["data"][1]["reasons"] == ["mispronounced", "number_misread"]


def test_classify_accepts_dict_reasons_and_empty():
    assert pg.classify([]) == {"data": [], "listen": []}
    out = pg.classify([{"cut": 1, "reasons": [{"type": "mispronounced", "detail": "x"}], "script": "a"}])
    assert [c["cut"] for c in out["listen"]] == [1]


def test_format_report_pass_and_fail():
    ok = pg.format_report(True, {"data": [], "listen": []}, [])
    assert "합격" in ok and len(ok.splitlines()) <= 5
    bad = pg.format_report(False, {"data": [_cut(3, "number_subtitle")], "listen": [_cut(2, "mispronounced")]}, [{"cut": 8}])
    assert "불합격" in bad and "3" in bad and "number_subtitle" in bad
    assert "귀로" in bad and "2" in bad
    assert "8" in bad and len(bad.splitlines()) <= 5


def test_exit_code():
    assert pg.exit_code(True, {"data": [], "listen": []}) == 0
    assert pg.exit_code(False, {"data": [_cut(3, "number_subtitle")], "listen": []}) == 2
    assert pg.exit_code(False, {"data": [], "listen": [_cut(2, "mispronounced")]}) == 3


def test_script_runs_directly_with_help():
    """`python tools/preflight_gate.py` 처럼 파일로 직접 실행해도 ai_gateway 를 찾아야 한다(실제 영상 점검에서 발견된 오류)."""
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    r = subprocess.run([sys.executable, str(root / "tools" / "preflight_gate.py"), "--help"],
                       capture_output=True, text=True, cwd=str(root.parent), timeout=60)
    assert r.returncode == 0, r.stderr[-300:]
