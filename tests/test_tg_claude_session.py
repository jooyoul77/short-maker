import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import tg_claude_session as s  # noqa: E402
import telegram_bridge as tb  # noqa: E402


def test_save_load_clear(tmp_path):
    p = tmp_path / "s.json"
    assert s.load(p) is None
    s.save("abc-123", p)
    assert s.load(p) == "abc-123"
    s.save("def", p)
    assert s.load(p) == "def"
    s.clear(p)
    assert s.load(p) is None
    s.clear(p)  # 없어도 예외 없음


def test_is_reset():
    for w in ("/reset", "/new", "초기화", " /NEW "):
        assert s.is_reset(w)
    assert not s.is_reset("hello")


def test_wants_session():
    assert s.wants_session("# route: claude\n# resume_session: pickle_claude\n")
    assert not s.wants_session("# resume_session: other\n")
    assert not s.wants_session("# route: claude\n# reply_topic: 707\n")


def test_direct_task_header_only_for_session(tmp_path):
    f = tb.save_direct_task("안녕", 1, "1174", orders=tmp_path, session=True)
    assert s.wants_session(f.read_text(encoding="utf-8"))
    g = tb.save_direct_task("안녕", 2, "707", orders=tmp_path)
    assert not s.wants_session(g.read_text(encoding="utf-8"))
