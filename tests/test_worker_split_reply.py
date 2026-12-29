import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from worker import _split_reply  # noqa: E402


def test_short_reply_unchanged():
    assert _split_reply("안녕") == ["안녕"]


def test_long_reply_split_on_lines_with_counter_and_no_loss():
    text = "\n".join(f"줄{i} " + "가" * 100 for i in range(120))   # 약 12,600자
    parts = _split_reply(text)
    assert len(parts) >= 3 and all(len(p) <= 3520 for p in parts)
    assert parts[0].startswith("(1/") and parts[-1].startswith(f"({len(parts)}/")
    joined = "\n".join(p.split("\n", 1)[1] for p in parts)
    assert "줄0 " in joined and "줄119 " in joined


def test_extremely_long_is_capped():
    parts = _split_reply("가" * 100000)
    assert len(parts) == 6 and "생략" in parts[-1]
