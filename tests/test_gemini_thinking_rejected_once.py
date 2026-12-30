"""thinkingConfig 를 거부하는 모델은 한 번 알게 되면 다음 호출부터 처음부터 빼고 보낸다(요청 낭비·분당 한도 절약).
2026-12-30: gemini-3.5-flash-lite 가 매 호출마다 400 → 옵션 빼고 재시도로 요청이 2배였다."""
import io
import json
import urllib.error

from studio import gemini_text as gt

OK_BODY = {"candidates": [{"content": {"parts": [{"text": "답"}]}, "finishReason": "STOP"}]}


def _http_400(req):
    body = json.dumps({"error": {"code": 400, "message": "Request contains an invalid argument.",
                                 "status": "INVALID_ARGUMENT"}}).encode()
    return urllib.error.HTTPError(req.full_url, 400, "bad", {}, io.BytesIO(body))


def _transport(sent, reject_models):
    def tr(req):
        payload = json.loads(req.data.decode())
        has_thinking = "thinkingConfig" in payload["generationConfig"]
        sent.append((req.full_url, has_thinking))
        if has_thinking and any(m in req.full_url for m in reject_models):
            raise _http_400(req)
        return OK_BODY
    return tr


def _reset():
    getattr(gt, "_NO_THINKING", set()).clear()


def test_second_call_skips_rejected_thinking_option():
    _reset()
    sent = []
    tr = _transport(sent, ["m-reject"])
    r1 = gt._generate_gemini("p", api_key="k", models=["m-reject"], transport=tr)
    r2 = gt._generate_gemini("p", api_key="k", models=["m-reject"], transport=tr)
    assert r1["text"] == "답" and r1["calls"] == 2          # 처음 한 번만 시험(400) 후 재시도
    assert r2["text"] == "답" and r2["calls"] == 1          # 두 번째부터는 처음부터 옵션 없이
    assert sent[2][1] is False
    _reset()


def test_models_accepting_thinking_option_keep_it():
    _reset()
    sent = []
    tr = _transport(sent, ["m-reject"])
    r = gt._generate_gemini("p", api_key="k", models=["m-ok"], transport=tr)
    assert r["calls"] == 1 and sent[0][1] is True
    _reset()


def test_rejection_is_remembered_per_model():
    _reset()
    sent = []
    tr = _transport(sent, ["m-reject"])
    gt._generate_gemini("p", api_key="k", models=["m-reject"], transport=tr)
    sent.clear()
    gt._generate_gemini("p", api_key="k", models=["m-ok"], transport=tr)
    assert sent[0][1] is True                                # 다른 모델은 영향받지 않는다
    _reset()
