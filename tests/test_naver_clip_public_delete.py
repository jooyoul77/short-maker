from studio.uploaders import naver_clip_uploader as n


def test_public_delete_rejects_non_test_title():
    class P:  # 브라우저를 건드리면 AttributeError → 가드가 먼저 막아야 한다
        pass
    assert n.delete_public_test_clip(P(), "운영 클립 제목") == {"ok": False, "status": "not_test_title"}
    assert n.delete_public_test_clip(P(), "[TEST] 제목 ")["status"] == "not_test_title"


def test_public_update_rejects_non_test_title():
    class P:
        pass
    assert n.update_public_test_clip(P(), "운영 제목", "[TEST] x")["status"] == "not_test_title"
    assert n.update_public_test_clip(P(), "[TEST] x", "운영 제목")["status"] == "not_test_title"


def test_launch_retry_only_on_target_closed():
    calls = []

    def flaky(pw, prof, headless):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("Target page, context or browser has been closed")
        return "ctx"

    assert n.launch_retry(None, "p", True, launcher=flaky, sleep=lambda s: None) == "ctx" and len(calls) == 3

    def other(pw, prof, headless):
        raise RuntimeError("다른 오류")

    import pytest
    with pytest.raises(RuntimeError):
        n.launch_retry(None, "p", True, launcher=other, sleep=lambda s: None)
