"""F-040(경제 시세 글 규칙)이 IT 전용 슬롯(blogger_0800)의 로컬 검수에 적용돼 계속 반려되던 문제.
규칙 문구에 적용 범위를 명시했는지, 그리고 IT 슬롯 프롬프트에도 그 문구가 실려 검수 모델이 볼 수 있는지 고정한다."""
from blog_auto import feedback, slots


def _rule(fb, rid):
    return next(r for r in fb["rules"] if r["id"] == rid)


def test_f040_text_states_it_posts_are_excluded():
    fb = feedback.load()
    txt = _rule(fb, "F-040")["rule"]
    assert "IT" in txt and "적용하지 않는다" in txt


def test_f040_note_reaches_the_review_prompt_of_the_it_slot():
    fb = feedback.load()
    assert slots.is_it_slot("blogger_0800")
    prompt = feedback.prompt_text(fb, "blogger_0800")
    assert "F-040" in prompt and "적용하지 않는다" in prompt
