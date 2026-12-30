"""칸 생성의 메타 단계(제목·훅·태그·FAQ)도 금지어를 검사하고, 걸리면 사유를 붙여 다시 요청한다.
(2026-12-30: 본문 칸은 검사했지만 메타는 안 해서 '다양한'이 FAQ 등으로 새 최종 검수에서 반려)"""
import json

from blog_auto import sectioned

P = "금리가 왜 오르는지 몰라 불편했어요. 그래서 3개월 흐름을 차근차근 비교해 정리했어요. 확인해 보면 차이가 꽤 컸어요."


def _make_gen(meta_variants, seen):
    it = iter(meta_variants)

    def gen(prompt, config=None):
        if "글 전체 메타만" in prompt:
            seen.append(prompt)
            return {"text": json.dumps(next(it), ensure_ascii=False)}
        if "table_rows" in prompt and "비교표만" in prompt:
            return {"text": json.dumps({"table_rows": [["항목", "A"], ["x", "1"], ["y", "2"]]}, ensure_ascii=False)}
        return {"text": json.dumps({"paragraphs": [P + P[:35]] * 3}, ensure_ascii=False)}
    return gen


def _meta(faq_a="a", hook="불편했어요", title="금리 왜 올랐나"):
    return {"title": title, "hook": hook, "tags": list("abcde"),
            "faq": [{"q": "q", "a": faq_a}, {"q": "q", "a": "a"}], "fact_used": []}


def test_banned_word_in_faq_triggers_retry_with_reason():
    seen = []
    g = _make_gen([_meta(faq_a="결론적으로 방법이 있어요"), _meta()], seen)
    d = sectioned.build(g, "sys", "{}", "금리", chars=(1300, 2000))
    assert d is not None and len(seen) == 2
    assert "금지어" in seen[1] and "결론적으로" in seen[1]
    assert all("결론적으로" not in str(f) for f in d["faq"])


def test_banned_word_in_hook_or_title_also_retried():
    seen = []
    g = _make_gen([_meta(hook="완벽한 불편"), _meta(title="무조건 오르는 금리 흐름"), _meta()], seen)
    d = sectioned.build(g, "sys", "{}", "금리", chars=(1300, 2000))
    assert d is not None and len(seen) == 3


def test_clean_meta_needs_one_call():
    seen = []
    d = sectioned.build(_make_gen([_meta()], seen), "sys", "{}", "금리", chars=(1300, 2000))
    assert d is not None and len(seen) == 1
