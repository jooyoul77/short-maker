"""#332 NVIDIA NIM 4단 + 로컬 Ollama 5단 — 가짜 transport, 네트워크·실키 없음."""
import io
import json
import urllib.error

import pytest

from studio import gemini_text as gt

NKEY = "nvapi-" + "n" * 24
CHAT_OK = {"choices": [{"message": {"content": "yo"}, "finish_reason": "stop"}]}
KEYS: dict = {}


def http(code, body=""):
    return urllib.error.HTTPError("u", code, "e", {}, io.BytesIO(body.encode()))


class Fake:
    def __init__(self, **q):
        self.q = {k: list(v) for k, v in q.items()}
        self.reqs = []

    def __call__(self, req):
        u = req.full_url
        host = ("ollama" if "11434" in u else "nvidia" if "nvidia" in u else "gemini" if "generativelanguage" in u
                else "groq" if "groq" in u else "openrouter")
        self.reqs.append((host, req))
        r = self.q[host].pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def hosts(self):
        return [h for h, _ in self.reqs]


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    for e in ("SHORTS_NO_LLM_FALLBACK", "NVIDIA_MODELS", "OLLAMA_TEXT_MODELS", "LLM_FALLBACK_JSON"):
        monkeypatch.delenv(e, raising=False)
    KEYS.clear()
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: KEYS.get(name))
    monkeypatch.setattr(gt, "remember_model", lambda m: None)


def gen(fake, **kw):
    return gt.generate("p", api_key="AIza" + "z" * 30, models=("m1",), transport=fake, **kw)


def test_order_and_constants():
    assert [f[0] for f in gt.FALLBACKS] == ["groq", "openrouter", "nvidia", "exaone", "ollama"]
    assert gt.NVIDIA_MODELS == ("qwen/qwen4-35b-a3b", "nvidia/nemotron-3.5-lightning-30b-a3b")
    assert not any("llama-3.3" in m for m in gt.NVIDIA_MODELS)


def test_nvidia_success_after_gemini_fail():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[CHAT_OK])
    r = gen(f)
    assert (r["text"], r["provider"], r["model"]) == ("yo", "nvidia", gt.NVIDIA_MODELS[0])
    assert f.reqs[-1][1].headers["Authorization"] == f"Bearer {NKEY}"
    assert json.loads(f.reqs[-1][1].data)["max_tokens"] >= 2048


def test_nvidia_key_missing_skipped_goes_to_ollama():
    KEYS["GROQ_API_KEY"] = "gsk_" + "x" * 24
    f = Fake(gemini=[http(500)], groq=[http(500)], ollama=[CHAT_OK])
    r = gen(f)
    assert r["provider"] == "ollama" and "nvidia" not in f.hosts()
    assert "Authorization" not in f.reqs[-1][1].headers


def test_nvidia_410_next_model_then_429_to_ollama():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[http(410), http(429)], ollama=[CHAT_OK])
    r = gen(f)
    assert f.hosts() == ["gemini", "nvidia", "nvidia", "ollama"]
    assert r["provider"] == "ollama"
    assert [x["provider"] for x in r["fallbacks"]] == ["nvidia", "nvidia", "ollama"]


def test_nvidia_401_skips_to_ollama():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[http(401, "bad " + NKEY)], ollama=[CHAT_OK])
    r = gen(f)
    assert f.hosts().count("nvidia") == 1 and r["provider"] == "ollama"
    assert NKEY not in json.dumps(r["fallbacks"])


def test_ollama_down_is_skipped_quietly():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[http(429), http(429)], ollama=[urllib.error.URLError("refused")])
    r = gen(f)
    assert r["text"] is None and f.hosts().count("ollama") == 1
    assert all(x["provider"] != "ollama" for x in r["fallbacks"])
    assert "nvidia" in r["error"] and "ollama" not in r["error"]


def test_ollama_model_not_found_tries_second():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[http(429)], ollama=[http(404), CHAT_OK])
    r = gen(f)
    assert r["model"] == gt.OLLAMA_MODELS[1]


def test_ollama_text_models_env(monkeypatch):
    monkeypatch.setenv("OLLAMA_TEXT_MODELS", "foo:1b")
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[http(429)], ollama=[CHAT_OK])
    assert gen(f)["model"] == "foo:1b"


def test_reasoning_content_fallback():
    KEYS["NVIDIA_API_KEY"] = NKEY
    resp = {"choices": [{"message": {"content": "", "reasoning_content": "생각끝"}, "finish_reason": "stop"}]}
    r = gen(Fake(gemini=[http(500)], nvidia=[resp]))
    assert r["text"] == "생각끝" and "reasoning_content" in r["error"]


def test_empty_both():
    text, err = gt._openai_chat(gt.OLLAMA_API, None, "p", "m", None,
                                lambda req: {"choices": [{"message": {"content": ""}}]})
    assert text is None and err == "응답이 비어 있음"


def test_json_mode_per_provider(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_JSON", "1")
    seen = []
    gt._openai_chat(gt.OLLAMA_API, None, "p", "m", None, lambda r: seen.append(json.loads(r.data)) or CHAT_OK)
    gt._openai_chat(gt.NVIDIA_API, NKEY, "p", "m", None, lambda r: seen.append(json.loads(r.data)) or CHAT_OK)
    assert seen[0].get("format") == "json" and "response_format" not in seen[0]
    assert seen[1].get("response_format") == {"type": "json_object"} and "format" not in seen[1]


def test_nim_400_response_format_retries_once(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_JSON", "1")
    seen = []

    def tr(req):
        seen.append(json.loads(req.data))
        if len(seen) == 1:
            raise http(400, "response_format unsupported")
        return CHAT_OK
    text, err = gt._openai_chat(gt.NVIDIA_API, NKEY, "p", "m", None, tr)
    assert text == "yo" and len(seen) == 2 and "response_format" not in seen[1]


def test_max_calls_still_respected():
    KEYS["NVIDIA_API_KEY"] = NKEY
    f = Fake(gemini=[http(500)], nvidia=[http(429)])
    r = gen(f, max_calls=2)
    assert len(f.reqs) == 2 and "ollama" not in f.hosts()


def test_no_fallback_env(monkeypatch):
    monkeypatch.setenv("SHORTS_NO_LLM_FALLBACK", "1")
    f = Fake(gemini=[http(500)])
    assert gen(f)["text"] is None and f.hosts() == ["gemini"]


def test_nvapi_scrubbed_and_timeouts():
    assert NKEY not in gt.scrub(f"k {NKEY}")
    assert gt.secret_hit(NKEY) == "nvidia_key"
    for url, t in ((gt.OLLAMA_API, 180), (gt.NVIDIA_API, 45)):
        seen = {}
        orig = gt.urllib.request.urlopen
        gt.urllib.request.urlopen = lambda req, timeout=None: seen.setdefault("t", timeout) and (_ for _ in ()).throw(OSError())
        try:
            with pytest.raises(OSError):
                gt.default_transport(gt.urllib.request.Request(url))
        finally:
            gt.urllib.request.urlopen = orig
        assert seen["t"] == t
