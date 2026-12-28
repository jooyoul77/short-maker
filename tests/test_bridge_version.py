import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import bridge_version as bv  # noqa: E402


def test_fresh_is_ok_then_stale_after_edit(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x=1", encoding="utf-8")
    st = tmp_path / "v.json"
    rec = bv.write_running(path=st, files=[f.name], root=tmp_path)
    assert rec["hash"] and bv.check(path=st, files=[f.name], root=tmp_path)["ok"] is True
    f.write_text("x=2", encoding="utf-8")  # 디스크만 수정, 프로세스는 옛 코드
    r = bv.check(path=st, files=[f.name], root=tmp_path)
    assert r["ok"] is False and r["running"] != r["disk"]


def test_no_record_is_not_ok(tmp_path):
    assert bv.check(path=tmp_path / "none.json", files=[], root=tmp_path)["ok"] is False


def test_default_files_exist():
    assert bv.code_hash()
