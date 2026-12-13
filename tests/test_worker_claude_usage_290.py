# -*- coding: utf-8 -*-
"""#290 F: 클로드 호출 usage 기록 (claude CLI·네트워크 불필요)."""
import json

from studio import worker as w
from studio.queue.status import build_status

META = {"usage": {"input_tokens": 10, "output_tokens": 500, "cache_read_input_tokens": 9000,
                  "cache_creation_input_tokens": 100},
        "num_turns": 7, "total_cost_usd": 0.42, "session_id": "s1"}


def test_parse_json():
    out = json.dumps({"type": "result", "result": "안녕", **META})
    text, meta = w.parse_claude_output(out)
    assert text == "안녕" and meta["num_turns"] == 7 and meta["usage"]["output_tokens"] == 500
    assert "type" not in meta


def test_parse_text_and_empty():
    assert w.parse_claude_output("그냥 글") == ("그냥 글", {})
    assert w.parse_claude_output("") == ("", {})
    assert w.parse_claude_output("[1,2]") == ("[1,2]", {})


def test_claude_cmd_output_format(monkeypatch):
    monkeypatch.setattr(w.shutil, "which", lambda n: "claude")
    monkeypatch.delenv("CLAUDE_BRIDGE_ARGS", raising=False)
    monkeypatch.setattr(w, "_supports_max_turns", lambda e: True)
    monkeypatch.setattr(w, "_supports_output_format", lambda e: True)
    cmd = w.claude_cmd()
    assert "--output-format" in cmd and cmd[cmd.index("--output-format") + 1] == "json"
    monkeypatch.setattr(w, "_supports_output_format", lambda e: False)
    assert "--output-format" not in w.claude_cmd()
    monkeypatch.setattr(w, "_supports_output_format", lambda e: True)
    monkeypatch.setenv("CLAUDE_BRIDGE_ARGS", "--model haiku")
    assert "--output-format" not in w.claude_cmd()


def test_record_usage(monkeypatch, tmp_path):
    monkeypatch.setattr(w, "LOG_DIR", tmp_path)
    w.record_claude_usage("t1", 0, 12.3, "sonnet", 50, META)
    j = json.loads((tmp_path / "claude_usage.json").read_text(encoding="utf-8"))
    assert j["schema"] == "claude_usage_v1" and j["last"]["task"] == "t1" and j["last"]["turn_cap_hit"] is False
    assert j["today"]["tasks"] == 1 and j["today"]["output_tokens"] == 500
    w.record_claude_usage("t2", 0, 1, "sonnet", 7, META)   # 7/7 → 상한 도달
    j = json.loads((tmp_path / "claude_usage.json").read_text(encoding="utf-8"))
    assert j["today"]["tasks"] == 2 and j["last"]["turn_cap_hit"] is True
    assert len((tmp_path / "claude_usage.jsonl").read_text(encoding="utf-8").splitlines()) == 2


def test_build_status_has_claude(tmp_path):
    (tmp_path / "claude_usage.json").write_text(json.dumps({"schema": "claude_usage_v1", "today": {"tasks": 3}}), encoding="utf-8")
    d = build_status({"pending": 0}, local_dir=tmp_path)
    assert d["claude"]["today"]["tasks"] == 3
