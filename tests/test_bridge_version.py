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


def test_watched_files_cover_in_process_exec_modules():
    """브리지 안에서 import 되는 실행 모듈이 감시 목록에 있어야 수정 후 옛 코드로 도는 일이 없다."""
    from pathlib import Path
    for f in ("tools/blogger_blog_ops.py", "tools/naver_blog_ops.py", "tools/profile_lock.py",
              "tools/google_official_api.py", "tools/update_blogger_post.py"):
        assert f in bv.FILES and (bv.ROOT / f).is_file(), f
