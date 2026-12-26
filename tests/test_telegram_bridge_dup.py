import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import telegram_bridge as tb  # noqa: E402


def test_duplicate_note_goes_to_separate_file(tmp_path, capsys):
    f = tmp_path / "dup.log"
    tb.note_duplicate(f)
    assert "이미 브리지가 실행 중" in f.read_text(encoding="utf-8")
    assert capsys.readouterr().out == ""
