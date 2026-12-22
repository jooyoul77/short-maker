"""typed_router: task_type 라우팅·429 키 회전·서킷브레이커·요약 로그 (네트워크 불필요)."""
import pytest

from ai_gateway import typed_router as tr
from studio import gemini_text as gm


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def env(monkeypatch):
    clk = Clock()
    monkeypatch.setattr(gm, "api_key", lambda: "K1")
    monkeypatch.setenv("GEMINI_API_KEY_2", "K2")
    monkeypatch.setattr(gm, "fallback_key", lambda n: "x")
    monkeypatch.setattr(gm, "log_attempt", lambda *a, **k: None)
    return clk, tr.State(None, clk)


def test_routes_cover_spec():
    for t in ("log_summary", "classify", "html_fill", "tone_scrub"):
        assert tr.ROUTES[t] == ("local",)
    for t in ("fast_extract", "json_schema", "table_draft", "meta_gen"):
        assert tr.ROUTES[t] == ("gemini",)
    for t in ("parallel_assist", "draft_alt"):
        assert tr.ROUTES[t] == ("parallel",)
    for t in ("escalate_design", "pinpoint_debug"):
        assert tr.ROUTES[t] == ()


def test_escalation_flag_only(env):
    r = tr.route_text("pinpoint_debug", "x", st=env[1])
    assert r["needs_escalation"] is True and r["text"] is None and r["attempts"] == []


def test_unknown_type(env):
    assert tr.route_text("nope", "x", st=env[1])["text"] is None


def test_local_only_no_cloud(env, monkeypatch):
    monkeypatch.setattr(gm, "pick_ollama_model", lambda *a, **k: "qwen3:14b")
    monkeypatch.setattr(gm, "ollama_chat", lambda p, m, **k: {"text": "요약", "model": m})
    monkeypatch.setattr(gm, "_generate_gemini", lambda *a, **k: pytest.fail("클라우드 호출 금지"))
    r = tr.route_text("log_summary", "x", st=env[1])
    assert r["text"] == "요약" and r["provider"] == "ollama"


def _gem(calls, seq):
    def f(prompt, key, models, config, transport, max_calls=None):
        calls.append(key)
        return seq[len(calls) - 1]
    return f


def test_gemini_429_rotates_to_key2_then_cooldown(env, monkeypatch):
    clk, st = env
    calls = []
    e429 = {"text": None, "error": "HTTP 429: quota"}
    monkeypatch.setattr(gm, "_generate_gemini",
                        _gem(calls, [e429, {"text": "ok", "error": None}, {"text": "ok2", "error": None}]))
    r = tr.route_text("meta_gen", "x", st=st)
    assert r["text"] == "ok" and r["key"] == "KEY_2" and calls == ["K1", "K2"]
    r = tr.route_text("meta_gen", "x", st=st)      # KEY_1 은 60초 쿨다운 → 곧장 KEY_2
    assert calls[2] == "K2" and r["text"] == "ok2"
    clk.t += 61
    assert st.key_ready("KEY_1")


def test_gemini_both_429_no_other_fallback(env, monkeypatch):
    calls = []
    e = {"text": None, "error": "HTTP 429"}
    monkeypatch.setattr(gm, "_generate_gemini", _gem(calls, [e, e]))
    monkeypatch.setattr(gm, "_openai_chat", lambda *a: pytest.fail("임의 폴백 금지"))
    r = tr.route_text("fast_extract", "x", st=env[1])
    assert r["text"] is None and "실패" in r["error"]


def test_parallel_breaker_after_two_max_tokens(env, monkeypatch):
    clk, st = env
    monkeypatch.setattr(gm, "FALLBACKS", (("groq", "GROQ_API_KEY", "u", ("m1",)),))
    n = []

    def chat(url, key, prompt, model, cfg, transport):
        n.append(model)
        return "잘린글", gm.TRUNCATED

    monkeypatch.setattr(gm, "_openai_chat", chat)
    tr.route_text("draft_alt", "x", st=st)
    tr.route_text("draft_alt", "x", st=st)
    assert len(n) == 2 and st.blocked("groq:m1")
    r = tr.route_text("draft_alt", "x", st=st)
    assert len(n) == 2 and "스킵" in str(r["attempts"])        # 호출 없이 스킵
    clk.t += 31 * 60
    assert not st.blocked("groq:m1")


def test_parallel_falls_to_next_provider(env, monkeypatch):
    monkeypatch.setattr(gm, "FALLBACKS", (("groq", "G", "u1", ("a",)), ("openrouter", "O", "u2", ("b",))))
    monkeypatch.setattr(gm, "_openai_chat", lambda u, k, p, m, c, t: (None, "HTTP 500") if m == "a" else ("good", None))
    r = tr.route_text("parallel_assist", "x", st=env[1])
    assert r["provider"] == "openrouter" and r["text"] == "good"


def test_breaker_persist_and_summary(tmp_path):
    clk = Clock()
    p = tmp_path / "b.json"
    st = tr.State(p, clk)
    for _ in range(3):
        st.record("nvidia:x", False, 1.0, "HTTP 503")
    assert tr.State(p, clk).blocked("nvidia:x")
    st.record("g:m", True, 1.2)
    line = st.summary()
    assert line.startswith("LLM_ROUTE ") and "g:m=1.2s/0%(1)" in line and "nvidia:x=1.0s/100%(3)" in line


def test_switch_off_by_default(monkeypatch):
    monkeypatch.delenv("USE_TYPED_ROUTER", raising=False)
    assert not tr.enabled()
    monkeypatch.setenv("USE_TYPED_ROUTER", "1")
    assert tr.enabled()


def _local(monkeypatch, outs, prompts):
    monkeypatch.setattr(gm, "pick_ollama_model", lambda *a, **k: "qwen3:14b")

    def chat(p, m, **k):
        prompts.append(p)
        return {"text": outs[min(len(prompts) - 1, len(outs) - 1)], "model": m}
    monkeypatch.setattr(gm, "ollama_chat", chat)


def test_validated_retry_fixes_short_blog(env, monkeypatch):
    prompts = []
    _local(monkeypatch, ["가" * 781, "가" * 1200], prompts)
    r = tr.route_text_validated("log_summary", "블로그 써", [tr.min_chars(1000)], st=env[1])
    assert r["validated"] and r["retries"] == 1 and len(prompts) == 2
    assert "781자" in prompts[1] and "1000자" in prompts[1]


def test_validated_gives_up_after_two_retries(env, monkeypatch):
    prompts = []
    _local(monkeypatch, ["가" * 781], prompts)
    r = tr.route_text_validated("log_summary", "x", [tr.min_chars(1000), tr.require_sections("## 결론")], st=env[1])
    assert not r["validated"] and r["retries"] == 2 and len(prompts) == 3
    assert any("결론" in v for v in r["violations"])


def test_validated_pass_first_and_bom():
    assert tr.no_bom("﻿abc") and tr.no_bom("abc") is None
