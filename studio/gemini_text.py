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
from collections import deque
from datetime import datetime
from pathlib import Path

from studio.core.paths import ROOT
from studio.env import ALIASES, load_env

STATE = ROOT / "studio" / "state" / "gemini_text_model.json"

OLLAMA_CHAT_API = "http://127.0.0.1:11434/api/chat"
OLLAMA_PS = "http://127.0.0.1:11434/api/ps"
OLLAMA_GENERATE_API = "http://127.0.0.1:11434/api/generate"
OLLAMA_CODER_MODELS = ("my-coder", "qwen2.5-coder:14b")
DEFAULT_NUM_CTX = 8192
CODE_TYPES = ("code", "json")
TRUNCATED = "응답이 잘림(MAX_TOKENS)"
# HTTP 400 은 이 문구일 때만 '없어진 모델'이다. "model" 단어만 보면 Groq 의 일시 오류
# ("... but model called a tool")까지 7일 차단된다(2026-12-21 실측).
_GONE_RE = re.compile(r"model_not_found|model_decommissioned|decommissioned|does not exist|not a valid model|"
                      r"invalid model|unknown model|no such model|model\b.{0,80}?\bnot (?:found|supported)")


def _is_cut(err) -> bool:
    return TRUNCATED in str(err or "")


def _model_matches(want: str, name: str) -> bool:
    if want == name:
        return True
    return name.split(":", 1)[0] == want.split(":", 1)[0]


def _pick_from(installed: list[str], wants) -> str | None:
    for w in wants:
        for name in installed:
            if _model_matches(w, name):
                return name
    return None


def _env_models(key: str) -> list[str]:
    raw = os.environ.get(key, "")
    return [s.strip() for s in raw.split(",") if s.strip()]


def ollama_models(*, transport=None) -> list[str]:
    try:
        req = urllib.request.Request(OLLAMA_TAGS)
        j = (transport or default_transport)(req)
        if not isinstance(j, dict):
            return []
        models = j.get("models")
        if not isinstance(models, list):
            return []
        return [m["name"] for m in models if isinstance(m, dict) and m.get("name")]
    except Exception:
        return []


def pick_ollama_model(installed=None, prefer_coding=False, *, transport=None) -> str | None:
    names = list(installed) if installed is not None else ollama_models(transport=transport)
    if not names:
        return None
    coder = list(OLLAMA_CODER_MODELS)
    text = _env_models("OLLAMA_TEXT_MODELS") + list(OLLAMA_MODELS)
    order = (coder + text) if prefer_coding else (text + coder)
    got = _pick_from(names, order)
    if got:
        return got
    for name in names:
        if "coder" in name.lower():
            return name
    return names[0]


def wants_no_think(model: str, think) -> bool:
    """#407: qwen3 계열은 `think: false` 로도 생각 토큰을 먼저 쓴다(#387b 실측: content 0자).
    프롬프트 앞 `/no_think` 가 답을 내는 유일한 스위치였으므로(#387c), 생각을 끈 호출에는 그 접두를 붙인다.
    `OLLAMA_NO_THINK=0` 이면 끈다."""
    if (os.environ.get("OLLAMA_NO_THINK") or "").strip().lower() in ("0", "false", "off", "no"):
        return False
    if think is not False:
        return False
    return str(model or "").split(":", 1)[0].lower().startswith("qwen3")


def _no_think_prompt(prompt: str, model: str, think=None) -> tuple[str, bool]:
    if prompt.lstrip().startswith("/no_think"):
        return prompt, True
    if wants_no_think(model, think):
        return "/no_think\n" + prompt, True
    return prompt, False


