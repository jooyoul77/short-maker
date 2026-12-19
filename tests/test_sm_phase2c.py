"""Phase 2-C: 레이더 raw → 뉴스 번들 → TEST_BUILT → QA_PASSED (네트워크·GPU·발행 없음)."""
import json

import pytest

from sm.artifacts import pipeline as p
from sm.collectors import radar

ROWS = [{"title": "나스닥 대반등 3.99% 상승", "url": "x", "views": 100, "summary": "간밤 나스닥이 크게 올랐어요"},
        {"title": "", "summary": "제목 없는 행은 버린다"}]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_RAW_ROOT", str(tmp_path / "raw"))
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    return tmp_path


def test_ingest_standard_format(env):
    f = radar.ingest("overseas_econ", ROWS, "radar", "2026-12-19")
    assert f.parent.name == "overseas_econ" and f.name.startswith("2026-12-19_")
    d = radar.load_raw(f)
    assert d["schema"] == "sm_raw_v1" and len(d["items"]) == 1


def test_ingest_rejects_empty(env):
    with pytest.raises(ValueError):
        radar.ingest("viral", [{"title": ""}], "radar")
    with pytest.raises(ValueError):
        radar.ingest("bogus", ROWS, "radar")


def test_test_to_qa_flow(env, monkeypatch):
    f = radar.ingest("overseas_econ", ROWS, "radar", "2026-12-19")
    monkeypatch.setenv("SM_ENV", "test")
    d = p.build_news("n1", f)
    assert d["state"] == "TEST_BUILT" and d["kind"] == "news"
    monkeypatch.setenv("SM_ENV", "qa")
    assert p.qa("n1")["state"] == "QA_PASSED"


def test_qa_blocks_banned_and_tamper(env, monkeypatch):
    f = radar.ingest("viral", [{"title": "무조건 오른다", "summary": "무조건 사세요"}], "radar", "2026-12-19")
    monkeypatch.setenv("SM_ENV", "test")
    p.build_news("n2", f)
    monkeypatch.setenv("SM_ENV", "qa")
    with pytest.raises(RuntimeError):
        p.qa("n2")


def test_build_blocked_outside_test(env, monkeypatch):
    f = radar.ingest("viral", ROWS, "radar", "2026-12-19")
    monkeypatch.setenv("SM_ENV", "qa")
    with pytest.raises(PermissionError):
        p.build_news("n3", f)
