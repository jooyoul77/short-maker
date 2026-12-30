"""칸 본문이 상한(smax+60)을 넘으면 그 칸만 줄여 다시 쓰게 한다 — 6칸 합이 상한을 넘어 조립 전체가 실패하던 문제(2026-12-30)."""
import json

from blog_auto import sectioned

META = {"title": "ReaR 복구 어떻게 하나요", "hook": "복구가 안 되면 하루가 날아가요", "tags": ["a", "b", "c", "d", "e"],
        "faq": [{"q": "q1", "a": "a1"}, {"q": "q2", "a": "a2"}], "fact_used": []}
TABLE = {"table_rows": [["항목", "A", "B"], ["가", "1", "2"], ["나", "3", "4"]]}


def _paras(each):
    return {"paragraphs": [("가" * (each // 3) + ". ") * 3] * 3}


def _gen_factory(first_each, retry_each, seen):
    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            return {"text": json.dumps(META)}
        if "비교표만" in prompt:
            return {"text": json.dumps(TABLE)}
        seen.append("줄여" in prompt)
        return {"text": json.dumps(_paras(retry_each if "줄여" in prompt else first_each))}
    return gen


def test_absurdly_long_section_is_asked_to_shorten_then_assembles():
    seen = []
    d = sectioned.build(_gen_factory(300, 90, seen), "sys", "facts", "키워드")
    assert d is not None and any(seen) and len(d["body_markdown"]) <= 2000


def test_moderately_long_sections_are_trimmed_by_code_not_rejected():
    seen = []
    d = sectioned.build(_gen_factory(135, 135, seen), "sys", "facts", "키워드")   # 칸당 약 400자 × 6 = 2,400자 > 2,000
    assert d is not None and not any(seen) and len(d["body_markdown"]) <= 2000


def test_in_range_section_is_not_retried():
    seen = []
    d = sectioned.build(_gen_factory(90, 90, seen), "sys", "facts", "키워드")
    assert d is not None and not any(seen)
