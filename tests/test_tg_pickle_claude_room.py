import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import telegram_bridge as b
import tg_pickle_direct as pd
import tg_topic_router as tr

GROUP, ME = "-1005837595428", "42"
TMAP = {"77": "pickle_claude"}


def _msg(text):
    return {"chat": {"id": int(GROUP)}, "from": {"id": int(ME), "is_bot": False}, "text": text,
            "message_thread_id": 77}


def test_topic_key_and_prefix():
    assert tr.topic_map({"TG_TOPIC_PICKLE_CLAUDE": "77"}) == {"77": "pickle_claude"}
    assert pd.line_for("pickle_claude", "안녕") == "[피클↔클로] 안녕"


def test_plain_goes_to_pickle(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    dr, saved, sent = [], [], []
    r = b.handle_topic(_msg("상태 알려줘"), GROUP, sent.append, users={ME}, tmap=TMAP, update_id=9,
                       direct=lambda *a: dr.append(a), direct_save=lambda *a, **k: saved.append(a))
    assert r == "pickle" and dr == [("pickle_claude", "상태 알려줘", 9)] and not saved


def test_owner_text_is_logged_to_mailbox_but_strangers_and_reset_are_not(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    logged = []
    kw = dict(users={ME}, tmap=TMAP, update_id=9, direct=lambda *a: None,
              direct_save=lambda *a, **k: None, mailbox_log=logged.append)
    b.handle_topic(_msg("일반 대화"), GROUP, lambda t: None, **kw)
    b.handle_topic(_msg("@클로 이어서"), GROUP, lambda t: None, **kw)
    stranger = {"chat": {"id": int(GROUP)}, "from": {"id": 999, "is_bot": False}, "text": "끼어들기", "message_thread_id": 77}
    assert b.handle_topic(stranger, GROUP, lambda t: None, **kw) == "ignored"
    assert logged == ["일반 대화", "@클로 이어서"]                                         # 낯선 발신자 글은 기록 안 함


def test_mention_goes_to_claude_queue(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    dr, saved, sent = [], [], []
    r = b.handle_topic(_msg("@클로 로그 정리해줘"), GROUP, sent.append, users={ME}, tmap=TMAP, update_id=9,
                       direct=lambda *a: dr.append(a), direct_save=lambda *a, **k: saved.append(a))
    assert r == "claude_direct" and not dr
    assert saved == [("로그 정리해줘", 9, "77")]
    assert sent == []  # 접수 회신 제거(실시간 대화)
