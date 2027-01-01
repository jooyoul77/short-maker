"""저장 뒤 제목·설명 검증(saved_mismatch) — 설명이 안 바뀌어도 성공 처리되던 결함 회귀 방지."""
import youtube_uploader as yu


def test_desc_unchanged_is_failure():
    assert yu.saved_mismatch(None, "제목", "새 설명\n링크", "옛 설명") == "저장 뒤 설명이 요청과 다름(저장 안 됨)"


def test_desc_saved_passes_whitespace_normalized():
    assert yu.saved_mismatch(None, "제목", "a\nb  c", "a b c") is None


def test_title_mismatch_and_none_inputs():
    assert yu.saved_mismatch("새 제목", "옛 제목", None, None) == "저장 뒤 제목이 요청과 다름"
    assert yu.saved_mismatch(None, "제목", None, None) is None
