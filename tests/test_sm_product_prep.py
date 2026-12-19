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


# ───────── 훅 가격 정합성 게이트 (short_27: "5만원 이하" vs 최저가 201,520원) ─────────
def _cands(*pairs):
    return {"candidates": [{"type": t, "score": 1.0, "count": 1, "examples": ex} for t, ex in pairs]}


def _raw(price):
    return {"id": "p1", "name": "워셔블 카본매트", "specs": {"크기": "60cm"}, "price_min": price,
            "reviews": {"cons": ["무겁다"], "safety": []}, "competitor_videos": []}


def test_price_conflicts_detection():
    pc = product_brief.price_conflicts
    assert pc("5만원 이하로 끝", 201520)
    assert pc("3천원대 매트", 201520)
    assert not pc("5만원 이하로 끝", 49800)
    assert not pc("20만원대 매트", 201520)
    assert pc("20만원 미만", 201520)  # 201,520 은 20만 미만이 아님
    assert not pc("문제 3가지", 201520) and not pc("5만원 이하", None)


def test_brief_falls_back_to_next_hook():
    h = _cands(("number", ["5만원 이하 매트 3개"]), ("compare", ["이거랑 저거 뭐가 다를까"]))
    b = product_brief.build(_raw(201520), h)
    assert b["hook_type"] == "compare" and b["hook_check"]["status"] == "fallback"
    assert "5만원" not in b["slots"][0]["line"]


def test_brief_rewrites_when_all_hooks_conflict():
    h = _cands(("number", ["5만원 이하 매트 3개"]), ("pain", ["3천원대 매트"]))
    b = product_brief.build(_raw(201520), h)
    assert b["hook_check"]["status"] == "rewritten"
    assert "20만 원대부터" in b["slots"][0]["line"] and "201,520" not in b["slots"][0]["line"] and not product_brief.price_conflicts(b["slots"][0]["line"], 201520)


def test_qa_blocks_hook_price_mismatch(env, monkeypatch):
    from sm.artifacts import gates
    h = _cands(("number", ["5만원 이하 매트 3개"]))
    b = product_brief.build(_raw(201520), h)
    b["slots"][0]["line"] = "5만원 이하 매트 3개"  # 폴백·재작성을 우회한 오염 시안
    d = env / "adir"
    d.mkdir()
    (d / "brief.json").write_text(json.dumps(b, ensure_ascii=False), encoding="utf-8")
    errs = gates.check_brief(d, {"title_candidates": ["x"]})
    assert any("가격 불일치" in e for e in errs)
