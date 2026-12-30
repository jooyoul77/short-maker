"""verdict=revise 라도 차단 사유(local_block)가 없으면(전부 경고로 낮춰진 결정론 항목 지적) 막지 않는다. 인자 없이 부르면 기존 동작."""
from blog_auto import gates

RV = {"verdict": "revise", "violations": [{"rule_id": "F-006"}]}


def test_legacy_call_still_blocks():
    assert gates.review_verdict_gate(RV)["block"]


def test_empty_local_block_does_not_block():
    assert not gates.review_verdict_gate(RV, [])["block"]


def test_nonempty_local_block_blocks_with_ids():
    g = gates.review_verdict_gate(RV, [{"rule_id": "F-008"}])
    assert g["block"] and g["code"] == "review_failed"
