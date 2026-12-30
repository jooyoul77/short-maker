"""Gemini 서버 오류(500·502·503·504)는 1→2→4→8초 지수 백오프로 같은 모델에 재시도한 뒤에만 실패로 본다.
(2026-12-30: 순간적인 503 에도 바로 다른 제공자로 넘어가 글 품질이 떨어졌다)
주입 transport(테스트) 기본값은 재시도 0 — 기존 폴백 테스트의 동작을 바꾸지 않는다."""
import io
import json
import urllib.error

from studio import gemini_text as gt

OK = {"candidates": [{"content": {"parts": [{"text": "답"}]}, "finishReason": "STOP"}]}


def _err(req, code):
    body = json.dumps({"error": {"code": code, "message": "x"}}).encode()
    return urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(body))


def _seq(codes):
    """codes 를 차례로 소진: 정수면 그 HTTP 오류, None 이면 성공."""
    it = iter(codes)

    def tr(req):
        c = next(it)
        if c is None:
            return OK
        raise _err(req, c)
    return tr


def _sleeps(monkeypatch):
    s = []
    monkeypatch.setattr(gt, "_sleep", lambda x: s.append(x))
    return s


def test_503_then_success_retries_same_model_with_1_2_4_8(monkeypatch):
    s = _sleeps(monkeypatch)
    r = gt._generate_gemini("p", api_key="k", models=["m"], transport=_seq([503, 503, 503, 503, None]), backoff=(1, 2, 4, 8))
    assert r["text"] == "답" and r["calls"] == 5 and s == [1, 2, 4, 8]


def test_gives_up_after_all_delays_and_returns_the_error(monkeypatch):
    s = _sleeps(monkeypatch)
    r = gt._generate_gemini("p", api_key="k", models=["m"], transport=_seq([503] * 9), backoff=(1, 2))
    assert r["text"] is None and "503" in r["error"] and r["calls"] == 3 and s == [1, 2]


def test_all_5xx_codes_are_retried(monkeypatch):
    for code in (500, 502, 503, 504):
        s = _sleeps(monkeypatch)
        r = gt._generate_gemini("p", api_key="k", models=["m"], transport=_seq([code, None]), backoff=(1,))
        assert r["text"] == "답" and s == [1], code


def test_client_errors_are_not_retried(monkeypatch):
    s = _sleeps(monkeypatch)
    r = gt._generate_gemini("p", api_key="k", models=["m"], transport=_seq([403, None]), backoff=(1, 2))
    assert r["text"] is None and r["calls"] == 1 and s == []


def test_injected_transport_default_has_no_backoff(monkeypatch):
    s = _sleeps(monkeypatch)
    r = gt._generate_gemini("p", api_key="k", models=["m"], transport=_seq([500, None]))
    assert r["text"] is None and r["calls"] == 1 and s == []


def test_max_calls_still_limits_retries(monkeypatch):
    _sleeps(monkeypatch)
    r = gt._generate_gemini("p", api_key="k", models=["m"], transport=_seq([503] * 9), backoff=(1, 2, 4, 8), max_calls=2)
    assert r["calls"] == 2
