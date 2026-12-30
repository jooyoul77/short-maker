"""sectioned.build 가 None 을 돌려줄 때 사유를 LAST_FAIL 에 남기고, draft 가 경고로 기록한다(조용한 통짜 폴백 방지)."""
from blog_auto import sectioned


def _dead_gen(prompt, config=None):
    return {"text": None, "error": "모두 실패", "provider": None, "model": None}


def test_last_fail_records_reason_when_meta_fails():
    assert sectioned.build(_dead_gen, "sys", "facts", "키워드") is None
    assert sectioned.LAST_FAIL.startswith("meta:")


def test_last_fail_reset_at_start_of_build():
    sectioned.LAST_FAIL = "이전 실패"
    sectioned.build(_dead_gen, "sys", "facts", "키워드")
    assert sectioned.LAST_FAIL != "이전 실패"
