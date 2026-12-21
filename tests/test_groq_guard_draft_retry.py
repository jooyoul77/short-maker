import json

from blog_auto import draft
from studio import gemini_text as gt


def _ok(captured):
    def tr(req):
        captured.append(json.loads(req.data))
        return {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
    return tr


def test_groq_input_cap_skips():
    cap = []
    t, e = gt._openai_chat(gt.GROQ_API, "k", "가" * 20000, "openai/gpt-oss-120b", {}, _ok(cap))
    assert t is None and "너무 길어" in e and not cap


def test_groq_output_floor():
    cap = []
    t, _ = gt._openai_chat(gt.GROQ_API, "k", "짧은 입력", "openai/gpt-oss-120b", {"maxOutputTokens": 500}, _ok(cap))
    assert t == "ok" and cap[0]["max_tokens"] == 2048


def test_draft_retries_on_truncation():
    seen = []

    def gen(prompt, config=None):
        seen.append(config["maxOutputTokens"])
        if len(seen) == 1:
            return {"text": "{", "error": "응답이 잘림(MAX_TOKENS)"}
        return {"text": '{"body_markdown":"x"}', "provider": "gemini"}
    d = draft._gen(gen, "p")
    assert d and seen == [4096, 8192]