def ollama_chat(prompt, model=None, *, think=None, temperature=0.1, num_ctx=DEFAULT_NUM_CTX,
                json_mode=False, keep_alive=None, timeout=None, transport=None) -> dict:
    """네이티브 Ollama /api/chat. {"text","error","model","think_applied","no_think","tokens_per_sec","seconds"}."""
    name = model or OLLAMA_MODELS[0]
    prompt, no_think = _no_think_prompt(prompt, name, think)
    body = {"model": name, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "options": {"temperature": temperature, "num_ctx": int(os.environ.get("OLLAMA_NUM_CTX") or num_ctx)}}
    if think is not None:
        body["think"] = think
    if json_mode:
        body["format"] = "json"
    if keep_alive is not None:
        body["keep_alive"] = keep_alive
    if transport is not None:
        send = transport
    elif timeout is None:
        send = default_transport
    else:
        def send(req, to=timeout):
            with urllib.request.urlopen(req, timeout=to) as res:
                return json.load(res)
    out = {"text": None, "error": "", "model": name, "think_applied": think, "no_think": no_think,
           "tokens_per_sec": None, "seconds": 0.0}
    t0 = time.time()
    for attempt in (0, 1):
        req = urllib.request.Request(OLLAMA_CHAT_API, data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            j = send(req)
            break
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            if e.code == 400 and "think" in raw and "think" in body and attempt == 0:
                del body["think"]
                out["think_applied"] = False
                body["messages"][0]["content"], out["no_think"] = _no_think_prompt(prompt, name, False)
                continue
            out["error"] = f"HTTP {e.code}: {' '.join(raw[:200].split())}"
            return out
        except Exception as e:
            out["error"] = " ".join(str(e).split())[:200]
            return out
    msg = (j.get("message") or {})
    text = re.sub(r"<think>.*?</think>", "", msg.get("content") or "", flags=re.S).strip()
    ev, dur = j.get("eval_count"), j.get("eval_duration")
    if ev and dur:
        out["tokens_per_sec"] = round(ev / (dur / 1e9), 2)
    out["seconds"] = round(time.time() - t0, 2)
    out["text"] = text or None
    if text and j.get("done_reason") == "length":
        out["error"] = TRUNCATED
    if not text:
        out["error"] = "응답이 비어 있음"
    return out


def free_vram(model=None, *, transport=None) -> dict:
    """Unload loaded Ollama models to free VRAM."""
    tr = transport or default_transport
    try:
        j = tr(urllib.request.Request(OLLAMA_PS))
        if not isinstance(j, dict) or not isinstance(j.get("models"), list):
            raise ValueError("bad ps response")
        names = [m["name"] for m in j["models"] if isinstance(m, dict) and m.get("name")]
    except Exception as e:
        return {"ok": False, "unloaded": [], "error": str(e)}
    if model:
        names = [n for n in names if n == model]
    out = []
    for n in names:
        try:
            b = {"model": n, "keep_alive": 0}
            req = urllib.request.Request(OLLAMA_GENERATE_API, data=json.dumps(b).encode("utf-8"), headers={"Content-Type": "application/json"})
            tr(req)
            out.append(n)
        except Exception:
            pass
    return {"ok": True, "unloaded": out, "error": ""}


def two_pass(prompt, *, review_prompt=None, model=None, generate=None, think_draft=False, think_review=True, task_type="code") -> dict:
    """초안 후 리뷰 1회, 실패 시 초안 유지."""
    if generate is None:
        def generate(p, **kw):
            return ollama_chat(p, model, think=kw.get("think"))
    try:
        d = generate(prompt, think=think_draft, task_type=task_type) or {}
    except Exception as e:
        return {"text": None, "draft": None, "passes": 0, "review_error": str(e) or "초안 없음"}
    draft = d.get("text")
    if not draft:
        return {"text": None, "draft": None, "passes": 0, "review_error": "초안 없음"}
    rp = review_prompt or "아래 코드/JSON 의 문법 오류·누락·에지케이스를 1개만 지적하고, 고칠 것이 있으면 수정본 전체를 같은 JSON 형식으로 다시 출력하라."
    p2 = rp + "\n[원래 요청]\n" + prompt + "\n[초안]\n" + draft
    try:
        r = generate(p2, think=think_review, task_type=task_type) or {}
    except Exception as e:
        return {"text": draft, "draft": draft, "passes": 1, "review_error": str(e) or "리뷰 실패"}
    if not r.get("text"):
        return {"text": draft, "draft": draft, "passes": 1, "review_error": str(r.get("error") or "리뷰 없음")}
    return {"text": r["text"], "draft": draft, "passes": 2, "review_error": ""}


def _local_first(prompt, task_type, prefer_local, think, local_model, config, transport) -> dict | None:
    """로컬 1회 시도, 조건 아니면 None."""
    if os.environ.get("SHORTS_LOCAL_FIRST") == "0":
        return None
    if task_type not in CODE_TYPES and not prefer_local:
        return None
    m = local_model or pick_ollama_model(None, prefer_coding=True, transport=transport)
    if not m:
        return None
    th = think
    if th is None:
        e = (os.environ.get("OLLAMA_THINK") or "").lower()
        if e in ("1", "true"):
            th = True
        elif e in ("0", "false"):
            th = False
        elif task_type in CODE_TYPES:
            th = False
    try:
        r = ollama_chat(prompt, m, think=th, temperature=(config or {}).get("temperature", 0.1), json_mode=(task_type == "json"), transport=transport)
    except Exception as ex:
        return {"text": None, "error": str(ex) or "로컬 실패", "model": m, "provider": "ollama", "calls": 1, "fallbacks": []}
    if r.get("text") and not _is_cut(r.get("error")):
        return {"text": r["text"], "error": None, "model": r.get("model", m), "provider": "ollama", "calls": 1, "fallbacks": [], "think_applied": r.get("think_applied"), "tokens_per_sec": r.get("tokens_per_sec"), "seconds": r.get("seconds")}
    return {"text": None, "error": r.get("error") or "로컬 응답 없음", "model": m, "provider": "ollama", "calls": 1, "fallbacks": []}
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_LIST_API = "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200"
GEMINI_TIMEOUT = 90
GEMINI_MAX_WAIT = 30
# 2026-12-22 실측: gemini-2.5-* 는 HTTP 404(폐기) → gemini-3.5-flash-lite 로 교체
GEMINI_DEFAULT_MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")
KEY_NAMES = ALIASES["GEMINI_API_KEY"]
DEFAULT_CONFIG = {"temperature": 0.2, "maxOutputTokens": 4096}
_NO_THINKING: set = set()      # thinkingConfig 를 거부(400)한 모델 — 다음 호출부터 처음부터 빼고 보낸다
_CALL_TIMES: deque = deque()   # 최근 Gemini 호출 시각(속도 제한용)
GEMINI_RPM_CAP = int(os.environ.get("GEMINI_RPM_CAP", "12"))   # 무료 분당 한도 여유(shortcut: 프로세스별 기록, 여러 프로세스 합산은 못 본다)


def _throttle(now=time.time, sleep=time.sleep, cap=None) -> None:
    """최근 60초 안 호출이 cap 에 닿으면 가장 오래된 호출 시각+60초까지 기다린 뒤 이번 호출 시각을 기록한다."""
    cap = cap or GEMINI_RPM_CAP
    t = now()
    while _CALL_TIMES and t - _CALL_TIMES[0] >= 60:
        _CALL_TIMES.popleft()
    if len(_CALL_TIMES) >= cap:
        wait = 60 - (t - _CALL_TIMES[0]) + 0.5
        if wait > 0:
            sleep(wait)
        t = now()
        while _CALL_TIMES and t - _CALL_TIMES[0] >= 60:
            _CALL_TIMES.popleft()
    _CALL_TIMES.append(t)

# 작업 #330: Gemini 실패(타임아웃·429·빈 응답) 시 다른 제공자 무료 키로 우회
GROQ_API = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_API = "https://openrouter.ai/api/v1/chat/completions"
FALLBACK_TIMEOUT = 45
GROQ_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")
# #407: `meta/muse-ember-1.1:free` 는 무료 티어가 끝나 404(2026-12-17 실측) — 뺀다. 살아 있는 `:free` 는
# 같은 날 openrouter.ai/api/v1/models 에서 확인했다(13종). 앞의 둘은 제공자 쿼터가 달라 한쪽이 429 여도 다른 쪽이 받는다.
OPENROUTER_MODELS = ("google/gemma-4-26b-a4b-it:free", "nvidia/nemotron-3.5-lightning:free")
MIN_TOKENS = {"openrouter": 1024, "nvidia": 2048, "exaone": 8000, "groq": 2048}   # reasoning 모델은 짧은 예산이면 content 가 null

# 작업 #332: 4단 NVIDIA NIM · 5단 로컬 Ollama (llama-3.3-70b-instruct 는 410 EOL — 넣지 않는다)
NVIDIA_API = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_TIMEOUT = 45   # 2026-12-22 실측: qwen4-35b 158초 read timeout → 45초 상한
NVIDIA_MODELS = ("qwen/qwen4-35b-a3b", "nvidia/nemotron-3.5-lightning-30b-a3b")
# 작업 #372: 6단 LG K-EXAONE (무료 티어, OpenAI 호환). enable_thinking 은 강제 true 라 끌 수 없고
# 대신 reasoning_effort(low|high|max, 기본 max)로 조절한다. 추론이 본문보다 길어 max_tokens 하한이 필요하다.
EXAONE_API = "https://api.exaone.ai/v1/chat/completions"
# #407: 4096 예산 + 120초에서 91.5초에 430자 잘림(#401). 8000 예산이면 180초가 필요하고, 16000 은 120초를 넘겨
# 타임아웃(#403 실측) 이므로 상한은 12000 · 재시도는 240초로 둔다. 모두 환경변수로 덮을 수 있다.
EXAONE_TIMEOUT = 180
EXAONE_RETRY_TIMEOUT = 240
# 무료 분당 한도(429) 방지: Groq 입력이 이 글자 수를 넘으면 호출하지 않고 다음 제공자로 넘긴다(env GROQ_MAX_INPUT_CHARS).
MAX_INPUT_CHARS = {"groq": 14000}
MAX_TOKENS_CAP = {"exaone": 12000}  # 요청이 더 큰 예산을 줘도(예: 16000) 한 번에 이만큼까지만 — 시간 안에 답이 나오는 선
EXAONE_MODELS = ("k-exaone",)
OLLAMA_API = "http://127.0.0.1:11434/v1/chat/completions"
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"
OLLAMA_TIMEOUT = 180
OLLAMA_MODELS = ("qwen3:14b", "gemma4:12b")
MODELS_ENV = {"groq": "GROQ_MODELS", "openrouter": "OPENROUTER_MODELS", "nvidia": "NVIDIA_MODELS",
              "exaone": "EXAONE_MODELS", "ollama": "OLLAMA_TEXT_MODELS"}
FALLBACKS = (("groq", "GROQ_API_KEY", GROQ_API, GROQ_MODELS),
             ("openrouter", "OPENROUTER_API_KEY", OPENROUTER_API, OPENROUTER_MODELS),
             ("nvidia", "NVIDIA_API_KEY", NVIDIA_API, NVIDIA_MODELS),
             ("exaone", "EXAONE_API_KEY", EXAONE_API, EXAONE_MODELS),
             ("ollama", None, OLLAMA_API, OLLAMA_MODELS))

# #407: 죽은(404)·한도 초과(429) 슬러그를 기억해 같은 헛호출을 되풀이하지 않는다(리포 밖 상태 파일, git 제외).
HEALTH_STATE = ROOT / "studio" / "state" / "llm_model_health.json"
DEAD_TTL_HOURS = 168      # 404/410 은 슬러그가 사라진 것 → 일주일 뒤에만 다시 본다
CUT_SKIP_AFTER = 2        # MAX_TOKENS 잘림이 이 횟수 연속이면 COOL_MINUTES 동안 건너뜀(nemotron 장문 폭주)
COOL_MINUTES = 30         # 429 는 분 단위로 식는다 → 30분 쉬었다가 다시 시도


SECRET_PATTERNS = (
    ("key", re.compile(r"AIza[0-9A-Za-z_\-]{20,}|AQ\.[0-9A-Za-z_\-]{20,}"), "<key>"),
    ("groq_key", re.compile(r"gsk_[A-Za-z0-9]{20,}"), "<key>"),
    ("openrouter_key", re.compile(r"sk-or-v1-[A-Za-z0-9]{20,}"), "<key>"),
    ("nvidia_key", re.compile(r"nvapi-[A-Za-z0-9_-]+"), "<key>"),
    ("exaone_key", re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "<key>"),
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
        return text or None, TRUNCATED
    return (text, None) if text else (None, "응답이 비어 있음")


def log_attempt(provider, model, text, err, secs, *, injected=False) -> None:
    """제공자별 시도 1건(HTTP 상태·에러 요약·응답 글자 수·소요 초)을 output/blog_auto/logs 에 JSONL 로 남긴다. 시크릿 마스킹. 실패해도 본 작업은 계속."""
    if injected or os.environ.get("LLM_ATTEMPT_LOG") == "0":
        return
    try:
        e = " ".join(str(err or "").split())
        m = re.search(r"HTTP\s*(\d{3})", e)
        rec = {"at": datetime.now().isoformat(timespec="seconds"), "provider": provider, "model": model,
               "ok": bool(text), "http": int(m.group(1)) if m else None,
               "error": scrub(e[:200]) if e else None, "chars": len(text or ""), "secs": round(float(secs), 1)}
        d = ROOT / "output" / "blog_auto" / "logs"
        d.mkdir(parents=True, exist_ok=True)
        with (d / f"llm_attempts_{datetime.now():%Y%m%d}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


def default_transport(req: urllib.request.Request) -> dict:
    u = req.full_url
    timeout = (OLLAMA_TIMEOUT if "11434" in u else NVIDIA_TIMEOUT if "integrate.api.nvidia.com" in u
               else exaone_timeout(0) if "api.exaone.ai" in u
               else GEMINI_TIMEOUT if "generativelanguage" in u else FALLBACK_TIMEOUT)
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.load(res)


class _Budget(Exception):
    pass


_sleep = time.sleep
BACKOFF_5XX = (1, 2, 4, 8)      # 서버 오류(500·502·503·504) 지수 백오프(초). 실제 호출에서만 쓰고, 주입 transport(테스트)는 기본 0회


def _generate_gemini(prompt: str, api_key: str | None = None, models: tuple | list | None = None,
             config: dict | None = None, transport=None, max_calls: int | None = None, backoff: tuple | None = None) -> dict:
    """{"text","error","model","calls"}. 429 는 짧은 retryDelay(PerDay 아님)일 때만 1회 대기 후 재시도. 5xx 는 backoff 초만큼 늘려 가며 같은 모델에 재시도."""
    key = api_key if api_key is not None else globals()["api_key"]()
    if not key:
        return {"text": None, "error": "GEMINI_API_KEY 미설정", "model": None, "calls": 0}
    transport_given = transport is not None
    transport = transport or default_transport
    delays = tuple(backoff) if backoff is not None else (() if transport_given else BACKOFF_5XX)
    chain = tuple(models) if models else globals()["models"]()
    chain = chain[:3]
    calls, last_err, model = 0, "사용할 모델이 없음", None
    for model in chain:
        use_thinking, waited, n5xx = (model not in _NO_THINKING), False, 0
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
            if not transport_given:
                _throttle()
            calls += 1
            _t0, _inj = time.time(), transport_given
            try:
                text, err = _parse(transport(req))
                log_attempt("gemini", model, text, err, time.time() - _t0, injected=_inj)
            except urllib.error.HTTPError as e:
                body = _redact(e.read().decode("utf-8", "replace"), key)
                last_err = f"HTTP {e.code}: {' '.join(body[:300].split())}"
                log_attempt("gemini", model, None, last_err, time.time() - _t0, injected=_inj)
                if e.code == 400 and use_thinking and ("thinking" in body.lower() or "invalid_argument" in body.lower()):
                    use_thinking = False
                    _NO_THINKING.add(model)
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
                if e.code in (500, 502, 503, 504) and n5xx < len(delays):
                    _sleep(delays[n5xx])         # 일시적 서버 혼잡: 1→2→4→8초로 늘려 같은 모델에 재시도
                    n5xx += 1
                    continue
                return {"text": None, "error": last_err, "model": model, "calls": calls}
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                log_attempt("gemini", model, None, f"연결 실패: {e}", time.time() - _t0, injected=_inj)
                return {"text": None, "error": _redact(f"연결 실패: {e}", key), "model": model, "calls": calls}
            except (ValueError, AttributeError, TypeError) as e:
                log_attempt("gemini", model, None, f"응답 해석 실패: {e}", time.time() - _t0, injected=_inj)
                return {"text": None, "error": _redact(f"응답 해석 실패: {e}", key), "model": model, "calls": calls}
            if text and _is_cut(err):            # 잘린 응답은 성공이 아니다 → 다음 모델·제공자
                last_err = err
                break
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


def exaone_timeout(attempt: int = 0) -> float:
    """#407: 1차 180초(EXAONE_TIMEOUT), 잘림 재시도 240초(EXAONE_RETRY_TIMEOUT). `EXAONE_TIMEOUT` env 로 둘 다 덮을 수 있다."""
    env = (os.environ.get("EXAONE_TIMEOUT") or "").strip()
    if env:
        try:
            return float(env)
        except ValueError:
            pass
    return float(EXAONE_RETRY_TIMEOUT if attempt else EXAONE_TIMEOUT)


def _openai_chat(url, key, prompt, model, config, transport) -> tuple[str | None, str | None]:
    cfg = config or {}
    raw_transport = transport
    transport = transport or default_transport
    nim = "integrate.api.nvidia.com" in url
    local = "11434" in url
    max_tokens = cfg.get("maxOutputTokens", DEFAULT_CONFIG["maxOutputTokens"])
    prov = ("nvidia" if nim else "openrouter" if "openrouter.ai" in url
            else "exaone" if "exaone.ai" in url else "groq" if "groq.com" in url else "")
    in_cap = MAX_INPUT_CHARS.get(prov)
    if in_cap and prov == "groq":
        try:
            in_cap = int(os.environ.get("GROQ_MAX_INPUT_CHARS") or in_cap)
        except ValueError:
            pass
    if in_cap and len(prompt) > in_cap:          # 입력 상한: 무료 TPM 429·추론 예산 잠식 방지 → 다음 제공자로
        return None, f"입력이 너무 길어 건너뜀({len(prompt)}자>{in_cap}자)"
    floor = MIN_TOKENS.get(prov, 0)
    max_tokens = max(max_tokens, floor) if floor else max_tokens
    cap = MAX_TOKENS_CAP.get(prov)
    if cap and max_tokens > cap:                 # #407: 16000 은 실측 타임아웃 → 한 번에 이 선까지만
        max_tokens = cap
    if local:                                    # #407: qwen3 는 /no_think 접두가 없으면 답 전에 생각만 쓰는 때가 있다
        prompt, _ = _no_think_prompt(prompt, model, False)
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": cfg.get("temperature", DEFAULT_CONFIG["temperature"]),
            "max_tokens": max_tokens}
    if os.environ.get("LLM_FALLBACK_JSON") == "1":
        if local:
            body["format"] = "json"
        else:
            body["response_format"] = {"type": "json_object"}
    if prov == "exaone":                       # K-EXAONE 은 thinking 강제 → 강도만 낮춘다(다른 제공자엔 넣지 않는다)
        body["reasoning_effort"] = (os.environ.get("EXAONE_REASONING_EFFORT") or "low").strip() or "low"
    headers = {"Content-Type": "application/json", "User-Agent": "shorts-maker/1.0"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    for attempt in (0, 1):
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=headers)
        try:
            if raw_transport is not None:
                resp = transport(req)
            elif prov == "exaone":               # 예산이 큰 재시도는 더 길게 기다린다
                with urllib.request.urlopen(req, timeout=exaone_timeout(attempt)) as res:
                    resp = json.load(res)
            else:
                resp = transport(req)
            ch = (resp.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            content = msg.get("content")
            text = content.strip() if isinstance(content, str) else ""
            note = None
            usage = resp.get("usage") or {}
            used = (((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
                     or usage.get("reasoning_tokens")) or 0)   # exaone 은 usage.reasoning_tokens 최상위
            if not text and attempt == 0 and ch.get("finish_reason") == "length" and used > 0 and prov in MIN_TOKENS:
                # 생각만 하다 예산 소진 → 1회 재시도(exaone 은 12000 상한 · 240초)
                body["max_tokens"] = min(body["max_tokens"] * 2, cap or 8192)
                continue
            if not text:
                rc = msg.get("reasoning_content") or msg.get("reasoning")
                if isinstance(rc, str) and rc.strip():
                    if os.environ.get("LLM_FALLBACK_JSON") == "1" and "{" not in rc:
                        # #407: JSON 을 원했는데 생각 글만 왔으면 답이 아니다 → 다음 제공자로 넘긴다
                        return None, "content 비었음 — reasoning 만 있어 JSON 이 아님"
                    text, note = rc.strip(), "content 비었음(reasoning_content 사용)"
            break
        except urllib.error.HTTPError as e:
            b = _redact(e.read().decode("utf-8", "replace"), key)
            if (nim or prov == "exaone") and e.code == 400 and attempt == 0 and "response_format" in body:
                del body["response_format"]          # NIM·K-EXAONE 이 JSON 모드를 거부 → 1회만 빼고 재시도
                continue
            if e.code == 400 and attempt == 0 and "tool_use_failed" in b:
                continue                             # gpt-oss 가 가끔 멋대로 도구를 부른다(일시 오류) → 1회 재시도
            return None, f"HTTP {e.code}: {' '.join(b[:300].split())}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return None, _redact(f"연결 실패: {e}", key)
        except (ValueError, AttributeError, TypeError, IndexError, KeyError) as e:
            return None, _redact(f"응답 해석 실패: {e}", key)
    if not text:
        return None, "응답이 비어 있음"
    if ch.get("finish_reason") == "length":
        return text, TRUNCATED
    return text, note


def _no_such_model(err: str | None) -> bool:
    e = (err or "").lower()
    return e.startswith(("http 404", "http 410")) or (e.startswith("http 400") and bool(_GONE_RE.search(e)))


def _health_path(path=None) -> Path:
    """명시 path > `LLM_HEALTH_STATE` env > 기본 상태 파일(테스트는 conftest 가 env 로 리포 밖 경로를 준다)."""
    if path is not None:
        return Path(path)
    env = (os.environ.get("LLM_HEALTH_STATE") or "").strip()
    return Path(env) if env else HEALTH_STATE


def _read_health(path=None) -> dict:
    try:
        data = json.loads(_health_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_health(data: dict, path=None) -> None:
    p = _health_path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except OSError:
        pass


def _now_ts() -> float:
    return time.time()


def model_block(provider: str, model: str, *, path=None, now=None) -> str:
    """시도 가능이면 "", 아니면 "dead"(404·410 — 슬러그 종료) | "cooldown"(429 — 한도)."""
    ent = (_read_health(path).get("models") or {}).get(f"{provider}:{model}")
    if not isinstance(ent, dict):
        return ""
    try:
        until = float(ent.get("until"))
    except (TypeError, ValueError):
        return ""
    if (now if now is not None else _now_ts()) < until:
        return str(ent.get("state") or "")
    return ""


def mark_model_failure(provider: str, model: str, err: str | None, *, path=None, now=None) -> str:
    """404/410 은 dead(7일), HTTP 429 는 cooldown(30분) 으로 기록한다. 그 밖의 오류는 기록하지 않는다."""
    e = err or ""
    if _no_such_model(e):
        state, ttl = "dead", DEAD_TTL_HOURS * 3600
    elif e.startswith("HTTP 429"):
        state, ttl = "cooldown", COOL_MINUTES * 60
    elif _is_cut(e):
        state, ttl = "cooldown", COOL_MINUTES * 60     # MAX_TOKENS 잘림 반복 → 아래에서 횟수 확인
    else:
        return ""
    t0 = now if now is not None else _now_ts()
    data = _read_health(path)
    models = data.get("models") if isinstance(data.get("models"), dict) else {}
    if _is_cut(e):
        key = f"{provider}:{model}"
        cuts = data.get("cuts") if isinstance(data.get("cuts"), dict) else {}
        n = int(cuts.get(key, 0) or 0) + 1
        cuts[key] = n
        data["cuts"] = cuts
        if n < CUT_SKIP_AFTER:
            _write_health(data, path)
            return ""
        cuts[key] = 0
    models[f"{provider}:{model}"] = {"state": state, "error": " ".join(e.split())[:120],
                                     "at": datetime.now().isoformat(timespec="seconds"),
                                     "until": round(t0 + ttl, 3)}
    data["models"] = models
    _write_health(data, path)
    return state


def mark_model_ok(provider: str, model: str, *, path=None) -> None:
    """성공한 슬러그의 기록은 지운다(한도가 돌아왔을 때 바로 재사용)."""
    data = _read_health(path)
    models = data.get("models") if isinstance(data.get("models"), dict) else {}
    changed = models.pop(f"{provider}:{model}", None) is not None
    cuts = data.get("cuts") if isinstance(data.get("cuts"), dict) else {}
    if cuts.pop(f"{provider}:{model}", None):
        changed = True
    if changed:
        data["models"], data["cuts"] = models, cuts
        _write_health(data, path)


def live_models(provider: str, models, *, path=None) -> list[str]:
    """죽었거나(404·410) 한도에 걸린(429) 슬러그를 빼고 돌려준다. 전부 빠지면 빈 목록(그 제공자는 이번에 건너뛴다)."""
    return [str(m) for m in models if not model_block(provider, str(m), path=path)]


def cloud_first() -> bool:
    """작업 #372: 클라우드 무료 체인을 로컬보다 먼저 타는 스위치(SHORTS_CLOUD_FIRST=1/true/yes/on).
    끄는 것이 기본값이고, `_local_first` 자체는 건드리지 않는다(`FALLBACK_CODER_LOCAL_ONLY`·#330 회귀 보존)."""
    return (os.environ.get("SHORTS_CLOUD_FIRST") or "").strip().lower() in ("1", "true", "yes", "on")


def generate(prompt: str, api_key: str | None = None, models: tuple | list | None = None,
             config: dict | None = None, transport=None, max_calls: int | None = None,
             task_type: str | None = None, prefer_local: bool = False, think: bool | None = None,
             local_model: str | None = None) -> dict:
    """코딩·JSON(task_type)이면 로컬 Ollama 를 1회 먼저, 아니면 기존 체인. think_applied·local_first·local_first_attempted 항상 포함."""
    if task_type and (os.environ.get("USE_TYPED_ROUTER") or "").strip().lower() in ("1", "true", "yes", "on"):
        from ai_gateway import typed_router      # 스위치 꺼짐(기본)이면 이 블록은 건너뜀 = 1초 롤백
        if task_type in typed_router.ROUTES:
            tr = typed_router.route_text(task_type, prompt, config, transport)
            tr.setdefault("calls", len(tr["attempts"]))
            tr.setdefault("fallbacks", [])
            return tr
    lf = None if cloud_first() else _local_first(prompt, task_type, prefer_local, think, local_model, config, transport)
    if lf and lf.get("text"):
        lf.update(local_first=True, local_first_attempted=True)
        return lf
    r = _generate_chain(prompt, api_key, models, config, transport, max_calls)
    r.setdefault("think_applied", None)
    r["local_first"], r["local_first_attempted"] = False, lf is not None
    if lf is not None:
        r.setdefault("fallbacks", []).append({"provider": "ollama", "model": lf.get("model"), "error": lf.get("error")})
    return r


def _generate_chain(prompt: str, api_key: str | None = None, models: tuple | list | None = None,
                    config: dict | None = None, transport=None, max_calls: int | None = None) -> dict:
    """{"text","error","model","calls","provider","fallbacks"}. Gemini 실패 시 Groq → OpenRouter(:free) → NVIDIA NIM → 로컬 Ollama 로 우회."""
    injected = transport is not None
    transport = transport or default_transport
    r = _generate_gemini(prompt, api_key, models, config, transport if injected else None, max_calls)
    if not r.get("text") and "HTTP 429" in (r.get("error") or ""):
        k2 = (os.environ.get("GEMINI_API_KEY_2") or "").strip()      # 키 회전: 1호기 쿼터 초과 시 2호기로 1회 재시도
        if k2 and k2 != (api_key or globals()["api_key"]()):
            r2 = _generate_gemini(prompt, k2, models, config, transport if injected else None, max_calls)
            r2["calls"] = r2.get("calls", 0) + r.get("calls", 0)
            if r2.get("text"):
                r2["key_rotated"] = True
            r = r2
    if r.get("text"):
        r.setdefault("provider", "gemini")
        r.setdefault("fallbacks", [])
        return r
    r["provider"], r["fallbacks"] = None, []
    calls = r.get("calls", 0)
    if os.environ.get("SHORTS_NO_LLM_FALLBACK") == "1" or (max_calls is not None and calls >= max_calls):
        return r
    base, fails, last = r.get("error") or "", [], {}
    cut_seen = _is_cut(base)
    for prov, kname, url, defaults in FALLBACKS:
        key = None if kname is None else fallback_key(kname)   # 로컬은 키 없음
        if kname and not key:
            continue
        if prov == "ollama" and injected and not fails:
            continue          # 주입된 가짜 transport 에는 로컬 호스트가 없다(330 회귀 호환). 실서비스는 항상 시도
        wanted = list(fallback_models(defaults, MODELS_ENV.get(prov, prov.upper() + "_MODELS")))
        try_models = wanted
        if not injected:      # #407: 실서비스만 — 죽은 슬러그(404)·한도 초과(429)는 실제로 빼고 부른다(테스트는 그대로)
            try_models = live_models(prov, wanted)
            for m in [m for m in wanted if m not in try_models]:
                fails.append({"provider": prov, "model": m, "error": f"건너뜀({model_block(prov, m)})"})
        for model in try_models:
            if max_calls is not None and calls >= max_calls:
                break
            calls += 1
            _t0 = time.time()
            text, err = _openai_chat(url, key, prompt, model, config, transport)
            log_attempt(prov, model, text, err, time.time() - _t0, injected=injected)
            if not injected:  # #407: 다음 실행이 같은 404·429 를 되풀이하지 않게 기록
                if text and not _is_cut(err):
                    mark_model_ok(prov, model)
                else:
                    mark_model_failure(prov, model, err)
            cut = bool(text) and _is_cut(err)
            if cut:
                text, cut_seen = None, True
            fails.append({"provider": prov, "model": model, "error": None if text else (err or "응답이 비어 있음")})
            if text:
                r.update(text=text, error=err, model=model, provider=prov, calls=calls, fallbacks=fails)
                return r
            if prov == "ollama" and str(err).startswith(("연결 실패", "응답 해석 실패")):
                fails.pop()                          # 로컬 미기동·무응답은 기록 없이 조용히 건너뜀(330 회귀 호환)
                break
            last[prov] = err
            if not (cut or _no_such_model(err)):
                break
    r["calls"], r["fallbacks"] = calls, fails
    if fails:
        r["error"] = " | ".join([base] + [f"{p}: {' '.join(str(e).split())[:100]}" for p, e in last.items()])[:300]
        if cut_seen and not _is_cut(r["error"]):     # 호출자(draft_module_llm)가 잘림을 알고 예산을 늘릴 수 있게
            r["error"] = f"{TRUNCATED} | {r['error']}"[:300]
    return r


OPENROUTER_MODELS_API = "https://openrouter.ai/api/v1/models"


def openrouter_free_models(transport=None) -> list[str]:
    """#407: 죽은 무료 슬러그를 정리할 때 쓰는 공개 목록(키 없이 GET). 실패하면 빈 목록."""
    req = urllib.request.Request(OPENROUTER_MODELS_API, headers={"User-Agent": "shorts-maker/1.0"})
    try:
        j = (transport or default_transport)(req)
        return [str(m.get("id")) for m in (j.get("data") or []) if str(m.get("id") or "").endswith(":free")]
    except Exception:
        return []


def health_report(path=None) -> dict:
    """상태 파일에 남은 죽은/耿린 슬러그를 사람이 읽을 수 있게 돌려준다."""
    now, out = _now_ts(), {}
    for key, ent in ((_read_health(path).get("models") or {})).items():
        if not isinstance(ent, dict):
            continue
        try:
            left = float(ent.get("until")) - now
        except (TypeError, ValueError):
            continue
        if left > 0:
            out[key] = {"state": ent.get("state"), "minutes_left": int(left // 60),
                        "error": ent.get("error", "")}
    return out


def _ollama_status() -> str:
    try:
        with urllib.request.urlopen(urllib.request.Request(OLLAMA_TAGS), timeout=3) as res:
            names = [m.get("name") for m in json.load(res).get("models") or [] if m.get("name")]
        return "기동 중 · " + (", ".join(names) if names else "(모델 없음)")
    except Exception:
        return "미기동 (건너뜀)"


if __name__ == "__main__":
    import sys
    if "--check" in sys.argv:
        for n, k in (("gemini", api_key()), ("groq", fallback_key("GROQ_API_KEY")),
                     ("openrouter", fallback_key("OPENROUTER_API_KEY")),
                     ("nvidia", fallback_key("NVIDIA_API_KEY")),
                     ("exaone", fallback_key("EXAONE_API_KEY"))):
            print(f"{n}: {'있음 ' + mask(k) if k else '없음'}")
        print(f"ollama: {_ollama_status()}")
        free = openrouter_free_models()
        if free:
            mine = fallback_models(OPENROUTER_MODELS, "OPENROUTER_MODELS")
            print("openrouter 무료 슬러그: " + ", ".join(f"{m}{'' if m in free else '(죽음)'}" for m in mine)
                  + f" / 살아 있는 :free {len(free)}종")
        h = health_report()
        print("health: " + (", ".join(f"{k}={v['state']}({v['minutes_left']}분 남음)" for k, v in h.items()) or "기록 없음"))
    if "--models" in sys.argv:
        free = openrouter_free_models()
        print("\n".join(free) if free else "openrouter 목록을 받지 못했습니다")
    if "--live" in sys.argv:
        nk = fallback_key("NVIDIA_API_KEY")
        ok = fallback_key("OPENROUTER_API_KEY")
        ek = fallback_key("EXAONE_API_KEY")
        jobs = (([("openrouter", OPENROUTER_API, ok, m) for m in fallback_models(OPENROUTER_MODELS, "OPENROUTER_MODELS")]
                 if ok else [])
                + ([("nvidia", NVIDIA_API, nk, NVIDIA_MODELS[0])] if nk else [])
                + ([("exaone", EXAONE_API, ek, EXAONE_MODELS[0])] if ek else [])
                + [("ollama", OLLAMA_API, None, OLLAMA_MODELS[0])])
        for n, url, k, m in jobs:
            t0 = time.time()
            text, err = _openai_chat(url, k, "핑이라고만 답해", m,
                                     {} if n == "openrouter" else {"maxOutputTokens": 64 if n != "exaone" else 4096}, None)
            head = (text or err or "").replace(chr(10), " ")[:40]
            print(f"{n}: {'ok' if text else '실패'} · {m} · {head} · {time.time() - t0:.1f}s")
