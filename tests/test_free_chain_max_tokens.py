from Test.parallel_orch import free_chain as fc


def test_default_and_env(monkeypatch):
    monkeypatch.delenv("FREE_CHAIN_MAX_TOKENS", raising=False)
    assert fc.default_max_tokens() == 4096
    monkeypatch.setenv("FREE_CHAIN_MAX_TOKENS", "1000")
    assert fc.default_max_tokens() == 1000
    monkeypatch.setenv("FREE_CHAIN_MAX_TOKENS", "x")
    assert fc.default_max_tokens() == 4096


def test_gemini_body_uses_max_tokens(monkeypatch):
    seen = {}

    def fake_post(url, body, headers, timeout):
        seen.update(body)
        return {"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}

    monkeypatch.setattr(fc, "_post", fake_post)
    c = fc.make_callers({"GEMINI_API_KEY": "k"})
    c["gemini"]("hi")
    assert seen["generationConfig"]["maxOutputTokens"] == 4096
    c = fc.make_callers({"GEMINI_API_KEY": "k"}, max_tokens=512)
    c["gemini"]("hi")
    assert seen["generationConfig"]["maxOutputTokens"] == 512
