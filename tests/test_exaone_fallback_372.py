"""#372 K-EXAONE 폴백 + 클라우드 우선 — 가짜 transport, 네트워크·실키 없음."""
import io
import json
import urllib.error

import pytest

from studio import fallback_coder as fc
from studio import gemini_text as gt

EXKEY = "sk-" + "x" * 40
GKEY = "gsk_" + "x" * 24
AKEY = "AIza" + "z" * 30
GEM_OK = {"candidates": [{"content": {"parts": [{"text": "gem"}]}}]}
KEYS: dict = {}


def ok(text="ex", **extra):
    return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], **extra}


def http(code, body=""):
    return urllib.error.HTTPError("u", code, "e", {}, io.BytesIO(body.encode()))


class Fake:
    def __init__(self, **q):
        self.q = {k: list(v) for k, v in q.items()}
        self.reqs = []

    @staticmethod
    def key(u):
        if "generativelanguage" in u:
            return "gemini"
        if "groq" in u:
            return "groq"
        if "exaone" in u:
            return "exaone"
        if "11434" in u:
            return "tags" if "/api/tags" in u else "ollama" if "/v1/chat" in u else "chat"
        return "openrouter" if "openrouter" in u else "nvidia"

    def __call__(self, req):
        k = self.key(req.full_url)
        self.reqs.append((k, req))
        r = self.q[k].pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def n(self, k):
        return sum(1 for kk, _ in self.reqs if kk == k)

    def bodies(self, k):
        return [json.loads(r.data.decode()) for kk, r in self.reqs if kk == k]

    def headers(self, k):
        return [dict(r.header_items()) for kk, r in self.reqs if kk == k]


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    for e in ("SHORTS_NO_LLM_FALLBACK", "SHORTS_LOCAL_FIRST", "SHORTS_CLOUD_FIRST", "EXAONE_MODELS",
              "EXAONE_REASONING_EFFORT", "LLM_FALLBACK_JSON", "FALLBACK_CODER_LOCAL_ONLY", "GROQ_MODELS",
              "OLLAMA_TEXT_MODELS", "OLLAMA_THINK"):
        monkeypatch.delenv(e, raising=False)
    KEYS.clear()
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: KEYS.get(name))
    monkeypatch.setattr(gt, "remember_model", lambda m: None)
    monkeypatch.setattr(gt, "STATE", tmp_path / "gt_state.json")


def gen(fake, **kw):
    return gt.generate("p", api_key=AKEY, models=("m1",), transport=fake, **kw)


def test_order_and_constants():
    assert [f[0] for f in gt.FALLBACKS] == ["groq", "openrouter", "nvidia", "exaone", "ollama"]
    assert gt.EXAONE_MODELS == ("k-exaone",)
    assert gt.EXAONE_API == "https://api.exaone.ai/v1/chat/completions"
    assert gt.MIN_TOKENS["exaone"] == 8000          # #407: 4096 은 430자에서 잘렸다 → 기본 예산 8000


def test_no_key_skips_exaone_silently():
    r = gen(f := Fake(gemini=[http(500)]))
    assert f.n("exaone") == 0 and r["fallbacks"] == [] and r["text"] is None


def test_exaone_success_after_gemini_fail():
    KEYS["EXAONE_API_KEY"] = EXKEY
    f = Fake(gemini=[http(500)], exaone=[ok()])
    r = gen(f)
    assert r["provider"] == "exaone" and r["model"] == "k-exaone" and r["text"] == "ex"
    assert f.headers("exaone")[0]["Authorization"] == f"Bearer {EXKEY}"
    b = f.bodies("exaone")[0]
    assert b["max_tokens"] >= 4096 and b["reasoning_effort"] == "low"


def test_exaone_reasoning_effort_env(monkeypatch):
    KEYS["EXAONE_API_KEY"] = EXKEY
    monkeypatch.setenv("EXAONE_REASONING_EFFORT", "high")
    f = Fake(gemini=[http(500)], exaone=[ok()])
    gen(f)
    assert f.bodies("exaone")[0]["reasoning_effort"] == "high"


def test_reasoning_effort_not_sent_to_other_providers():
    KEYS["GROQ_API_KEY"] = GKEY
    f = Fake(gemini=[http(500)], groq=[ok("g")])
    r = gen(f)
    assert r["provider"] == "groq" and "reasoning_effort" not in f.bodies("groq")[0]


