"""Gemini 무료 API 텍스트 호출 — 키·모델·상태·호출·스크럽의 단일 출처 (작업 지시서 #150).

규칙은 scripts/collect_raw_and_brief.py(#138)와 같다(상수·상태 파일 동일, 테스트로 고정). 그 스크립트는 import 하지 않는다.
키는 헤더(x-goog-api-key)로만 보내고, 어떤 로그·오류 문구에도 원문을 남기지 않는다.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

from studio.core.paths import ROOT
from studio.env import ALIASES, load_env

STATE = ROOT / "studio" / "state" / "gemini_text_model.json"
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_LIST_API = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
GEMINI_TIMEOUT = 90
GEMINI_MAX_WAIT = 30
GEMINI_DEFAULT_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3.8-flash")
KEY_NAMES = ALIASES["GEMINI_API_KEY"]
DEFAULT_CONFIG = {"temperature": 0.2, "maxOutputTokens": 4096}

SECRET_PATTERNS = (
    ("key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}"), "<key>"),
    ("token", re.compile(r"sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|Bearer\s+\S+"), "<token>"),
    ("email", re.compile(r"[\w.+-]+@[\w-]+\.[\w.]{2,}"), "<email>"),
    ("path", re.compile(r"""(?:(?<![A-Za-z])[A-Za-z]:[\\/]|/(?:home|Users)/)[^\s"']*"""
                        r"""(?:[ ][^\s"'\\/]+[\\/][^\s"']*)*"""), "<path>"),
    ("phone", re.compile(r"\+?\d{2,3}[- ]?\d{3,4}[- ]?\d{4}"), "<phone>"),
)
SECRET_NAME_RE = re.compile(r"key|token|secret|pass|계좌|주민|카드|cvc", re.I)


def api_key() -> str | None:
    load_env()
    for name in KEY_NAMES:
        v = (os.environ.get(name) or "").strip()
        if v:
            return v
    return None


def mask(v) -> str:
    if not v:
        return "(없음)"
    v = str(v)
    return v[:4] + "****" + v[-4:] if len(v) > 8 else "****"


def models() -> tuple[str, ...]:
    load_env()
    forced = [m.strip() for m in (os.environ.get("GEMINI_TEXT_MODEL") or "").split(",") if m.strip()]
    if forced:
        return tuple(dict.fromkeys(forced))
    out = list(GEMINI_DEFAULT_MODELS)
    try:
        saved = json.loads(STATE.read_text(encoding="utf-8")).get("model")
        if isinstance(saved, str) and saved.strip():
            out.insert(0, saved.strip())
    except (OSError, ValueError, AttributeError):
        pass
    return tuple(dict.fromkeys(out))


def remember_model(model: str) -> None:
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE.with_name(STATE.name + ".tmp")
        tmp.write_text(json.dumps({"model": model, "at": datetime.now().isoformat(timespec="seconds")}) + "\n",
                       encoding="utf-8")
        os.replace(tmp, STATE)
    except OSError:
        pass


