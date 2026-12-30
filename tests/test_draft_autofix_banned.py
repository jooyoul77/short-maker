"""수정(revise) 모델이 길이를 채우다 금지어(을 통해·를 통해·다양한·측면에서)를 되살리는 문제.
기계적으로 안전한 4개만 검사 전에 자동으로 바꾼다. 나머지 금지어는 건드리지 않는다."""
from blog_auto import draft as dr


def _d(**kw):
    base = {"title": "제목", "hook": "훅", "body_markdown": "본문", "faq": [{"q": "질문", "a": "답"}], "tags": list("abcde")}
    base.update(kw)
    return base


def test_replaces_four_safe_phrases_in_body_title_hook_and_faq():
    d = _d(title="백업을 통해 복구하기", hook="다양한 장애", body_markdown="서버를 통해 보고 이 측면에서 봐요. 백업을 통해 해요.",
           faq=[{"q": "다양한 방법은?", "a": "도구를 통해 해요"}])
    out = dr.autofix_banned(d)
    assert out["title"] == "백업으로 복구하기"
    assert out["hook"] == "여러 장애"
    assert out["body_markdown"] == "서버로 보고 이 면에서 봐요. 백업으로 해요."
    assert out["faq"] == [{"q": "여러 방법은?", "a": "도구로 해요"}]


def test_other_banned_phrases_are_left_alone():
    d = _d(body_markdown="결론적으로 제공합니다")
    assert dr.autofix_banned(d)["body_markdown"] == "결론적으로 제공합니다"


def test_returns_same_dict_object_and_tolerates_missing_fields():
    d = {"title": "백업을 통해"}
    out = dr.autofix_banned(d)
    assert out is d and d["title"] == "백업으로"
    assert dr.autofix_banned({}) == {}


def test_no_change_when_clean():
    d = _d()
    assert dr.autofix_banned(d) == _d()


def test_internal_step_names_that_leak_are_replaced():
    from blog_auto import gates
    d = {"title": "t", "hook": "h", "body_markdown": "이번 자료 수집 단계에서 수집한 자료와 수집된 자료, 키워드 선정, 주제 선정, 키워드·주제 선정을 봐요"}
    out = dr.autofix_banned(d)
    assert not gates.leak_gate(out)["block"], out["body_markdown"]
