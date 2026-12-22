import io
import json
import urllib.error

from studio import gemini_text as g


def test_429_rotates_to_key2(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY_2", "k2-dummy")
    monkeypatch.setenv("SHORTS_NO_LLM_FALLBACK", "1")
    seen = []

    def tr(req):
        k = req.headers.get("X-goog-api-key")
        seen.append(k)
        if k == "k1-dummy":
            raise urllib.error.HTTPError("u", 429, "q", {}, io.BytesIO(b'{"error":"PerDay"}'))
        return {"candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}]}

    r = g._generate_chain("hi", "k1-dummy", ("m1",), None, tr)
    assert r["text"] == "ok" and r.get("key_rotated")
    assert "k2-dummy" in seen
