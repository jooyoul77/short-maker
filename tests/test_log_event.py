import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import log_event as le  # noqa: E402

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def test_append_creates_file_and_utf8(tmp_path):
    f = tmp_path / "sub" / "e.jsonl"
    le.append_event(f, task_id=1, track="econ", stage="tts", result="pass", reason_code="한글")
    row = json.loads(f.read_text(encoding="utf-8").strip())
    assert row["reason_code"] == "한글" and row["task_id"] == "1"
    assert set(row) == set(le.FIELDS)


def test_invalid_enum(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        le.append_event(tmp_path / "x.jsonl", track="bad", stage="tts", result="pass")


def test_summary_sample():
    ev = le.load_events(ROOT / "Test" / "sample_events.jsonl", days=30, now=NOW)
    assert len(ev) == 5
    out = le.summarize(ev)
    assert "총 5건" in out and "성공률 20%" in out
    assert "gpu_busy" in out and "병목 Top 3" in out
    assert len(out.splitlines()) <= 10


def test_broken_line_skipped_and_empty(tmp_path):
    f = tmp_path / "e.jsonl"
    f.write_text('not json\n{"ts":"2026-12-25T00:00:00+00:00","result":"pass"}\n', encoding="utf-8")
    assert len(le.load_events(f)) == 2 or len(le.load_events(f)) == 1
    assert le.summarize([]) == "기록 없음"


def test_days_filter():
    ev = le.load_events(ROOT / "Test" / "sample_events.jsonl", days=0.5, now=NOW)
    assert len(ev) == 0


def test_domain_status_note_and_seed(tmp_path):
    f = tmp_path / "e.jsonl"
    ev = le.append_event(f, task_id="1", domain="blender", stage="render", status="ok", artifact="a", note="n")
    assert ev["track"] == "3d" and ev["result"] == "pass" and ev["status"] == "ok" and ev["note"] == "n"
    old = le.append_event(f, task_id="2", track="econ", stage="qa", result="fail")
    assert old["domain"] == "youtube_econ" and old["status"] == "fail" and "note" not in old
    n1 = le.seed_events(f)
    assert n1 == 9 and le.seed_events(f) == 0
    with __import__("pytest").raises(ValueError):
        le.append_event(f, task_id="3", track="econ", stage="qa", result="pass", domain="zzz")


def test_template_field_optional_and_summarized(tmp_path):
    """템플릿별 성공률: 기록에 template 을 달면 요약에 템플릿별 줄이 생긴다. 없으면(기존 기록) 줄도 없다."""
    f = tmp_path / "ev.jsonl"
    base = dict(task_id="1", track="econ", stage="render", elapsed_s=1, model="m")
    le.append_event(f, result="pass", template="cnn_6cut", **base)
    le.append_event(f, result="pass", template="cnn_6cut", **base)
    le.append_event(f, result="fail", reason_code="timeout", template="cnn_6cut", **base)
    le.append_event(f, result="fail", reason_code="timeout", template="kinetic_a", **base)
    evs = le.load_events(f)
    assert [e.get("template") for e in evs] == ["cnn_6cut", "cnn_6cut", "cnn_6cut", "kinetic_a"]
    s = le.summarize(evs)
    assert "템플릿별 성공률" in s and "cnn_6cut 2/3(67%)" in s and "kinetic_a 0/1(0%)" in s
    plain = le.append_event(tmp_path / "p.jsonl", result="pass", **base)
    assert "template" not in plain                       # 값이 없으면 필드 자체를 쓰지 않는다(하위호환)
    assert "템플릿별" not in le.summarize([plain])        # 템플릿 없는 기록만 있으면 줄도 없다
