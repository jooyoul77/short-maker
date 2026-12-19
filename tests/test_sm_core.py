import pytest

from sm.core import handoff, qa
from sm.core.state import PassState, StateError
from sm.core.tts_cache import TtsCache, tts_key
from sm.plugins import rtk
from sm.publishers import guard


def test_state_order_and_reset(tmp_path):
    p = tmp_path / "state.json"
    s = PassState(p, "sha1")
    with pytest.raises(StateError):
        s.mark("qa", True)
    s.mark("test", True); s.mark("qa", True); s.mark("render", True)
    assert PassState(p, "sha1").all_pass()
    assert not PassState(p, "sha2").all_pass()  # sha 변경 → 초기화
    s.mark("qa", False)
    assert s.status("render") == "PENDING" and s.next_stage() == "qa"


def test_tts_cache(tmp_path):
    c = TtsCache(tmp_path / "c")
    calls = []
    mk = lambda p: (calls.append(1), p.write_bytes(b"RIFFx"))
    a, hit1 = c.get_or_make("안녕  하세요", mk, "v")
    b, hit2 = c.get_or_make("안녕 하세요", mk, "v")  # 공백 정규화 → 같은 키
    assert (hit1, hit2, len(calls)) == (False, True, 1) and a == b
    assert tts_key("a", "v1") != tts_key("a", "v2")


def test_handoff_route(tmp_path):
    hp = tmp_path / "handoff_context.json"
    seen = []

    def bad(h):
        seen.append(h and h["history"]); return False, {"reason": "pytest", "failed_tests": ["t1"], "trace": "x" * 5000}

    m, h = handoff.run_route("t", {"gemini": bad, "groq": lambda h: (True, {})}, hp)
    assert m == "groq" and handoff.load(hp)["history"] == ["gemini"]
    assert len(handoff.load(hp)["trace_summary"]) <= handoff.MAX_TRACE
    assert handoff.next_model(["gemini", "groq"]) == "openrouter"


def test_qa_checks_clean():
    assert qa.check_spec() == [] and qa.check_syntax() == []


def test_rtk_wrap_and_publish_guard(monkeypatch):
    monkeypatch.setattr(rtk, "available", lambda: False)
    assert rtk.wrap(["git", "status"]) == ["git", "status"]
    monkeypatch.setattr(rtk, "available", lambda: True)
    assert rtk.wrap(["a"], bypass=True) == ["rtk", "bypass", "a"]
    monkeypatch.delenv("SM_ENV", raising=False)
    with pytest.raises(PermissionError):
        guard.publish()


def test_product_adapters(tmp_path):
    from pathlib import Path
    from sm.collectors import product_short as col
    from sm.engines import product as eng
    from sm.publishers import adapters
    o = col.load_product_order(Path("sm/samples/product_order.json"))
    assert col.script_gate(o)["passes"]
    plan = eng.tts_plan(["가격은 23800원"])
    assert "이만" in plan[0]["tts_text"] and plan[0]["key"]
    with pytest.raises(PermissionError):
        adapters.publish("youtube", tmp_path / "a.mp4")
    with pytest.raises(PermissionError):
        adapters.publish("youtube", tmp_path / "a.mp4", confirmed=True)  # SM_ENV != prod
