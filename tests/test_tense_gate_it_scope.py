"""IT 슬롯에서는 '운영 중'(서버·시스템 운영)을 현재형 이벤트 표현으로 막지 않는다. 이벤트 표현은 그대로 막는다."""
from blog_auto import gates

STALE = {"stale": True, "why": ["source_age_30d"]}


def _d(text):
    return {"title": "t", "body_markdown": text}


def test_it_slot_allows_server_operation_phrase():
    assert not gates.tense_gate(_d("서버를 운영 중이라면 백업이 필요해요"), STALE, "blogger_0800")["block"]


def test_it_slot_still_blocks_event_phrase():
    g = gates.tense_gate(_d("지금 이벤트 중이에요"), STALE, "blogger_0800")
    assert g["block"] and "이벤트 중" in g["hits"]


def test_non_it_slot_and_legacy_call_still_block_operation_phrase():
    assert gates.tense_gate(_d("매장을 운영 중이에요"), STALE)["block"]
    assert gates.tense_gate(_d("매장을 운영 중이에요"), STALE, "naver_1930")["block"]
