from datetime import datetime
from studio import quota_park as qp


def test_detect_and_parse():
    now = datetime(2026, 12, 23, 2, 0)
    assert qp.is_quota_error("Claude usage limit reached. resets at 3:10am")
    assert qp.is_quota_error("HTTP 429") and not qp.is_quota_error("syntax error")
    assert qp.parse_resume_at("resets at 3:10am", now).hour == 3
    assert qp.parse_resume_at("알 수 없음", now) == datetime(2026, 12, 23, 2, 15)  # 기본 +15분


def test_park_resume_retry_limit(tmp_path):
    (tmp_path / "orders").mkdir()
    now = datetime(2026, 12, 23, 2, 0)
    for i in range(3):
        f = tmp_path / "orders" / "a.json"; f.write_text("{}")
        r = qp.park(tmp_path, f, "429", now)
        if i < 3 - 1 or i == 2 and False:
            pass
        if i == 3:
            break
        assert (r.parent.name == "paused_quota") == (i <= 2)
        if r.parent.name != "paused_quota":
            break
        assert qp.resume_due(tmp_path, now) == []
        assert qp.resume_due(tmp_path, datetime(2026, 12, 23, 3)) == ["a.json"]
        assert (tmp_path / "orders" / "a.json").exists()
    f = tmp_path / "orders" / "a.json"
    assert qp.park(tmp_path, f, "429", now) == f  # retry>2 → 일반 실패 처리
