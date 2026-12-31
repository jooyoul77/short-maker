from blog_auto import verify

FACTS = "rsync 는 2024 년에 3.3 버전이 나왔고 속도는 120MB 입니다."
BODY = ("## 제목 99\n\n"
        "처음엔 456건이 실패했어요. 그래서 `--bwlimit=500` 을 줬어요.\n\n"
        "```\nsleep 777\n```\n\n"
        "| 항목 | 88 |\n\n"
        "버전은 3.3 이에요.")


def test_finds_only_ungrounded_plain_sentences():
    assert verify.ungrounded_sentences(BODY, FACTS) == ["처음엔 456건이 실패했어요."]


def test_verify_applies_clean_fix_and_rejects_new_numbers():
    gen = lambda p: {"text": '{"fixes":[{"old":"처음엔 456건이 실패했어요.","new":"처음엔 여러 건이 실패했어요."}]}'}   # noqa: E731
    d, why = verify.verify(gen, {"body_markdown": BODY}, FACTS)
    assert why == "verified:1/1" and "456" not in d["body_markdown"] and "`--bwlimit=500`" in d["body_markdown"]
    bad = lambda p: {"text": '{"fixes":[{"old":"처음엔 456건이 실패했어요.","new":"처음엔 789건이 실패했어요."}]}'}   # noqa: E731
    d2, why2 = verify.verify(bad, {"body_markdown": BODY}, FACTS)
    assert why2 == "verify_none:1" and d2["body_markdown"] == BODY


def test_clean_body_makes_no_llm_call():
    def boom(p):
        raise AssertionError("호출되면 안 됨")
    assert verify.verify(boom, {"body_markdown": "버전은 3.3 이에요."}, FACTS)[1] == "clean"
