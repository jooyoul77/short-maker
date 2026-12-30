"""근거 자료가 0건인 키워드는 글을 쓰기 전에 건너뛰고 다음 후보로 넘어간다(최대 2번)."""
from blog_auto import gates

EMPTY = {"source": "none", "summary": "", "sources": [], "products": [], "warnings": ["facts_empty"]}
GOOD = {"source": "rss", "summary": "요약", "sources": ["https://x.test/a"], "products": [], "warnings": []}


def _getter(table, calls):
    def g(kw):
        calls.append(kw)
        return table[kw]
    return g


def test_first_keyword_ok_no_extra_calls():
    calls = []
    kw, f, skipped = gates.pick_keyword_with_facts("A", GOOD, ["A", "B"], _getter({"B": GOOD}, calls))
    assert (kw, f, skipped, calls) == ("A", GOOD, [], [])


def test_skips_empty_keyword_to_next_candidate():
    calls = []
    kw, f, skipped = gates.pick_keyword_with_facts("A", EMPTY, ["A", "B", "C"], _getter({"B": GOOD, "C": GOOD}, calls))
    assert kw == "B" and f is GOOD and skipped == ["A"] and calls == ["B"]


def test_gives_up_after_two_alternatives_and_keeps_last_empty():
    calls = []
    kw, f, skipped = gates.pick_keyword_with_facts("A", EMPTY, ["A", "B", "C", "D"],
                                                   _getter({"B": EMPTY, "C": EMPTY, "D": GOOD}, calls))
    assert calls == ["B", "C"] and kw == "C" and f is EMPTY and skipped == ["A", "B"]
    assert gates.facts_gate(f)["block"] is True
