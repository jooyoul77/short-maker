"""#330 Gemini → Groq → OpenRouter 폴백 — 가짜 transport, 네트워크·실키 없음."""
import io
import json
import urllib.error

import pytest

from studio import gemini_text as gt

_REAL_FALLBACK_KEY = gt.fallback_key
GKEY = "gsk_" + "x" * 24
OKEY = "sk-or-v1-" + "y" * 24
AKEY = "AIza" + "z" * 30
GEM_OK = {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
CHAT_OK = {"choices": [{"message": {"content": "yo"}, "finish_reason": "stop"}]}
KEYS: dict = {}


def http(code, body=""):
    return urllib.error.HTTPError("u", code, "e", {}, io.BytesIO(body.encode()))


class Fake:
    def __init__(self, **q):
        self.q = {k: list(v) for k, v in q.items()}
        self.hits = []

    def __call__(self, req):
        host = "gemini" if "generativelanguage" in req.full_url else "groq" if "groq" in req.full_url else "openrouter"
        self.hits.append((host, json.loads(req.data)["model"] if host != "gemini" else None))
        r = self.q[host].pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def n(self, h):
        return sum(1 for x in self.hits if x[0] == h)


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv("SHORTS_NO_LLM_FALLBACK", raising=False)
    monkeypatch.delenv("GROQ_MODELS", raising=False)
    monkeypatch.delenv("OPENROUTER_MODELS", raising=False)
    monkeypatch.delenv("LLM_FALLBACK_JSON", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY_2", "")   # 환경에 2호기 키가 있으면 키 회전으로 2번째 호출이 생겨 페이크 큐가 비는 불안정 방지
    KEYS.clear()
    KEYS.update({"GROQ_API_KEY": GKEY, "OPENROUTER_API_KEY": OKEY})
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: KEYS.get(name))
    monkeypatch.setattr(gt, "remember_model", lambda m: remembered.append(m))
    remembered.clear()


remembered: list = []


def gen(fake, **kw):
    return gt.generate("p", api_key=AKEY, models=("m1",), transport=fake, **kw)


def test_normal_gemini():
    f = Fake(gemini=[GEM_OK])
    r = gen(f)
    assert r["text"] == "hi" and r["provider"] == "gemini" and r["fallbacks"] == [] and r["calls"] == 1
    assert f.n("groq") == 0 and f.n("openrouter") == 0


def test_429_to_groq():
    f = Fake(gemini=[http(429, "PerDay")], groq=[CHAT_OK])
    r = gen(f)
    assert r["provider"] == "groq" and r["text"] == "yo" and r["model"] == "openai/gpt-oss-120b"
    assert r["calls"] == 2 and f.n("openrouter") == 0 and remembered == []


def test_timeout_429_to_openrouter():
    f = Fake(gemini=[urllib.error.URLError("timed out")], groq=[http(429)], openrouter=[CHAT_OK])
    r = gen(f)
    assert r["provider"] == "openrouter" and len(r["fallbacks"]) == 2 and r["calls"] == 3
    assert f.n("groq") == 1


def test_no_keys():
    KEYS.clear()
    f = Fake(gemini=[urllib.error.URLError("boom")])
    r = gen(f)
    assert r["text"] is None and "연결 실패" in r["error"] and r["fallbacks"] == []
    assert f.n("groq") == 0 and f.n("openrouter") == 0


def test_all_fail_no_key_leak():
    f = Fake(gemini=[http(500, "x")], groq=[http(500, "bad " + GKEY)], openrouter=[http(401, "bad " + OKEY)])
    r = gen(f)
    assert r["text"] is None and r["provider"] is None and len(r["fallbacks"]) == 2
    dumped = json.dumps(r)
    assert GKEY not in dumped and OKEY not in dumped and AKEY not in dumped
    assert len(r["error"]) <= 300 and "groq:" in r["error"]


def test_budget():
    f = Fake(gemini=[urllib.error.URLError("boom")])
    r = gen(f, max_calls=1)
    assert r["text"] is None and f.n("groq") == 0 and f.n("openrouter") == 0


def test_model_not_found_tries_next_model():
    f = Fake(gemini=[http(500)], groq=[http(404, "model_not_found"), CHAT_OK])
    r = gen(f)
    assert r["provider"] == "groq" and f.n("groq") == 2
    assert len({m for h, m in f.hits if h == "groq"}) == 2 and len(r["fallbacks"]) == 2


def test_kill_switch(monkeypatch):
    monkeypatch.setenv("SHORTS_NO_LLM_FALLBACK", "1")
    f = Fake(gemini=[http(429, "PerDay")])
    r = gen(f)
    assert r["text"] is None and f.n("groq") == 0 and f.n("openrouter") == 0


def test_fallback_key_reads_root_env(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    (tmp_path / "root.env").write_text(f"GROQ_API_KEY={GKEY}\n", encoding="utf-8")
    paths = (tmp_path / "studio.env", tmp_path / "root.env")
    assert _REAL_FALLBACK_KEY("GROQ_API_KEY", paths=paths) == GKEY
    assert _REAL_FALLBACK_KEY("OPENROUTER_API_KEY", paths=paths) is None


def test_gen_provider_propagates():
    from blog_auto import draft, feedback
    out = draft.make_draft("naver_1030", {"kind": "info", "theme": "", "vol": ""}, {"keyword": "로봇청소기"},
                           feedback.load(), gen=lambda p, config=None: {"text": "not json", "provider": "groq"})
    assert out["gen_provider"] == "groq"
