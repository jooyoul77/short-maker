"""워커 클로 자동 기상 판정 계약(docs/specs/worker_wake.md §3). 구현 tools/worker_wake.py 는 free_chain 이 만든다."""
import pytest

ww = pytest.importorskip("tools.worker_wake")

NOW = 10_000.0


def _w(text, *, last_wake=None, last_worker_msg=None, gpu_busy=False):
    return ww.should_wake(text, now=NOW, last_wake_ts=last_wake, last_worker_msg_ts=last_worker_msg, gpu_busy=gpu_busy)


def test_named_worker_wakes():
    for t in ("클로 상태 알려줘", "워커 진행 어때?", "이거 클로가 해줘"):
        r = _w(t)
        assert r.ok and r.reason == "ok", t


def test_reply_window_wakes_without_name():
    assert _w("그걸로 진행해", last_worker_msg=NOW - 120).ok
    r = _w("그걸로 진행해", last_worker_msg=NOW - 301)
    assert not r.ok and r.reason == "no_trigger"                     # 창 밖


def test_plain_text_goes_to_pickle_only():
    r = _w("오늘 날씨 어때")
    assert not r.ok and r.reason == "no_trigger"


def test_empty_command_and_already_routed():
    assert _w("   ").reason == "empty"
    assert _w("/status 클로").reason == "command"
    assert _w("@클로 진행해").reason == "already_routed"             # 기존 경로가 이미 큐에 넣는다


def test_pickle_addressed_not_woken():
    assert _w("@피클 클로에게 전달해").reason == "to_pickle"
    assert _w("ㅍ 클로 상태").reason == "to_pickle"


def test_sensitive_actions_never_auto_wake():
    for t in ("클로 지금 유튜브에 발행해", "클로 결제해줘", "워커 로그인해", "클로 파일 삭제해", "클로 푸시해", "클로 업로드해"):
        r = _w(t, last_worker_msg=NOW - 10)
        assert not r.ok and r.reason == "needs_tap", t


def test_approval_word_is_not_blocked():
    assert _w("클로에게 승인합니다").ok                                # '승인' 자체는 차단어가 아니다


def test_cooldown_20s():
    assert _w("클로 해줘", last_wake=NOW - 19).reason == "cooldown"
    assert _w("클로 해줘", last_wake=NOW - 21).ok


def test_gpu_lock_flag_and_prefix():
    r = _w("클로 음성 다시 만들어", gpu_busy=True)
    assert r.ok and r.gpu_lock is True
    assert ww.wake_body("클로 음성 다시 만들어", gpu_lock=True).startswith("[GPU 사용 중")
    assert "[우체통 owner]" in ww.wake_body("클로 해줘", gpu_lock=False)
    assert "클로 해줘" in ww.wake_body("클로 해줘", gpu_lock=False)
    assert "[GPU" not in ww.wake_body("클로 해줘", gpu_lock=False)


def test_off_switch(monkeypatch):
    monkeypatch.setenv("WORKER_WAKE", "0")
    r = _w("클로 해줘")
    assert not r.ok and r.reason == "off"


def test_last_worker_msg_ts_reads_only_worker_reports(tmp_path):
    import json
    p = tmp_path / "m.jsonl"
    rows = [
        {"id": 1, "from": "worker_claude", "type": "status", "t": 100.0},
        {"id": 2, "from": "pickle", "type": "answer", "t": 200.0},
        {"id": 3, "from": "worker_claude", "type": "note", "t": 300.0},
        {"id": 4, "from": "worker_claude", "type": "answer", "t": 150.0},
    ]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert ww.last_worker_msg_ts(p) == 150.0                       # note·다른 보낸이는 제외, 마지막 해당 글
    assert ww.last_worker_msg_ts(tmp_path / "none.jsonl") is None
