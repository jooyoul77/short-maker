"""잘린 응답 폴백 · Groq 400 오판 차단 · blog_auto 결과 알림."""
import io
import json
import urllib.error

from blog_auto import run
from studio import gemini_text as gt

TOOL = 'HTTP 400: {"error":{"message":"Tool choice is none, but model called a tool","code":"tool_use_failed"}}'


def _choice(text, finish="stop"):
    return {"choices": [{"message": {"content": text}, "finish_reason": finish}]}


def test_tool_use_400_is_not_dead(tmp_path):
    p = tmp_path / "h.json"
    assert gt.mark_model_failure("groq", "m", TOOL, path=p) == ""
    gone = 'HTTP 400: {"error":{"message":"The model `x` has been decommissioned"}}'
    assert gt.mark_model_failure("groq", "x", gone, path=p) == "dead"


def test_tool_use_400_retries_once():
    calls = []

    def transport(req):
        calls.append(1)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(b'{"code":"tool_use_failed"}'))
        return _choice("ok")

    assert gt._openai_chat(gt.GROQ_API, "k", "p", "m", {}, transport) == ("ok", None)


def test_truncated_falls_back_to_next_model(monkeypatch):
    monkeypatch.setattr(gt, "fallback_key", lambda name, paths=None: "k" if name == "GROQ_API_KEY" else None)
    monkeypatch.delenv("SHORTS_NO_LLM_FALLBACK", raising=False)
    monkeypatch.delenv("GROQ_MODELS", raising=False)

    def transport(req):
        if "generativelanguage" in req.full_url:
            return {"candidates": [{"content": {"parts": [{"text": "반"}]}, "finishReason": "MAX_TOKENS"}]}
        model = json.loads(req.data)["model"]
        return _choice("반", "length") if model == gt.GROQ_MODELS[0] else _choice("전체")

    r = gt._generate_chain("p", "key", ("g1",), None, transport)
    assert (r["text"], r["model"]) == ("전체", gt.GROQ_MODELS[1])


def test_notify_result():
    sent = []
    assert run.notify_result({"state": "dry_run", "title": "t", "chars": 1200}, "naver_1030", "d", sender=sent.append)
    assert run.notify_result({"state": "failed", "error_code": "llm_unavailable"}, "s", "d", sender=sent.append)
    assert not run.notify_result({"state": "skipped"}, "s", "d", sender=sent.append)
    assert len(sent) == 2 and "성공" in sent[0] and "llm_unavailable" in sent[1]
