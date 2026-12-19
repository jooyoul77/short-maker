"""제품 사전조사 → 훅분석 → L1~L6 시안 → 아티팩트 레일 (네트워크·GPU·발행 없음)."""
import json

import pytest

from sm.analyzers import hook_research
from sm.artifacts import pipeline as p
from sm.cli import main as cli
from sm.collectors import product_research as pr
from sm.engines import product_brief

SEED = json.loads((p.SAMPLES / "product_prep_seed.json").read_text(encoding="utf-8"))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SM_RAW_ROOT", str(tmp_path / "raw"))
    monkeypatch.setenv("SM_ARTIFACT_ROOT", str(tmp_path / "art"))
    monkeypatch.setenv("SM_ENV", "test")
    return tmp_path


def test_review_classification():
    assert pr.classify_review("충전 중 과열") == "safety"
    assert pr.classify_review("소음 아쉬워요") == "con"
    assert pr.classify_review("가벼워서 만족") == "pro"


def test_ingest_path_and_min_price(env):
    f = pr.ingest("x1", SEED)
    assert f == env / "raw" / "product_x1.json"
    d = pr.load(f)
    assert d["price_min"] == 59800 and d["reviews"]["safety"]


def test_ingest_rejects_no_cons(env):
    bad = {**SEED, "reviews": ["좋아요 만족"]}
    with pytest.raises(ValueError):
        pr.ingest("x2", bad)


def test_hook_top3_and_axes():
    h = hook_research.analyze(SEED["competitor_videos"])
    types = [c["type"] for c in h["candidates"]]
    assert len(types) == 3 and types[0] == "mistake"


def test_brief_avoids_recent_type(env):
    raw = pr.load(pr.ingest("x1", SEED))
    h = hook_research.analyze(raw["competitor_videos"])
    b = product_brief.build(raw, h, recent_types=["mistake"])
    assert b["hook_type"] != "mistake"
    assert [s["slot"] for s in b["slots"]] == ["L1", "L2", "L3", "L4", "L5", "L6"]


def test_full_rail_dry_run(env):
    d = p.build_brief("x1")
    assert d["state"] == "TEST_BUILT" and d["kind"] == "brief"
    monkey = pytest.MonkeyPatch()
    monkey.setenv("SM_ENV", "qa")
    assert p.qa("x1")["state"] == "QA_PASSED"
    p.approve("x1")
    monkey.setenv("SM_ENV", "prod")
    assert p.publish("x1", dry_run=True)["state"] == "PROD_READY"
    with pytest.raises(PermissionError):
        p.publish("x1", dry_run=False)
    monkey.undo()


def test_qa_catches_missing_downside(env, monkeypatch):
    p.build_brief("x1")
    f = env / "art" / "x1" / "brief.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["slots"][3]["line"] = "단점 없음"
    f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("SM_ENV", "qa")
    with pytest.raises(RuntimeError):
        p.qa("x1")


def test_cli_product_prep(env):
    assert cli.main(["product-prep", "x1"]) == 0