def scrub(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            secret = SECRET_NAME_RE.search(re.sub(r"(?i)keywords?", "", str(k)))
            out[scrub(str(k))] = "<secret>" if secret else scrub(v)
        return out
    if isinstance(obj, (list, tuple)):
        return [scrub(v) for v in obj]
    if isinstance(obj, str):
        for _, rx, repl in SECRET_PATTERNS:
            obj = rx.sub(repl, obj)
    return obj


def secret_hit(text: str) -> str | None:
    for name, rx, _ in SECRET_PATTERNS:
        if rx.search(text or ""):
            return name
    return None


def _redact(text: str, key: str | None) -> str:
    return text.replace(key, mask(key)) if key else text


def _retry_delay(body: str) -> float | None:
    try:
        for d in json.loads(body).get("error", {}).get("details") or []:
            m = re.match(r"([\d.]+)s", str(d.get("retryDelay") or ""))
            if m:
                return float(m.group(1))
    except (ValueError, AttributeError):
        pass
    return None


def _parse(j: dict) -> tuple[str | None, str | None]:
    block = (j.get("promptFeedback") or {}).get("blockReason")
    if block:
        return None, f"차단됨: {block}"
    cand = (j.get("candidates") or [{}])[0]
    parts = (cand.get("content") or {}).get("parts") or []
    text = "".join(p.get("text") or "" for p in parts if not p.get("thought")).strip()
    if cand.get("finishReason") == "MAX_TOKENS":
        return text or None, "응답이 잘림(MAX_TOKENS)"
    return (text, None) if text else (None, "응답이 비어 있음")


def default_transport(req: urllib.request.Request) -> dict:
    with urllib.request.urlopen(req, timeout=GEMINI_TIMEOUT) as res:
        return json.load(res)


class _Budget(Exception):
    pass


def generate(prompt: str, api_key: str | None = None, models: tuple | list | None = None,
             config: dict | None = None, transport=None, max_calls: int | None = None) -> dict:
    """{"text","error","model","calls"}. 429 는 짧은 retryDelay(PerDay 아님)일 때만 1회 대기 후 재시도."""
    key = api_key if api_key is not None else globals()["api_key"]()
    if not key:
        return {"text": None, "error": "GEMINI_API_KEY 미설정", "model": None, "calls": 0}
    transport = transport or default_transport
    chain = tuple(models) if models else globals()["models"]()
    chain = chain[:3]
    calls, last_err, model = 0, "사용할 모델이 없음", None
    for model in chain:
        use_thinking, waited = True, False
        while True:
            if max_calls is not None and calls >= max_calls:
                return {"text": None, "error": f"호출 한도({max_calls}회) 도달 — {last_err}", "model": model, "calls": calls}
            cfg = dict(DEFAULT_CONFIG)
            cfg.update(config or {})
            if use_thinking:
                cfg["thinkingConfig"] = {"thinkingBudget": 0}
            req = urllib.request.Request(
                GEMINI_API.format(model=model),
                data=json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                                 "generationConfig": cfg}).encode("utf-8"),
                headers={"Content-Type": "application/json", "x-goog-api-key": key})
            calls += 1
            try:
                text, err = _parse(transport(req))
            except urllib.error.HTTPError as e:
                body = _redact(e.read().decode("utf-8", "replace"), key)
                last_err = f"HTTP {e.code}: {' '.join(body[:300].split())}"
                if e.code == 400 and use_thinking and "thinking" in body.lower():
                    use_thinking = False
                    continue
                if e.code == 404 or (e.code == 400 and "model" in body.lower()):
                    break
                if e.code == 429:
                    delay = _retry_delay(body)
                    if not waited and delay is not None and delay <= GEMINI_MAX_WAIT and "PerDay" not in body:
                        waited = True
                        time.sleep(delay)
                        continue
                    break                        # 다음 모델
                return {"text": None, "error": last_err, "model": model, "calls": calls}
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                return {"text": None, "error": _redact(f"연결 실패: {e}", key), "model": model, "calls": calls}
            except (ValueError, AttributeError, TypeError) as e:
                return {"text": None, "error": _redact(f"응답 해석 실패: {e}", key), "model": model, "calls": calls}
            if text:
                remember_model(model)
            return {"text": text, "error": err, "model": model, "calls": calls}
    return {"text": None, "error": last_err, "model": model, "calls": calls}


def probe(key: str, transport=None) -> tuple[list[str], str | None]:
    """생성 호출 없이 모델 목록만 본다(GET)."""
    req = urllib.request.Request(GEMINI_LIST_API, headers={"x-goog-api-key": key})
    try:
        j = (transport or default_transport)(req)
    except urllib.error.HTTPError as e:
        return [], f"HTTP {e.code}: {' '.join(_redact(e.read().decode('utf-8', 'replace'), key)[:300].split())}"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        return [], _redact(f"연결 실패: {e}", key)
    names = []
    for m in j.get("models") or []:
        name = str(m.get("name") or "").removeprefix("models/")
        if ("generateContent" in (m.get("supportedGenerationMethods") or []) and "flash" in name
                and not any(x in name for x in ("tts", "image", "embed", "live", "native-audio"))):
            names.append(name)
    return names, None