def test_json_mode_400_retries_without_response_format(monkeypatch):
    KEYS["EXAONE_API_KEY"] = EXKEY
    monkeypatch.setenv("LLM_FALLBACK_JSON", "1")
    f = Fake(gemini=[http(500)], exaone=[http(400, "response_format unsupported"), ok("{}")])
    r = gen(f)
    bs = f.bodies("exaone")
    assert r["provider"] == "exaone" and len(bs) == 2
    assert "response_format" in bs[0] and "response_format" not in bs[1]


def test_content_empty_uses_reasoning_content():
    KEYS["EXAONE_API_KEY"] = EXKEY
    resp = {"choices": [{"message": {"content": None, "reasoning_content": "생각"}, "finish_reason": "stop"}]}
    r = gen(Fake(gemini=[http(500)], exaone=[resp]))
    assert r["text"] == "생각"


def _cut(rc="생각"):
    return {"choices": [{"message": {"content": "", "reasoning_content": rc}, "finish_reason": "length"}],
            "usage": {"reasoning_tokens": 120, "completion_tokens_details": None}}


def test_length_with_reasoning_tokens_retries_once():
    KEYS["EXAONE_API_KEY"] = EXKEY
    f = Fake(gemini=[http(500)], exaone=[_cut(), ok("done")])
    r = gen(f)
    bs = f.bodies("exaone")
    # #407: 8000 → 잘림 재시도 상한 12000(16000 은 120초 타임아웃이었다)
    assert len(bs) == 2 and bs[0]["max_tokens"] == 8000 and bs[1]["max_tokens"] == 12000 and r["text"] == "done"


def test_truncated_twice_is_failure():
    """잘린 응답은 성공이 아니다(2026-12-21 지시) → 본문 없이 잘림 사유만."""
    KEYS["EXAONE_API_KEY"] = EXKEY
    r = gen(Fake(gemini=[http(500)], exaone=[_cut("추론본"), _cut("추론본")]))
    assert r["text"] is None and "잘림" in (r["error"] or "")


def test_exaone_error_does_not_leak_key():
    KEYS["EXAONE_API_KEY"] = EXKEY
    f = Fake(gemini=[http(500)], exaone=[http(401, "bad key " + EXKEY + " " + "z" * 200)],
             tags=[{"models": [{"name": "qwen3:14b"}]}], ollama=[ok("local")])
    r = gen(f)
    assert EXKEY not in json.dumps(r, ensure_ascii=False)
    ex = [x for x in r["fallbacks"] if x["provider"] == "exaone"][0]
    assert len(ex["error"]) <= 300 and r["provider"] == "ollama"


def test_cloud_first_skips_local(monkeypatch):
    monkeypatch.setenv("SHORTS_CLOUD_FIRST", "1")
    f = Fake(gemini=[GEM_OK])
    r = gen(f, task_type="code")
    assert f.reqs[0][0] == "gemini" and r["local_first_attempted"] is False and f.n("ollama") == 0
    assert f.n("chat") == 0 and f.n("tags") == 0


def test_default_local_first_unchanged():
    f = Fake(tags=[{"models": [{"name": "qwen3:14b"}]}],
             chat=[{"message": {"content": "print(1)"}, "eval_count": 1, "eval_duration": 10 ** 9}])
    r = gen(f, task_type="code")
    assert r["provider"] == "ollama" and r["local_first"] is True


def test_cloud_first_env_parsing(monkeypatch):
    for v in ("1", "true", "YES", "on"):
        monkeypatch.setenv("SHORTS_CLOUD_FIRST", v)
        assert gt.cloud_first() is True
    for v in ("0", ""):
        monkeypatch.setenv("SHORTS_CLOUD_FIRST", v)
        assert gt.cloud_first() is False


def test_local_only_wins_over_cloud_first(monkeypatch):
    monkeypatch.setenv("FALLBACK_CODER_LOCAL_ONLY", "1")
    monkeypatch.setenv("SHORTS_CLOUD_FIRST", "1")
    monkeypatch.setattr(gt, "generate", lambda *a, **k: (_ for _ in ()).throw(AssertionError("remote used")))
    monkeypatch.setattr(gt, "_local_first",
                        lambda *a, **k: {"text": "ok", "provider": "ollama", "model": "m", "error": None})
    assert fc._default_generate("p")["text"] == "ok"


def test_secret_pattern_masks_exaone_key():
    assert gt.secret_hit(EXKEY) == "exaone_key"
    assert EXKEY not in json.dumps(gt.scrub({"a": "x " + EXKEY}))
    m = gt.mask(EXKEY)
    assert m != EXKEY and "*" in m


def test_cli_check_and_flag(monkeypatch):
    import inspect
    assert fc.main(["--check"]) == 0
    src = inspect.getsource(fc.main)
    assert "--cloud-first" in src and "SHORTS_CLOUD_FIRST" in src
