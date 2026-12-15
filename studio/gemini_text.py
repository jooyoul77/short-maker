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

# 작업 #330: Gemini 실패(타임아웃·429·빈 응답) 시 다른 제공자 무료 키로 우회
GROQ_API = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_API = "https://openrouter.ai/api/v1/chat/completions"
FALLBACK_TIMEOUT = 45
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
OPENROUTER_MODELS = ("z-ai/glm-5.3:free", "google/gemma-4-31b-it:free", "meta/muse-ember-1.1:free")
FALLBACKS = (("groq", "GROQ_API_KEY", GROQ_API, GROQ_MODELS),
             ("openrouter", "OPENROUTER_API_KEY", OPENROUTER_API, OPENROUTER_MODELS))

SECRET_PATTERNS = (
    ("key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}"), "<key>"),
    ("groq_key", re.compile(r"gsk_[A-Za-z0-9]{20,}"), "<key>"),
    ("openrouter_key", re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}"), "<key>"),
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
    timeout = GEMINI_TIMEOUT if "generativelanguage" in req.full_url else FALLBACK_TIMEOUT
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.load(res)


class _Budget(Exception):
    pass


def _generate_gemini(prompt: str, api_key: str | None = None, models: tuple | list | None = None,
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
            return {"text": text, "error": err, "model": model, "calls": calls, "provider": "gemini", "fallbacks": []}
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


def fallback_key(name: str, paths=None) -> str | None:
    """폴백 제공자 키. studio/.env 가 있어도 루트 .env 를 함께 본다(파일 없음·읽기 실패 → None)."""
    if paths is None:
        load_env()
    v = (os.environ.get(name) or "").strip()
    if v:
        return v
    from studio.env import parse
    for p in paths if paths is not None else (ROOT / "studio" / ".env", ROOT / ".env"):
        try:
            v = (parse(Path(p).read_text(encoding="utf-8-sig")).get(name) or "").strip()
        except (OSError, ValueError):
            continue
        if v:
            return v
    return None


def fallback_models(names: tuple, env: str = "") -> tuple:
    forced = [m.strip() for m in (os.environ.get(env) or "").split(",") if m.strip()] if env else []
    return tuple(dict.fromkeys(forced or names))[:2]


def _openai_chat(url, key, prompt, model, config, transport) -> tuple[str | None, str | None]:
    cfg = config or {}
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": cfg.get("temperature", DEFAULT_CONFIG["temperature"]),
            "max_tokens": cfg.get("maxOutputTokens", DEFAULT_CONFIG["maxOutputTokens"])}
    if os.environ.get("LLM_FALLBACK_JSON") == "1":
        body["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": "shorts-maker/1.0"})
    try:
        ch = (transport(req).get("choices") or [{}])[0]
        content = (ch.get("message") or {}).get("content")
        text = content.strip() if isinstance(content, str) else ""
    except urllib.error.HTTPError as e:
        b = _redact(e.read().decode("utf-8", "replace"), key)
        return None, f"HTTP {e.code}: {' '.join(b[:300].split())}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return None, _redact(f"연결 실패: {e}", key)
    except (ValueError, AttributeError, TypeError, IndexError, KeyError) as e:
        return None, _redact(f"응답 해석 실패: {e}", key)
    if not text:
        return None, "응답이 비어 있음"
    return text, ("응답이 잘림(MAX_TOKENS)" if ch.get("finish_reason") == "length" else None)


def _no_such_model(err: str | None) -> bool:
    e = (err or "").lower()
    return e.startswith(("http 404", "http 410")) or (e.startswith("http 400") and "model" in e)


def generate(prompt: str, api_key: str | None = None, models: tuple | list | None = None,
             config: dict | None = None, transport=None, max_calls: int | None = None) -> dict:
    """{"text","error","model","calls","provider","fallbacks"}. Gemini 실패 시 Groq → OpenRouter(:free) 로 우회."""
    transport = transport or default_transport
    r = _generate_gemini(prompt, api_key, models, config, transport, max_calls)
    if r.get("text"):
        r.setdefault("provider", "gemini")
        r.setdefault("fallbacks", [])
        return r
    r["provider"], r["fallbacks"] = None, []
    calls = r.get("calls", 0)
    if os.environ.get("SHORTS_NO_LLM_FALLBACK") == "1" or (max_calls is not None and calls >= max_calls):
        return r
    base, fails, last = r.get("error") or "", [], {}
    for prov, kname, url, defaults in FALLBACKS:
        key = fallback_key(kname)
        if not key:
            continue
        for model in fallback_models(defaults, prov.upper() + "_MODELS"):
            if max_calls is not None and calls >= max_calls:
                break
            calls += 1
            text, err = _openai_chat(url, key, prompt, model, config, transport)
            fails.append({"provider": prov, "model": model, "error": None if text else (err or "응답이 비어 있음")})
            if text:
                r.update(text=text, error=err, model=model, provider=prov, calls=calls, fallbacks=fails)
                return r
            last[prov] = err
            if not _no_such_model(err):
                break
    r["calls"], r["fallbacks"] = calls, fails
    if fails:
        r["error"] = " | ".join([base] + [f"{p}: {' '.join(str(e).split())[:100]}" for p, e in last.items()])[:300]
    return r


if __name__ == "__main__":
    import sys
    if "--check" in sys.argv:
        for n, k in (("gemini", api_key()), ("groq", fallback_key("GROQ_API_KEY")),
                     ("openrouter", fallback_key("OPENROUTER_API_KEY"))):
            print(f"{n}: {'있음 ' + mask(k) if k else '없음'}")
