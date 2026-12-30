"""#338 OpenRouter muse-ember 1순위 + max_tokens 하한 + reasoning 소진 1회 재시도 — 네트워크 0."""
import json

import pytest

from studio import gemini_text as gt
from tests.test_gemini_fallback_332 import CHAT_OK, NKEY, Fake, http

OKEY = "sk-or-" + "o" * 24
EMPTY = {"choices": [{"message": {"content": None, "reasoning": ""}, "finish_reason": "length"}],
         "usage": {"completion_tokens_details": {"reasoning_tokens": 58}}}
KEYS: dict = {}


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    for e in ("SHORTS_NO_LLM_FALLBACK", "OPENROUTER_MODELS", "NVIDIA_MODELS", "OLLAMA_TEXT_MODELS", "LLM_FALLBACK_JSON"):
        monkeypatch.delenv(e, raising=False)
    KEYS.clear()
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: KEYS.get(name))
    monkeypatch.setattr(gt, "remember_model", lambda m: None)


def gen(fake, **kw):
    return gt.generate("p", api_key="AIza" + "z" * 30, models=("m1",), transport=fake, **kw)


def body(fake, host, i=-1):
    return json.loads([r for h, r in fake.reqs if h == host][i].data)


def test_order_and_included():
    assert gt.OPENROUTER_MODELS[0] == "google/gemma-4-26b-a4b-it:free"   # #407: muse-ember 는 404(무료 종료)
    assert "google/gemma-4-26b-a4b-it:free" in gt.fallback_models(gt.OPENROUTER_MODELS)
    assert "meta/muse-ember-1.1:free" not in gt.OPENROUTER_MODELS
    assert gt.MIN_TOKENS == {"openrouter": 1024, "nvidia": 2048, "exaone": 8000, "groq": 2048}   # groq: gpt-oss 추론형 대응으로 추가


def test_openrouter_floor_1024():
    KEYS["OPENROUTER_API_KEY"] = OKEY
    f = Fake(gemini=[http(500)], openrouter=[CHAT_OK])
    r = gen(f, config={"maxOutputTokens": 100})
    assert r["provider"] == "openrouter" and r["model"] == "google/gemma-4-26b-a4b-it:free"
    assert body(f, "openrouter")["max_tokens"] >= 1024


def test_nvidia_floor_2048():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[CHAT_OK])
    gen(f, config={"maxOutputTokens": 100})
    assert body(f, "nvidia")["max_tokens"] >= 2048


def test_gemini_no_max_tokens_key():
    f = Fake(gemini=[{"candidates": [{"content": {"parts": [{"text": "hi"}]}, "finishReason": "STOP"}]}])
    r = gen(f, config={"maxOutputTokens": 100})
    assert r["provider"] == "gemini"
    b = body(f, "gemini")
    assert "max_tokens" not in b and "generationConfig" in b


def test_retry_once_then_ok():
    KEYS["OPENROUTER_API_KEY"] = OKEY
    f = Fake(gemini=[http(500)], openrouter=[EMPTY, CHAT_OK])
    r = gen(f, config={"maxOutputTokens": 100})
    assert r["text"] == "yo" and r["provider"] == "openrouter"
    assert f.hosts().count("openrouter") == 2
    assert body(f, "openrouter", 1)["max_tokens"] == 2 * body(f, "openrouter", 0)["max_tokens"] == 2048


def test_retry_fails_goes_next_provider():
    KEYS["OPENROUTER_API_KEY"] = OKEY
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], openrouter=[EMPTY, EMPTY], nvidia=[CHAT_OK])
    r = gen(f)
    assert r["provider"] == "nvidia" and f.hosts().count("openrouter") == 2
    assert r["fallbacks"][0]["provider"] == "openrouter" and r["fallbacks"][0]["error"]


def test_retry_fails_text_none_no_exception():
    KEYS["OPENROUTER_API_KEY"] = OKEY
    f = Fake(gemini=[http(500)], openrouter=[EMPTY, EMPTY])
    r = gen(f)
    assert r["text"] is None and r["fallbacks"][0]["provider"] == "openrouter"


def test_retry_cap_8192():
    KEYS["OPENROUTER_API_KEY"] = OKEY
    f = Fake(gemini=[http(500)], openrouter=[EMPTY, CHAT_OK])
    gen(f, config={"maxOutputTokens": 6000})
    assert body(f, "openrouter", 1)["max_tokens"] == 8192
