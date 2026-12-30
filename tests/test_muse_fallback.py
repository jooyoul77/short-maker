"""뮤즈 최후 폴백 계약. 폰·네트워크 0 — 가짜 bridge 사용."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Test" / "ai_warroom"))

from blog_auto import muse_fallback as mf  # noqa: E402
from muse_adb_bridge import BridgeStop  # noqa: E402


class FakeBridge:
    def __init__(self, ask_text="짧은 응답", full_text="전체 원문", stop=None):
        self.ask_text, self.full_text, self.stop = ask_text, full_text, stop
        self.asked = []

    def ask(self, text):
        self.asked.append(text)
        if self.stop:
            raise BridgeStop(self.stop)
        return {"text": self.ask_text}

    def ask_full(self):
        return {"text": self.full_text}


def _fail(prompt, config=None):
    return {"text": None, "error": "all failed", "provider": None, "model": None}


def _ok(prompt, config=None):
    return {"text": "정상", "error": None, "provider": "gemini", "model": "m"}


def test_ask_muse_prefers_full_text():
    r = mf.ask_muse("질문", bridge=FakeBridge())
    assert r["text"] == "전체 원문" and r["provider"] == "muse" and r["error"] is None


def test_ask_muse_falls_back_to_ask_text_when_full_empty():
    r = mf.ask_muse("질문", bridge=FakeBridge(full_text=""))
    assert r["text"] == "짧은 응답"


def test_bridge_stop_becomes_needs_human_without_retry():
    b = FakeBridge(stop="화면 꺼짐/잠금")
    r = mf.ask_muse("질문", bridge=b)
    assert r["text"] is None and r["error"].startswith("needs_human:") and "잠금" in r["error"]
    assert len(b.asked) == 1


def test_wrapper_does_not_call_muse_when_primary_succeeds(monkeypatch):
    monkeypatch.setenv("BLOG_MUSE_FALLBACK", "1")
    b = FakeBridge()
    g = mf.make_muse_fallback(_ok, bridge=b)
    assert g("p")["text"] == "정상" and b.asked == [] and g.muse_calls == 0


def test_wrapper_off_by_default(monkeypatch):
    monkeypatch.delenv("BLOG_MUSE_FALLBACK", raising=False)
    b = FakeBridge()
    g = mf.make_muse_fallback(_fail, bridge=b)
    assert g("p")["text"] is None and b.asked == []


def test_wrapper_uses_muse_when_primary_fails(monkeypatch):
    monkeypatch.setenv("BLOG_MUSE_FALLBACK", "1")
    b = FakeBridge()
    g = mf.make_muse_fallback(_fail, bridge=b)
    r = g("p")
    assert r["text"] == "전체 원문" and r["provider"] == "muse" and g.muse_calls == 1 and g.needs_human == ""


def test_wrapper_call_cap(monkeypatch):
    monkeypatch.setenv("BLOG_MUSE_FALLBACK", "1")
    b = FakeBridge()
    g = mf.make_muse_fallback(_fail, bridge=b, max_calls=2)
    for _ in range(4):
        g("p")
    assert g.muse_calls == 2 and len(b.asked) == 2


def test_wrapper_records_needs_human(monkeypatch):
    monkeypatch.setenv("BLOG_MUSE_FALLBACK", "1")
    g = mf.make_muse_fallback(_fail, bridge=FakeBridge(stop="팝업"))
    r = g("p")
    assert r["text"] is None and "팝업" in g.needs_human


def test_real_phone_path_uses_serial_env_and_phone_lock(monkeypatch):
    seen = {}
    monkeypatch.setenv("MUSE_ADB_SERIAL", "1.2.3.4:5555")
    monkeypatch.setattr(mf, "live_runner", lambda serial="": seen.setdefault("serial", serial) or "runner")
    monkeypatch.setattr(mf, "MuseBridge", lambda runner: FakeBridge())

    class L:
        def hold(self, needs, task_id="t", timeout=30.0):
            seen["needs"] = needs
            from contextlib import nullcontext
            return nullcontext()
    monkeypatch.setattr(mf, "ResourceLocks", L)
    r = mf.ask_muse("질문")
    assert r["text"] == "전체 원문" and seen["serial"] == "1.2.3.4:5555" and seen["needs"] == ["phone"]


def test_phone_lock_timeout_becomes_needs_human(monkeypatch):
    class L:
        def hold(self, *a, **k):
            raise mf.LockTimeout("busy")
    monkeypatch.setattr(mf, "ResourceLocks", L)
    r = mf.ask_muse("질문")
    assert r["text"] is None and r["error"].startswith("needs_human:") and "phone" in r["error"]
