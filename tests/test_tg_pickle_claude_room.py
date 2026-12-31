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


def test_wake_enqueues_worker_with_owner_header_and_gpu_lock(monkeypatch):
    import worker_wake as ww
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    dr, saved = [], []
    kw = dict(users={ME}, tmap=TMAP, update_id=9, direct=lambda *a: dr.append(a),
              direct_save=lambda *a, **k: saved.append(a), mailbox_log=lambda t: None)
    r = b.handle_topic(_msg("클로 음성 다시 만들어"), GROUP, lambda t: None, wake=lambda t: ww.Wake(True, "ok", True), **kw)
    assert r == "pickle_wake" and dr == [("pickle_claude", "클로 음성 다시 만들어", 9)]      # 피클에도 그대로 간다
    assert saved[0][0].startswith("[GPU 사용 중") and "[우체통 owner] 클로 음성 다시 만들어" in saved[0][0]
    saved.clear()
    r = b.handle_topic(_msg("오늘 날씨"), GROUP, lambda t: None, wake=lambda t: ww.Wake(False, "no_trigger"), **kw)
    assert r == "pickle" and not saved


def test_plain_goes_through_mailbox_flush_when_logged(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    dr, flushed = [], []
    kw = dict(users={ME}, tmap=TMAP, update_id=9, direct=lambda *a: dr.append(a), direct_save=lambda *a, **k: None,
              wake=lambda t: __import__("worker_wake").Wake(False, "no_trigger"))
    r = b.handle_topic(_msg("상태 알려줘"), GROUP, lambda t: None, mailbox_log=lambda t: 7, pickle_flush=lambda: flushed.append(1), **kw)
    assert r == "pickle" and flushed == [1] and dr == []            # 우체통 id 가 있으면 재시도·커서 경로만 쓴다(이중 전송 없음)
    r = b.handle_topic(_msg("상태 알려줘"), GROUP, lambda t: None, mailbox_log=lambda t: False, pickle_flush=lambda: flushed.append(2), **kw)
    assert r == "pickle" and flushed == [1] and dr == [("pickle_claude", "상태 알려줘", 9)]   # 우체통 실패 시 예전 직접 전송


def test_mention_goes_to_claude_queue(monkeypatch):
    monkeypatch.setenv("TG_ROUTE_LIVE", "1")
    dr, saved, sent = [], [], []
    r = b.handle_topic(_msg("@클로 로그 정리해줘"), GROUP, sent.append, users={ME}, tmap=TMAP, update_id=9,
                       direct=lambda *a: dr.append(a), direct_save=lambda *a, **k: saved.append(a))
    assert r == "claude_direct" and not dr
    assert saved == [("로그 정리해줘", 9, "77")]
    assert sent == []  # 접수 회신 제거(실시간 대화)
