"""396 claim_check 계약 (네트워크 불필요 — generate 주입)."""
import json

from ai_gateway import claim_check as cc

SCRIPT = "현대차 영업이익률은 7.8%에서 5.6%로 떨어졌습니다. 이 달에 판매는 12만 3000대입니다."
GOOD = {"claims": [
    {"text": "7.8%에서 5.6%", "kind": "official", "source": "각사 실적", "formula": "", "issue": "none", "fix": ""},
    {"text": "12만 3000대", "kind": "computed", "source": "", "formula": "4만1000×3", "issue": "rounding", "fix": ""},
    {"text": "떨어졌습니다", "kind": "weird", "source": "", "formula": "", "issue": "bogus", "fix": ""},
]}


def gen_ok(prompt):
    return {"text": "```json\n" + json.dumps(GOOD, ensure_ascii=False) + "\n```잡글"}


def test_prompt_has_refutation_and_script():
    p = cc.build_prompt(SCRIPT, None)
    assert "틀렸다는 걸 증명" in p and SCRIPT in p and "JSON" in p


def test_parse_normalizes():
    cl = cc.parse_response(gen_ok("")["text"])
    assert [c["kind"] for c in cl] == ["official", "computed", "assumed"]
    assert cl[2]["issue"] == "unsupported"
    assert cc.parse_response("not json") == []


def test_run_flags_and_table():
    r = cc.run_claim_check(SCRIPT, generate=gen_ok)
    assert r["ok"] and not r["skipped"]
    assert {f["issue"] for f in r["flags"]} == {"rounding", "unsupported"}
    for w in ("공식값", "계산값", "가정값", "4만1000×3", "사람 재검토"):
        assert w in r["table"]


def test_contradiction_blocks():
    bad = {"claims": [{"text": "5.6%", "kind": "official", "source": "x", "issue": "contradiction", "fix": "5.7%"}]}
    r = cc.run_claim_check(SCRIPT, generate=lambda p: {"text": json.dumps(bad)})
    assert not r["ok"]
    new, applied = cc.apply_fixes(SCRIPT, r["claims"])
    assert "5.7%" in new and len(applied) == 1
    # 대본에 없거나 2회 이상이면 치환 안 함
    assert cc.apply_fixes("a", r["claims"])[0] == "a"
    assert cc.apply_fixes("5.6% 5.6%", r["claims"])[0] == "5.6% 5.6%"


def test_model_failure_is_warning_only():
    r = cc.run_claim_check(SCRIPT, generate=lambda p: {"text": None, "error": "429"})
    assert r["ok"] and r["skipped"] and r["error"]


def test_no_numbers_skips_model():
    called = []
    r = cc.run_claim_check("안녕하세요 반갑습니다", generate=lambda p: called.append(1) or {"text": "{}"})
    assert r["skipped"] and not called


def test_facts_promote_to_official():
    facts = [{"text": "12만 3000대", "source": "공시", "as_of": "2026-12"}]
    r = cc.run_claim_check(SCRIPT, facts, generate=gen_ok)
    row = next(c for c in r["claims"] if "12만" in c["text"])
    assert row["kind"] == "official" and row["source"] == "공시"
