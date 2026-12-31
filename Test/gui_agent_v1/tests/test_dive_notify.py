"""계약 테스트: docs/specs/dive_notify.md. 구현자는 이 파일을 수정하지 않는다."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import dive_notify as dn  # noqa: E402


def test_mask():
    t = dn.mask("메일 a.b@gmail.com 번호 01012345678901 그리고 123")
    assert "@" not in t and "01012345678901" not in t and "123" in t and "***" in t


def test_report_success():
    r = {"ok": True, "trace": [{"i": 1, "op": "bg_expect", "ok": True, "tries": 1}, {"i": 2, "op": "term_run", "ok": True, "tries": 2}]}
    s = dn.format_report("점검", r)
    lines = s.splitlines()
    assert lines[0] == "✅ 다이브 점검: 완료 (2단계)" and len(lines) == 3
    assert "1. bg_expect" in lines[1] and "2. term_run" in lines[2] and "(2)" in lines[2]


def test_report_failure_has_error():
    r = {"ok": False, "failed_at": 2, "trace": [{"i": 1, "op": "a", "ok": True, "tries": 1},
                                                {"i": 2, "op": "bg_click", "ok": False, "tries": 2, "error": "element not found"}]}
    s = dn.format_report("x", r)
    assert s.splitlines()[0] == "❌ 다이브 x: 2단계 실패" and "element not found" in s


def test_report_safety_and_problems():
    s = dn.format_report("x", {"ok": False, "stopped": "safety", "reason": "캡차 화면", "trace": []})
    assert s.splitlines()[0] == "⛔ 다이브 x: 안전 정지 - 캡차 화면"
    p = dn.format_report("x", {"ok": False, "problems": ["Step 1: 차단: 재귀 삭제"], "trace": []})
    assert p.splitlines()[0].startswith("⚠️ 다이브 x: 실행 전 차단") and "재귀 삭제" in p


def test_report_truncates_and_masks():
    trace = [{"i": i, "op": "bg_read", "ok": True, "tries": 1} for i in range(1, 21)]
    s = dn.format_report("긴것", {"ok": True, "trace": trace}, max_lines=8)
    assert len(s.splitlines()) == 9 and s.splitlines()[-1].startswith("… 외 ")
    e = dn.format_report("x", {"ok": False, "failed_at": 1, "trace": [{"i": 1, "op": "a", "ok": False, "tries": 1, "error": "me@x.com " + "가" * 300}]})
    assert "me@x.com" not in e and all(len(line) <= 120 for line in e.splitlines())


def test_notify_paths():
    sent = []
    assert dn.notify("hi", sender=lambda t: sent.append(t) or True) is True and sent == ["hi"]

    def boom(_t):
        raise RuntimeError("tg down")
    assert dn.notify("hi", sender=boom) is False
    assert dn.notify("hi", sender=lambda t: False) is False


def test_default_sender_picks_room_and_sends():
    calls = []

    def st(text, thread_id=None):
        calls.append((text, thread_id))
        return True
    assert dn.default_sender("hi", send_text=st, read_env=lambda: {"TG_TOPIC_PICKLE_CLAUDE": "1174", "TG_TOPIC_PREVIEW": "9"}) is True
    assert dn.default_sender("hi", send_text=st, read_env=lambda: {"TG_TOPIC_PICKLE_CLAUDE": "", "TG_TOPIC_PREVIEW": "9"}) is True
    assert dn.default_sender("hi", send_text=st, read_env=lambda: {}) is True
    assert calls == [("hi", 1174), ("hi", 9), ("hi", None)]


def test_default_sender_failure_paths():
    assert dn.default_sender("x", send_text=lambda t, thread_id=None: False, read_env=lambda: {}) is False

    def boom(t, thread_id=None):
        raise RuntimeError("x")
    assert dn.default_sender("x", send_text=boom, read_env=lambda: {}) is False
