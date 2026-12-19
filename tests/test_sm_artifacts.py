"""아티팩트 승격 레일 계약: 환경 가드·상태 전이·해시 잠금·컨펌 차단."""
import json

import pytest

from sm.artifacts import gates, pipeline as p
from sm.artifacts.store import Artifact, STATES


@pytest.fixture
def blog(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setenv("SM_ENV", "test")
    p.build_blog("b1")
    return "b1"


def env(m, v):
    m.setenv("SM_ENV", v)


def test_build_needs_test_env(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path))
    monkeypatch.setenv("SM_ENV", "prod")
    with pytest.raises(PermissionError):
        p.build_blog("x")


def test_full_cycle_and_gates(blog, monkeypatch):
    assert Artifact(blog).data["state"] == "TEST_BUILT"
    env(monkeypatch, "qa"); p.qa(blog)
    env(monkeypatch, "prod")
    with pytest.raises(PermissionError):      # 컨펌 없이 차단
        p.publish(blog, dry_run=True)
    p.approve(blog)
    d = p.publish(blog, dry_run=True)
    assert d["state"] == "PROD_READY" and STATES.index(d["state"]) == 3


def test_real_publish_disabled(blog, monkeypatch):
    env(monkeypatch, "qa"); p.qa(blog); p.approve(blog)
    env(monkeypatch, "prod")
    with pytest.raises(PermissionError):
        p.publish(blog, dry_run=False)


def test_tamper_blocked(blog, monkeypatch):
    env(monkeypatch, "qa"); p.qa(blog); p.approve(blog)
    (Artifact(blog).dir / "draft.md").write_text("변조", encoding="utf-8")
    env(monkeypatch, "prod")
    with pytest.raises(PermissionError):
        p.publish(blog, dry_run=True)


def test_qa_rejects_banned_and_tamper(blog, monkeypatch):
    env(monkeypatch, "qa")
    (Artifact(blog).dir / "draft.md").write_text("x", encoding="utf-8")
    with pytest.raises(RuntimeError):
        p.qa(blog)


def test_qa_wrong_env_and_skip_state(blog, monkeypatch):
    with pytest.raises(PermissionError):
        p.qa(blog)                              # SM_ENV=test
    with pytest.raises(PermissionError):
        p.approve(blog)                         # QA 전 컨펌 불가


def test_blog_gate_rules():
    m = {"title": "에어프라이어 후기 한 달 솔직 리뷰", "keyword": "에어프라이어", "disclosure": "광고 아님"}
    import pathlib, tempfile
    with tempfile.TemporaryDirectory() as t:
        (pathlib.Path(t) / "draft.md").write_text("에어프라이어 " + "가" * 50 + " 최고의", encoding="utf-8")
        errs = gates.check_blog(pathlib.Path(t), m)
    assert any("금지어" in e for e in errs) and any("200자" in e for e in errs)
