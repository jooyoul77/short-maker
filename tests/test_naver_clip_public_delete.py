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
