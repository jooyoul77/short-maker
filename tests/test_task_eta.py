import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import task_eta as te  # noqa: E402


def mk(tmp_path, rows):
    p = tmp_path / "u.jsonl"
    p.write_text("\n".join(json.dumps({"task": t, "rc": rc, "seconds": s}) for t, rc, s in rows), encoding="utf-8")
    return p


def test_kind_strips_ids():
    assert te.task_kind("claude_task_chat_8072323568.txt") == "claude_task_chat"
    assert te.task_kind("claude_task_337_broadcast_hybrid_tts.txt") == "claude_task_broadcast_hybrid_tts"


def test_median_eta(tmp_path):
    p = mk(tmp_path, [("claude_task_chat_1", 0, 600), ("claude_task_chat_2", 0, 1200),
                      ("claude_task_chat_3", 0, 900), ("claude_task_chat_4", 1, 5)])
    line = te.eta_line("claude_task_chat_9.txt", datetime(2026, 12, 26, 2, 30), p)
    assert line == "시작 02:30 · 예상 약 15분 (종료 ~02:45, 과거 3건 기준)"


def test_insufficient_samples(tmp_path):
    p = mk(tmp_path, [("claude_task_chat_1", 0, 600), ("claude_task_chat_2", 0, 700), ("other_3", 0, 50)])
    assert "예상 미정 (샘플 부족" in te.eta_line("claude_task_chat_9.txt", datetime(2026, 12, 26, 2, 30), p)


def test_missing_file(tmp_path):
    assert "예상 미정" in te.eta_line("x.txt", path=tmp_path / "none.jsonl")
