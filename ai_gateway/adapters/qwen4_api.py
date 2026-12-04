"""Qwen4 API(알리바바 DashScope, OpenAI 호환) 텍스트 어댑터 — Phase 64.

대본·프롬프트 대량 생성용 초저가 클라우드 경로. 표준 TextRequest → TextResult.
- 엔드포인트: https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions
  (환경변수 DASHSCOPE_BASE_URL 로 변경 가능)
- 키: 환경변수 DASHSCOPE_API_KEY 만 읽는다. 코드·로그·리포트에 키를 절대 남기지 않는다.
- 키가 없으면 registry 에서 installed=false → 라우터가 Ollama(gemma4:12b·qwen3.5:9b)로 자동 폴백.
  호출 중 오류(네트워크·한도·키 오류)도 ok=False 로 돌려줘 라우터가 다음 chain 모델로 넘어간다.
- 모델: qwen-max / qwen3.5-plus / qwen4-35b-a3b (registry 의 "api_model").
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request

from .base import Stopwatch, TextRequest, TextResult

DEFAULT_BASE = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
KEY_ENV = "DASHSCOPE_API_KEY"
SUPPORTED = ("qwen-max", "qwen3.5-plus", "qwen4-35b-a3b")
log = logging.getLogger("ai_gateway.qwen4_api")
_WARNED = False


def api_key(environ=None) -> str | None:
    v = (environ if environ is not None else os.environ).get(KEY_ENV, "").strip()
    return v or None


def warn_missing_key(environ=None) -> bool:
    """키가 없으면 경고를 한 번만 남기고 True. (폴백은 라우터가 처리)"""
    global _WARNED
    if api_key(environ):
        return False
    if not _WARNED:
        _WARNED = True
        log.warning("%s 환경변수가 없어 Qwen4 API 를 건너뜁니다 → 로컬 Ollama(gemma4:12b·qwen3.5:9b)로 폴백", KEY_ENV)
    return True


class Qwen4APIAdapter:
    def __init__(self, base_url: str | None = None, api_key_value: str | None = None, opener=None):
        self.base = (base_url or os.environ.get("DASHSCOPE_BASE_URL") or DEFAULT_BASE).rstrip("/")
        self._key = api_key_value
        self._open = opener or urllib.request.urlopen   # 테스트에서 가짜 opener 주입

    def _key_now(self) -> str | None:
        return self._key or api_key()

    def generate(self, model: dict, req: TextRequest) -> TextResult:
        res = TextResult(ok=False, model=model["id"], commercial_ok=bool(model.get("commercial_ok")),
                         license=model.get("license", "unknown"))
        key = self._key_now()
        if not key:
            warn_missing_key()
            res.error = f"{KEY_ENV} 없음 — 로컬 Ollama 로 폴백"
            return res
        name = model.get("api_model") or model["id"]
        msgs = ([{"role": "system", "content": req.system}] if req.system else []) + [{"role": "user", "content": req.prompt}]
        body = {"model": name, "messages": msgs, "temperature": req.temperature, "max_tokens": req.max_tokens,
                "seed": int(req.seed), "stream": False}
        if req.json_mode:
            body["response_format"] = {"type": "json_object"}
        if model.get("disable_thinking"):
            body["enable_thinking"] = False
        http = urllib.request.Request(self.base + "/chat/completions", data=json.dumps(body).encode("utf-8"),
                                      method="POST", headers={"Content-Type": "application/json",
                                                              "Authorization": f"Bearer {key}"})
        try:
            with Stopwatch() as sw:
                with self._open(http, timeout=req.timeout_sec) as r:
                    j = json.loads(r.read().decode("utf-8"))
            choice = (j.get("choices") or [{}])[0]
            res.text = (((choice.get("message") or {}).get("content")) or "").strip()
            usage = j.get("usage") or {}
            ct = usage.get("completion_tokens")
            res.elapsed_sec, res.ok = sw.sec, bool(res.text)
            res.tokens_per_sec = round(ct / sw.sec, 1) if ct and sw.sec else None
            res.extra = {"api_model": name, "usage": usage, "endpoint": self.base}
            if not res.ok:
                res.error = "빈 응답"
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            res.error = f"HTTP {e.code}: {detail}".replace(key, "***")
        except Exception as e:  # noqa: BLE001
            res.error = f"{type(e).__name__}: {e}".replace(key, "***")
        return res
