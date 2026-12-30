"""근거 검색(gemini_grounded)이 429(한도 초과)면 둘째 키(GEMINI_API_KEY_2)로 한 번 더 시도한다.
(2026-12-30: 429 + 뉴스 RSS 0건이 겹쳐 블로그 초안이 facts_empty 로 계속 반려된 사례)"""
import io
import json
import urllib.error

from blog_auto import facts


import pytest


@pytest.fixture(autouse=True)
def _no_env_file(monkeypatch):
    """실제 설정 파일(.env)에 둘째 키가 있는 PC 에서도 결과가 같도록 파일 읽기를 막는다."""
    monkeypatch.setattr(facts.config, "get_env", lambda name, default="": default)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _ok_body():
    return json.dumps({"candidates": [{"content": {"parts": [{"text": "요약"}]},
                                       "groundingMetadata": {"groundingChunks": [{"web": {"uri": "https://x.test/a"}}]}}]}).encode()


def _opener(used, bad_keys):
    def op(req, timeout=0):
        key = dict(req.header_items()).get("X-goog-api-key")
        used.append(key)
        if key in bad_keys:
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, None)
        return _Resp(_ok_body())
    return op


def test_second_key_used_after_429(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY_2", "k2")
    used = []
    r = facts.gemini_grounded("q", api_key="k1", opener=_opener(used, {"k1"}))
    assert r["ok"] and r["urls"] == ["https://x.test/a"]
    assert "k1" in used and used[-1] == "k2"


def test_no_second_key_keeps_failure(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY_2", raising=False)
    used = []
    r = facts.gemini_grounded("q", api_key="k1", opener=_opener(used, {"k1"}))
    assert not r["ok"] and "429" in r["error"] and set(used) == {"k1"}


def test_same_second_key_not_retried(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY_2", "k1")
    used = []
    r = facts.gemini_grounded("q", api_key="k1", opener=_opener(used, {"k1"}))
    assert not r["ok"] and set(used) == {"k1"}


def test_non_429_error_does_not_rotate(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY_2", "k2")
    used = []

    def op(req, timeout=0):
        used.append(dict(req.header_items()).get("X-goog-api-key"))
        raise urllib.error.HTTPError(req.full_url, 500, "boom", {}, None)
    r = facts.gemini_grounded("q", api_key="k1", opener=op)
    assert not r["ok"] and "k2" not in used


def test_default_model_is_not_retired_and_chain_has_two(monkeypatch):
    """폐기된 gemini-2.5-* 를 기본으로 쓰면 매번 404 로 헛걸음한다(2026-12-22 폐기 확인)."""
    tried = []

    def op(req, timeout=0):
        tried.append(req.full_url.split("/models/")[1].split(":")[0])
        raise urllib.error.HTTPError(req.full_url, 429, "x", {}, None)
    facts.gemini_grounded("q", api_key="k1", opener=op)
    assert tried and not any(m.startswith("gemini-2.5") for m in tried)
    assert len(set(tried)) == 2
