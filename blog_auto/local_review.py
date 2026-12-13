"""로컬 LLM(Ollama) 교차 검수. 죽어 있으면 None → 결정론 검사만(경고 local_review_unavailable)."""
from __future__ import annotations

import json
import urllib.request

from . import config

BASE = "http://127.0.0.1:11434"
MODELS = ("qwen3:14b", "gemma4:12b")


def health(base: str = BASE, opener=urllib.request.urlopen) -> list[str] | None:
    try:
        with opener(base + "/api/tags", timeout=3) as r:
            return [m.get("name", "") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
    except Exception:
        return None


def pick_model(names: list[str]) -> str | None:
    for m in MODELS:
        if any(n == m or n.startswith(m) for n in names):
            return m
    return None


def chat(model: str, system: str, user: str, base: str = BASE, opener=urllib.request.urlopen, timeout: int = 300) -> str:
    body = {"model": model, "stream": False, "think": False, "format": "json",
            "options": {"temperature": 0.1, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(base + "/api/chat", data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with opener(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))["message"]["content"]


def parse_verdict(text: str) -> dict | None:
    try:
        d = json.loads(text)
    except (TypeError, ValueError):
        return None
    if not isinstance(d, dict) or d.get("verdict") not in ("pass", "revise"):
        return None
    d["violations"] = [v for v in d.get("violations", []) if isinstance(v, dict)]
    return d


def review(draft: dict, rules_text: str, slot: str, *, health_fn=health, chat_fn=chat) -> dict | None:
    names = health_fn()
    if names is None:
        return None
    model = pick_model(names)
    if not model:
        return None
    system = (config.PROMPT_DIR / "check_local.md").read_text(encoding="utf-8") + "\n\n# 룰\n" + rules_text
    user = json.dumps({"slot": slot, "title": draft.get("title"), "tags": draft.get("tags"),
                       "body_markdown": draft.get("body_markdown"), "table_rows": draft.get("table_rows")}, ensure_ascii=False)
    try:
        v = parse_verdict(chat_fn(model, system, user))
    except Exception:
        return None
    if v:
        v["model"] = model
    return v
