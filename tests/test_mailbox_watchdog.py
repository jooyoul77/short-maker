"""우체통 감시 데몬 판정 계약: 주열님 글에 wait 초 안에 아무도 답하지 않으면 알림 대상이 된다(구현 tools/mailbox_watchdog.py)."""
import pytest

wd = pytest.importorskip("tools.mailbox_watchdog")

NOW = 1000.0


def _m(i, frm, t, **kw):
    return {"id": i, "from": frm, "to": "all", "type": "note", "text": "x", "t": t, **kw}


def test_owner_msg_without_reply_after_wait_is_pending():
    assert wd.pending_unanswered([_m(1, "owner", NOW - 31)], now=NOW) == [1]


def test_young_message_is_not_pending():
    assert wd.pending_unanswered([_m(1, "owner", NOW - 10)], now=NOW) == []


def test_any_ai_reply_with_larger_id_clears_it():
    for who in ("pickle", "worker_claude", "desktop_claude"):
        ms = [_m(1, "owner", NOW - 60), _m(2, who, NOW - 50)]
        assert wd.pending_unanswered(ms, now=NOW) == [], who


def test_system_notice_and_owner_msgs_do_not_count_as_reply():
    ms = [_m(1, "owner", NOW - 60), _m(2, "system", NOW - 40), _m(3, "owner", NOW - 35)]
    assert wd.pending_unanswered(ms, now=NOW) == [1, 3]


def test_one_reply_after_two_owner_msgs_answers_both():
    ms = [_m(1, "owner", NOW - 90), _m(2, "owner", NOW - 80), _m(3, "pickle", NOW - 70)]
    assert wd.pending_unanswered(ms, now=NOW) == []


def test_already_notified_is_skipped_and_custom_wait():
    ms = [_m(1, "owner", NOW - 60)]
    assert wd.pending_unanswered(ms, now=NOW, notified={1}) == []
    assert wd.pending_unanswered(ms, now=NOW, wait=120) == []


def test_notice_text_is_plain_and_has_id():
    s = wd.notice_text(7, 30)
    assert "7" in s and "30" in s and len(s) <= 200


def test_single_instance_lock_blocks_second_and_releases_after_close(tmp_path):
    import os
    lock = tmp_path / "wd.lock"
    assert wd._single_instance(lock) is True
    assert wd._single_instance(lock) is False                       # 같은 잠금을 두 번째로 잡을 수 없다(두 데몬 → 알림 2번 방지)
    os.close(wd._LOCK_FD)
    assert wd._single_instance(lock) is True                        # 닫히면(프로세스 종료) 다시 잡을 수 있다
    os.close(wd._LOCK_FD)
