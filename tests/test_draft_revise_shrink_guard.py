"""수정(revise) 단계에서 모델이 글을 크게 줄여 놓으면 새 글로 갈아끼우지 않고 원본을 유지한다.
(2026-12-30: 1,578자 글이 수정 후 969자로 줄어 글자수 미달로 반려)"""
from blog_auto import draft as dr


def _d(n):
    return {"title": "t", "body_markdown": "가" * n, "tags": list("abcde")}


def test_keeps_new_draft_when_length_is_similar():
    assert dr.revise_accepted(_d(1500), _d(1400)) is True


def test_keeps_new_draft_when_longer():
    assert dr.revise_accepted(_d(1200), _d(1600)) is True


def test_rejects_new_draft_that_shrinks_a_lot():
    assert dr.revise_accepted(_d(1578), _d(969)) is False


def test_threshold_is_85_percent():
    assert dr.revise_accepted(_d(1000), _d(850)) is True
    assert dr.revise_accepted(_d(1000), _d(849)) is False


def test_missing_body_is_rejected():
    assert dr.revise_accepted(_d(1000), {"title": "t"}) is False
    assert dr.revise_accepted(_d(0), _d(10)) is True       # 원본이 비어 있으면 비교할 것이 없다
