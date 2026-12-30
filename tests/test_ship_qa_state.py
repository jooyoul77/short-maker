"""ship 이 QA 통과를 판단하는 기록(output/sm/state.json): key=검사한 커밋, test·qa 단계 모두 PASS 여야 한다."""
import json

from tools import ship


def _write(tmp_path, monkeypatch, data):
    p = tmp_path / "output" / "sm"
    p.mkdir(parents=True)
    (p / "state.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(ship, "TEST_ROOT", str(tmp_path))


def test_returns_key_when_test_and_qa_pass(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, {"key": "abc", "stages": {"test": {"status": "PASS"}, "qa": {"status": "PASS"}}})
    assert ship._qa_sha() == "abc"


def test_empty_when_a_stage_failed_or_missing(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, {"key": "abc", "stages": {"test": {"status": "PASS"}, "qa": {"status": "FAIL"}}})
    assert ship._qa_sha() == ""


def test_empty_when_stage_missing(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, {"key": "abc", "stages": {"test": {"status": "PASS"}}})
    assert ship._qa_sha() == ""


def test_empty_when_file_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(ship, "TEST_ROOT", str(tmp_path))
    assert ship._qa_sha() == ""
